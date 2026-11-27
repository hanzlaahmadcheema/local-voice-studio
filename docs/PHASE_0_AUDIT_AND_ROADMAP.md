# Phase 0: Technical Audit & Master Implementation Roadmap

**Project:** Local Voice Studio — Browser UI + CLI Expansion  
**Lead & Coordinator:** Chief  
**Repository:** `hanzlaahmadcheema/local-voice-studio` (`/home/hanzlaahmad/PersonalProjects/local-voice-studio`)  
**Target Version:** v0.2.0 (Browser UI + Unified CLI + Shared Local API Backend)  
**Date:** November 2026  

---

## 1. Executive Summary

Local Voice Studio v0.1.0 established a validated, 100% local, air-gapped speech recognition and recording foundation with PySide6 desktop GUI and Click CLI. The project expansion brief mandates transforming Local Voice Studio into a complete, extensible, locally hosted speech-to-text platform featuring:
1. A **shared transcription engine and asynchronous backend API** (FastAPI).
2. A **polished, responsive, browser-based graphical user interface** accessible locally at `http://127.0.0.1:8000` with 0 third-party cloud dependencies.
3. A **dedicated, full-featured CLI** (`local-voice`) supporting standalone headless operation and client-server automation.
4. A **unified configuration and persistent history storage system** shared across all interfaces.
5. **Advanced local capabilities**: live recording/metering, watched folder daemon, subtitle generation, and local search.

This document details the architectural audit of existing components, identifies technical debt, defines the unification blueprint, and outlines the phased multi-agent execution roadmap.

---

## 2. Technical Audit of Existing Repository

### 2.1 Reusable Components & Validated Assets

| Component | File Path | Existing Capabilities | Reusability Assessment |
|---|---|---|---|
| **Audio Recorder** | `src/local_voice_studio/core/recorder.py` | Multi-backend capture (`sounddevice`, `ffmpeg`, `arecord`, `virtual`), thread-safe state machine (`IDLE`, `RECORDING`, `PAUSED`, `STOPPED`), real-time RMS/peak level metering, ring buffer spooling. | **100% Reusable**. Will be wrapped by backend API service for server-side recording, and complemented by Web Audio API in browser. |
| **Audio Converter & File Manager** | `src/local_voice_studio/core/converter.py` | Format conversion (`wav`, `mp3`, `flac`, `ogg`, `m4a`), metadata extraction via `soundfile` and `ffprobe`, safe filename sanitization (AUD-002), atomic file writing (AUD-004). | **100% Reusable**. Core utility for file uploads, preprocessing, and format conversions in backend and CLI. |
| **Transcript Exporter** | `src/local_voice_studio/core/exporter.py` | Exporting to TXT (plain & timestamped), SubRip (`.srt`), WebVTT (`.vtt`), and structured JSON schema v1.0.0. Full UTF-8 support for Urdu and non-Latin scripts. | **100% Reusable**. Used directly by backend export endpoints and CLI export flags. |
| **Model Registry & Base Engine** | `src/local_voice_studio/models/base.py` | Standardized data classes (`TranscriptionResult`, `TranscriptionSegment`, `WordTiming`), `BaseTranscriptionEngine` interface, catalog metadata for Whisper and Parakeet models. | **100% Reusable**. Foundation of model loading, unloading, and catalog queries. |
| **Faster-Whisper Engine** | `src/local_voice_studio/models/whisper_engine.py` | CTranslate2 inference, INT8 CPU optimization, Silero VAD filtering, word-level timestamps, PyAV 14+ compatibility patch, offline enforcement (`local_files_only=True`). | **100% Reusable**. Core transcription workhorse for Urdu and English. |
| **Parakeet FastConformer Engine** | `src/local_voice_studio/models/parakeet_engine.py` | ONNX Runtime adapter for high-throughput non-autoregressive English speech recognition. | **100% Reusable**. Fast English transcription option. |
| **Mock Engine** | `src/local_voice_studio/models/mock_engine.py` | Deterministic synthetic engine for automated testing and CI. | **100% Reusable**. Vital for unit and integration testing without requiring GPU/model downloads. |

### 2.2 Architectural Limitations & Technical Debt

1. **Absence of Unified Persistent Configuration**:
   - *Current State*: Paths and parameters (e.g. cache directory `~/.cache/local_voice_studio/models`, default threads, offline flags) are hardcoded or passed via CLI flags.
   - *Impact*: Settings modified in one interface are not persisted or visible in other interfaces.
   - *Remediation*: Implement `src/local_voice_studio/config/` with a Pydantic-based `SettingsManager` reading/writing `~/.config/local_voice_studio/config.json`.
2. **Direct In-Process Coupling**:
   - *Current State*: The CLI and PySide6 GUI instantiate model engines directly in their own processes.
   - *Impact*: No shared memory caching across separate CLI invocations; impossible for a web browser to interact with local engines without an HTTP daemon.
   - *Remediation*: Implement a lightweight FastAPI backend server (`src/local_voice_studio/server/`) that maintains loaded models in memory, exposes REST/WebSocket endpoints, and handles background job queues.
3. **No Headless Web Interface**:
   - *Current State*: Only PySide6 desktop GUI exists, which requires X11/Wayland and local GUI libraries.
   - *Impact*: Cannot be accessed in a browser, remotely across a LAN, or on headless servers.
   - *Remediation*: Create a self-contained, responsive SPA in `src/local_voice_studio/web/` served directly by FastAPI.
4. **Synchronous CLI Blocking & Lack of Daemon Client Mode**:
   - *Current State*: `local-voice-studio transcribe` runs synchronously. No server daemon management commands (`server start`, `server stop`, `server status`).
   - *Impact*: Cannot trigger background jobs or check server status from terminal.
   - *Remediation*: Expand CLI to support both standalone in-process execution and client-server mode.
5. **No Persistent History or Search Archive**:
   - *Current State*: Once a transcription finishes, results are only saved to the specified output file; no global searchable archive of past transcriptions.
   - *Remediation*: Implement an embedded SQLite database (`src/local_voice_studio/storage/history.py`) tracking audio hashes, durations, transcripts, models, and timestamps.

---

## 3. Unified Architecture Blueprint

```
+-----------------------------------------------------------------------------------+
|                                 USER INTERFACES                                   |
|                                                                                   |
|   +-------------------------------------+   +---------------------------------+   |
|   |         Browser Web UI              |   |       Dedicated CLI             |   |
|   |    (HTML5 / CSS3 / Vanilla JS)      |   |  `local-voice` (Click CLI)      |   |
|   |  - Dashboard      - Transcript View |   |  - Standalone in-process mode   |   |
|   |  - Live Recording - Model Manager   |   |  - Client mode (daemon control) |   |
|   |  - File Uploads   - Settings        |   |  - Pipe & JSON scriptable       |   |
|   +------------------+------------------+   +----------------+----------------+   |
+----------------------|---------------------------------------|--------------------+
                       | HTTP / WebSocket                      | Direct / HTTP
                       v                                       v
+-----------------------------------------------------------------------------------+
|                     LOCAL FASTAPI BACKEND & APPLICATION SERVER                    |
|                                                                                   |
|   +---------------------------------------------------------------------------+   |
|   | REST Endpoints:                                                           |   |
|   |   /api/v1/transcribe  (File upload, URL/path, async job submission)       |   |
|   |   /api/v1/jobs        (Job queue, status, progress, cancel)               |   |
|   |   /api/v1/models      (List, download, load, unload, delete, status)     |   |
|   |   /api/v1/record      (Server-side mic capture start/pause/stop)          |   |
|   |   /api/v1/history     (Search, filter, export, delete history items)      |   |
|   |   /api/v1/system      (Hardware detection, CPU/RAM usage, audio devices)  |   |
|   |   /api/v1/config      (Get, update, reset unified settings)               |   |
|   +---------------------------------------------------------------------------+   |
|   | WebSockets:                                                               |   |
|   |   /api/v1/ws/live     (Live audio RMS levels, real-time transcription)    |   |
|   |   /api/v1/ws/jobs     (Job progress events, status push notifications)    |   |
|   +---------------------------------------------------------------------------+   |
|   | Background Workers:                                                       |   |
|   |   - AsyncJobQueue (threading.ThreadPoolExecutor / asyncio tasks)          |   |
|   |   - WatchedFolderMonitor (filesystem polling/inotify for auto-transcribe) |   |
|   +---------------------------------------------------------------------------+   |
+-----------------------------------------------------------------------------------+
                                       |
                                       v
+-----------------------------------------------------------------------------------+
|                          SHARED CORE & MODEL ENGINE LAYER                         |
|                                                                                   |
|   +-------------------+  +--------------------+  +----------------------------+   |
|   |  SettingsManager  |  | HistoryRepository  |  |    AudioRecorder           |   |
|   |  (Pydantic/JSON)  |  | (SQLite DB engine) |  |  (sounddevice/ffmpeg/ring) |   |
|   +-------------------+  +--------------------+  +----------------------------+   |
|   +-------------------+  +--------------------+  +----------------------------+   |
|   |  AudioConverter   |  | TranscriptExporter |  |    ModelRegistry           |   |
|   | (soundfile/ffprobe)|  | (TXT/SRT/VTT/JSON) |  | (FasterWhisper / Parakeet) |   |
|   +-------------------+  +--------------------+  +----------------------------+   |
+-----------------------------------------------------------------------------------+
```

---

## 4. Phase-by-Phase Implementation Roadmap & Agent Allocations

### Phase 0: Architecture Audit & Master Implementation Plan
- **Lead**: Chief
- **Deliverables**: Technical audit, system architecture blueprint, agent delegations, and release plan.
- **Status**: COMPLETE.

### Phase 1: Shared Backend & Local API Architecture
- **Responsible Agent**: Engineer (`agent-83113a2c-0243-469e-8242-ed86c887356c`)
- **Independent Auditor**: Auditor (`agent-155a4006-d652-4bed-813f-862abcd83fb7`)
- **Scope & Objectives**:
  - Implement FastAPI application module `src/local_voice_studio/server/`.
  - Design asynchronous job manager (`job_queue.py`) supporting non-blocking background transcription.
  - Implement REST endpoints: `/api/v1/transcribe`, `/api/v1/models`, `/api/v1/system`, `/api/v1/config`, `/api/v1/history`.
  - Implement WebSocket endpoint: `/api/v1/ws/jobs` and `/api/v1/ws/live` for audio levels and progress reporting.
  - Automated tests for all API endpoints (`tests/test_api.py`).

### Phase 2: Browser-Based User Interface (SPA)
- **Responsible Agent**: UI/UX Design Specialist (`agent-71f645ad-ba24-419e-bdff-ee05809a4b0e`) & Engineer
- **Independent QA**: Browser QA Tester (`agent-49ce8d12-b37c-450c-bd4c-7fb6a9c0c8d1`)
- **Scope & Objectives**:
  - UI/UX Designer delivers comprehensive design specification `docs/design/BROWSER_UI_SPEC.md` covering the 6 core views (Dashboard, Live Recording, File Transcription, Transcript Workspace, Model Management, Settings) with studio dark/light theme, responsive layout, RTL Nastaliq styling, and VU meter ballistics.
  - Engineer implements self-contained SPA in `src/local_voice_studio/web/` (static HTML5, CSS3, JS).
  - Browser QA Tester validates responsive UI, drag-and-drop file upload, live recording controls, transcript editing, and model management in browser.

### Phase 3: Full CLI Application Expansion (`local-voice`)
- **Responsible Agent**: Engineer
- **Independent Auditor**: Auditor
- **Scope & Objectives**:
  - Expose `local-voice` console entry point in `pyproject.toml`.
  - Implement complete command hierarchy: `transcribe`, `record`, `models (list/download/remove/info)`, `config (show/set)`, `system info`, `server (start/stop/status)`, `history`.
  - Dual-mode execution: Standalone in-process (zero server requirement) and Client-daemon mode.
  - Shell scripting support: JSON output mode (`--json`), quiet mode (`-q`), piping, and exit codes.
  - CLI automated test suite (`tests/test_cli_expanded.py`).

### Phase 4: Unified Settings & Configuration
- **Responsible Agent**: Engineer
- **Independent Auditor**: Auditor
- **Scope & Objectives**:
  - Implement `src/local_voice_studio/config/manager.py` with Pydantic model.
  - Storage path: `~/.config/local_voice_studio/config.json`.
  - Environment variable override support (`LVS_DEFAULT_MODEL`, `LVS_OFFLINE`, `LVS_LANGUAGE`).
  - Bidirectional sync: Changes via CLI `local-voice config set` immediately reflect in Browser UI and API.

### Phase 5: Advanced Features & Local Integrations
- **Responsible Agent**: Engineer & Researcher (`agent-2692ee44-7a2b-472c-bb74-727ef88d7cce`)
- **Scope & Objectives**:
  - Watched directory auto-transcription service (`src/local_voice_studio/services/watcher.py`).
  - Searchable SQLite history database (`src/local_voice_studio/storage/history.py`).
  - Live microphone recording with audio level streaming.
  - Subtitle generation and automatic language detection.
  - Benchmarking utility (`local-voice benchmark`).

### Phase 6: Packaging, Linux Integration & Desktop Launcher
- **Responsible Agent**: Engineer
- **Scope & Objectives**:
  - Update `pyproject.toml` with `fastapi`, `uvicorn`, `aiofiles`, and `websockets` dependencies.
  - Create desktop entry launcher: `local-voice-studio.desktop`.
  - Create systemd user service: `local-voice-studio.service`.
  - Update `run.sh` to support `./run.sh server` and `./run.sh browser`.
  - Complete installation and usage documentation.

### Phase 7: End-to-End Verification, Security Audit & v0.2.0 Release Sign-Off
- **Responsible Agents**: Browser QA Tester & Auditor
- **Release Gates**:
  1. Gate 1 (API & CLI): 100% unit and integration test pass rate.
  2. Gate 2 (Browser UX): Headless/live browser verification of all 6 views with zero UI console errors.
  3. Gate 3 (Security & Air-Gap): Localhost binding verification (`127.0.0.1`), zero external network telemetry, path traversal input validation.
  4. Gate 4 (Performance & Stability): Asynchronous job queue non-blocking behavior under batch loads.
  5. Gate 5 (Documentation & Packaging): Clean git history under Founder identity, distribution wheel generation, and tagged release.

---

## 5. Security & Governance Rules

1. **Air-Gap Guarantee**: 100% local execution. No outbound network requests for telemetry, analytics, or licensing.
2. **Localhost Binding**: All HTTP and WebSocket servers bind strictly to `127.0.0.1` by default.
3. **Filesystem Traversal Prevention**: File upload and export paths strictly sanitized with `is_relative_to` checks against designated directories.
4. **Git Identity**: All commits and tags must be authored strictly under `Hanzla Ahmad <hanzlaahmad100@gmail.com>`. Zero OpenBot attribution.
