# System Architecture: Local Voice Studio (v0.2.0)

## 1. Architectural Principles
1. **100% Local & Air-Gapped**: Explicit design ensuring zero telemetry, zero remote cloud API calls, and zero external CDN script or font dependencies. All model execution occurs strictly on local CPU/GPU hardware.
2. **Separation of Concerns**: Clean isolation between Core Audio Engine, Model Adapters, Persistent Storage, Unified Configuration, Background Services, and Multi-Interface Frontends (Web SPA, Qt Desktop GUI, and Click CLI).
3. **Unified Backend & Service Layer**: The Browser UI, Desktop GUI, CLI, and Watched Folder Daemon all consume the exact same underlying core services, model registry, and storage repositories.
4. **Resilient Local Audio Pipeline**: Hardware microphone capture via PortAudio (`sounddevice`) with seamless fallback to ALSA (`arecord`) or FFmpeg, buffered memory ring buffers, and 60 FPS audio level ballistics.
5. **Security & Sandboxing**: Strict localhost binding (`127.0.0.1:8000`), loopback-only CORS origin validation, filesystem path traversal sanitization, commit revision SHA pinning for models, and systemd sandboxing.

---

## 2. High-Level Component Diagram

```mermaid
graph TD
    subgraph User Interfaces [Frontends]
        WebSPA["Browser UI: Single-Page Application (HTML5 / ES6 / Canvas / Tokens CSS)"]
        QtGUI["Desktop GUI: PySide6 / Qt6 Application"]
        CLI["Expanded CLI: local-voice & local-voice-studio (Click)"]
        WatchDaemon["Watched Folder Daemon: AudioFolderWatcher Service"]
    end

    subgraph Service & Server Layer [local_voice_studio.server & services]
        FastAPIApp["FastAPI Server (127.0.0.1:8000)"]
        StaticMount["StaticFiles Mount (/) -> web/"]
        RESTAPIs["REST API Routers (/api/v1/system, config, models, transcribe, jobs, record, history)"]
        WebSockets["WebSocket Channels (/api/v1/ws/live, /api/v1/ws/jobs)"]
        JobQueue["JobQueue: Background Transcription Worker Threads"]
        Watcher["AudioFolderWatcher: Threaded Filesystem Poller"]
    end

    subgraph Core Engine [local_voice_studio.core]
        Recorder["AudioRecorder: sounddevice / arecord / ffmpeg fallback"]
        AudioConverter["AudioConverter: wav, mp3, flac, ogg, m4a, aac, webm"]
        Exporter["TranscriptExporter: txt, srt, vtt, json (all)"]
    end

    subgraph Configuration & Storage [local_voice_studio.config & storage]
        ConfigMgr["SettingsManager: Pydantic v2 AppConfig (~/.config/local_voice_studio/config.json)"]
        HistoryDB["HistoryRepository: SQLite WAL Mode + FTS5 (~/.local/share/local_voice_studio/history.db)"]
    end

    subgraph Model Architecture [local_voice_studio.models]
        ModelReg["ModelRegistry & Catalog (Pinned Git Commit SHAs)"]
        AdapterBase["BaseTranscriptionEngine"]
        FasterWhisper["FasterWhisperEngine: Turbo / Small / Base / Tiny (CTranslate2)"]
        Parakeet["ParakeetEngine: FastConformer CTC (ONNX)"]
        MockEngine["MockTranscriptionEngine: Automated Test Shim"]
    end

    WebSPA --> FastAPIApp
    FastAPIApp --> StaticMount
    FastAPIApp --> RESTAPIs
    FastAPIApp --> WebSockets
    RESTAPIs --> JobQueue
    RESTAPIs --> Recorder
    RESTAPIs --> HistoryDB
    RESTAPIs --> ConfigMgr
    RESTAPIs --> ModelReg

    QtGUI --> Core
    QtGUI --> ConfigMgr
    QtGUI --> HistoryDB
    QtGUI --> ModelReg

    CLI --> Core
    CLI --> ConfigMgr
    CLI --> HistoryDB
    CLI --> ModelReg
    CLI --> FastAPIApp
    CLI --> Watcher

    WatchDaemon --> Watcher
    Watcher --> ModelReg
    Watcher --> Exporter
    Watcher --> HistoryDB

    JobQueue --> AdapterBase
    Watcher --> AdapterBase
    Core --> AdapterBase

    AdapterBase <|-- FasterWhisper
    AdapterBase <|-- Parakeet
    AdapterBase <|-- MockEngine
```

---

## 3. Subsystem Breakdown

### 3.1 Browser-Based Single-Page Application (`src/local_voice_studio/web/`)
- **Self-Contained Air-Gap**: 100% self-hosted assets with zero external CDN dependencies, zero remote font stylesheets, and inline SVG sprites.
- **Design Tokens (`css/tokens.css`)**: Studio Dark (`#0F1115` base) and Studio Light themes with persistent preference storage and WCAG AA contrast.
- **Audio Metering**: 60 FPS HTML5 Canvas VU meter with -60 to 0 dBFS scale, instant attack (coefficient 0.4), exponential release (coefficient 0.08), and 90-frame peak hold.
- **Urdu Nastaliq Support**: Native RTL typography (`direction: rtl; text-align: right; font-family: 'Noto Nastaliq Urdu', 'Jameel Noori Nastaleeq'`) with `line-height: 1.9` to prevent clipping diacritics.
- **Modular Views**:
  - `dashboard.js`: Hardware telemetry (CPU/RAM/CUDA), loaded model indicator, SQLite history summary.
  - `record.js`: Device selection, Canvas VU meter, real-time WebSocket live transcription preview, transport dock.
  - `transcribe.js`: Drag-and-drop dropzone, multi-file queue, format badges, batch progress bars.
  - `editor.js`: Editable transcript viewer, segment timestamp chips, audio playback seek sync, search/replace, slide-out export drawer.
  - `models.js`: Model cards, parameter sizes, download progress bars, memory load/unload toggles.
  - `settings.js`: Inference defaults, compute device/precision, thread allocation, VAD, offline mode, theme switcher.

### 3.2 Unified Backend Server (`src/local_voice_studio/server/`)
- **FastAPI Core**: High-throughput asynchronous web application bound to `127.0.0.1:8000`.
- **Static Mounting**: Mounts `web/` at `/` with `html=True` fallback while keeping all API routes strictly under `/api/v1` and OpenAPI schema under `/docs`.
- **Job Queue (`job_queue.py`)**: Asynchronous worker thread pool processing multi-file transcription requests with cooperative progress tracking and status notifications.
- **WebSockets (`ws.py`)**:
  - `/api/v1/ws/live`: Streams real-time audio capture RMS/peak levels and live ASR text preview.
  - `/api/v1/ws/jobs`: Broadcasts job progress percentages and lifecycle states (queued, processing, completed, failed, cancelled).

### 3.3 Persistent Configuration & SQLite History
- **SettingsManager (`config/manager.py`)**: Thread-safe Pydantic v2 configuration manager storing user settings in `~/.config/local_voice_studio/config.json` with `LVS_*` environment variable overrides.
- **HistoryRepository (`storage/history.py`)**: Thread-safe SQLite database (`history.db`) operating in WAL concurrency mode. Features an SQLite FTS5 full-text search virtual table synchronized via automatic database triggers with parameterized SQL queries.

### 3.4 Watched Folder Auto-Transcription Service (`services/watcher.py`)
- **`AudioFolderWatcher`**: Background threaded directory watcher that continuously scans a target directory for incoming audio files (`.wav`, `.mp3`, `.flac`, `.ogg`, `.m4a`, `.aac`, `.webm`, `.opus`).
- **File Stability Detection**: Verifies that incoming files are fully written before transcription begins.
- **Automated Multi-Format Export**: Generates `.txt`, `.srt`, `.vtt`, or `.json` files either alongside source audio or in a designated output directory.
- **History Indexing**: Automatically persists transcribed metadata and text into the SQLite repository.

### 3.5 Expanded CLI Hierarchy (`local-voice`)
- Registered `local-voice` console script entry point alongside `local-voice-studio`.
- Command matrix:
  - `transcribe`: Single or batch transcription with JSON output, timestamps, and optional HTTP server delegation.
  - `record`: Hardware microphone capture with terminal VU meter.
  - `batch`: Batch folder transcription with multi-format export.
  - `watch`: Watched folder auto-transcription background daemon.
  - `models`: Model catalog listing, HuggingFace downloading, cache removal, and technical specifications.
  - `config`: View, set, and reset unified configuration parameters.
  - `system`: Diagnostic inspection of host hardware, CPU/RAM, CUDA, PortAudio, and ALSA.
  - `server`: Start, stop, and status control of the background FastAPI server.
  - `history`: Query, search, and export past SQLite transcripts.
  - `benchmark`: On-device inference benchmark measuring Real-Time Factor (RTF).

---

## 4. Security & Hardening Boundaries
- **Localhost Lock**: Default binding locked to `127.0.0.1`. Server warns prominently if configured to `0.0.0.0`.
- **CORS Whitelist**: Strictly rejects wildcard `*` and external origins; only allows loopback URLs (`localhost`, `127.0.0.1`, `::1`).
- **Path Traversal Protection**: All filesystem write operations enforce strict containment within authorized directories (`recordings_dir`, `storage_dir`).
- **Model Revision Pinning**: Remote model downloads specify exact Git commit revision hashes to guard against upstream tampering.
- **Systemd User Isolation**: Sandboxed user service unit with `ProtectSystem=full`, `ProtectHome=read-only`, and `PrivateTmp=true`.
