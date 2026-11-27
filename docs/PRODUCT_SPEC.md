# Product Specification: Local Voice Studio (v0.2.0)

## 1. Executive Summary
**Local Voice Studio** is an open-source, local-first voice recording and speech-to-text workstation offering three primary interfaces:
1. **Modern Browser SPA**: A self-contained web application accessible at `http://127.0.0.1:8000` with 0 external CDN dependencies, Studio Dark/Light themes, 60 FPS Canvas VU meter, and Urdu Nastaliq RTL text support.
2. **Desktop GUI**: Native PySide6 / Qt6 desktop workstation with audio waveform scrubbing and interactive transcript editing.
3. **Expanded CLI (`local-voice`)**: Full-featured command-line interface supporting standalone in-process execution and background daemon control.

Local Voice Studio operates 100% locally with zero cloud dependencies, mandatory accounts, or subscription barriers, respecting user privacy.

---

## 2. Core Capabilities

### 2.1 Audio Recording & File Creation
- **Microphone Capture**: Local hardware microphone recording with live audio level feedback (RMS & peak VU meters) and elapsed recording timer.
- **State Machine Controls**: Start, Pause, Resume, Stop, Discard, and Re-record.
- **Export Formats**: Multi-format audio export supporting WAV (uncompressed PCM), MP3, FLAC (lossless compressed), and OGG/Opus with selectable quality/bitrate options.
- **Import Capability**: Import external audio files (WAV, MP3, FLAC, OGG, M4A, AAC, WEBM) via file picker, drag-and-drop dropzone, or CLI path.
- **Immediate Downloads/Saves**: One-click direct save action to local disk with sensible auto-naming (`recording_YYYYMMDD_HHMMSS.<ext>`).

### 2.2 Local Speech-to-Text Transcription
- **Model Support**:
  - **Whisper Large-v3 Turbo (809M)**: Flagship multilingual model with state-of-the-art Urdu & English transcription.
  - **Whisper Small (244M)**: Balanced multilingual model optimized for low-resource environments and laptops.
  - **Whisper Base (74M)**: Lightweight multilingual model for rapid preview and testing.
  - **Whisper Tiny (39M)**: Ultra-lightweight model with minimal memory footprint (<150MB RAM).
  - **Parakeet CTC 0.6B (600M)**: FastConformer CTC model for high-throughput English speech recognition.
  - **Modular Model Registry**: Extensible adapter pattern with verified Git commit revision SHA pinning for security.
- **Language Selection**: Explicit language targeting (e.g., Urdu `ur`, English `en`) plus automatic language detection.
- **Interactive Transcript Editor**: Rich editable text workspace with search & replace, segment timestamp chips, confidence indicators, audio scrubbing synchronization, and Urdu Nastaliq RTL support (`line-height >= 1.85`).
- **Transcript Formats**: Plain text (`.txt`), SubRip Subtitles (`.srt`), WebVTT (`.vtt`), and structured JSON with word/segment timestamps (`.json`).
- **Batch Processing**: Multi-file queuing with progress bars, ETA estimates, and bulk ZIP download.

### 2.3 Watched Folder Auto-Transcription Daemon
- **Directory Monitoring**: Background threaded watcher (`AudioFolderWatcher`) monitoring a designated directory for incoming audio files.
- **Write Stability Verification**: Dual-stat checks ensure incomplete or actively transferring files are not ingested prematurely.
- **Automatic Multi-Format Export**: Generates `.txt`, `.srt`, `.vtt`, or `.json` files either alongside source audio or in an export folder.
- **SQLite History Persistence**: Transcribed audio records are automatically indexed into the local full-text search database.
- **CLI Access**: `local-voice watch <folder> [-o out_dir] [-m model] [-l lang] [-f format]`.

### 2.4 Persistent Storage & Search
- **Unified Configuration**: Pydantic v2 configuration manager (`~/.config/local_voice_studio/config.json`) supporting runtime updates and `LVS_*` environment variables.
- **SQLite History with FTS5**: Thread-safe SQLite repository in WAL mode (`~/.local/share/local_voice_studio/history.db`) with an SQLite FTS5 full-text search virtual table for instant search across all past transcripts.

---

## 3. System Constraints & Requirements
- **Target OS**: Linux (Ubuntu 22.04+ / Debian / PopOS / Arch / Fedora), cross-platform compatible with macOS and Windows.
- **Offline Guarantee**: Complete air-gapped operation after initial model weights download (`local_files_only=True`).
- **Hardware Agnostic**: Automatic device selection: NVIDIA CUDA acceleration when available; highly optimized multi-threaded CPU execution (INT8/FP16/FP32 via CTranslate2) when running without a discrete GPU.
- **Security Posture**: Strict `127.0.0.1` binding, loopback-only CORS enforcement, path traversal protection on recordings, and systemd user service sandboxing.
- **Shared Core Engine**: Zero logic duplication between Browser UI, Desktop GUI, CLI, and Watched Folder Daemon.
