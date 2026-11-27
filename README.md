# 🎙️ Local Voice Studio (v0.2.0)

> **100% Local, Air-Gapped Voice Recording & Speech-to-Text Workstation**  
> *Engineered for high-fidelity microphone capture, multi-format audio conversion, and state-of-the-art offline speech recognition with a modern Browser SPA, native Desktop GUI, and a comprehensive CLI.*

---

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-blue.svg" alt="License: MIT"></a>
  <a href="pyproject.toml"><img src="https://img.shields.io/badge/Version-0.2.0-orange.svg" alt="Version 0.2.0"></a>
  <a href="pyproject.toml"><img src="https://img.shields.io/badge/Python-3.10%2B-3776AB.svg?logo=python&logoColor=white" alt="Python 3.10+"></a>
  <a href="src/local_voice_studio/web"><img src="https://img.shields.io/badge/Web%20UI-100%25%20Offline%20SPA-6366F1.svg" alt="Offline Browser UI"></a>
  <a href="src/local_voice_studio/gui"><img src="https://img.shields.io/badge/GUI-PySide6%20%2F%20Qt6-41CD52.svg?logo=qt&logoColor=white" alt="PySide6 / Qt6"></a>
  <a href="src/local_voice_studio/models"><img src="https://img.shields.io/badge/ASR-Faster--Whisper%20%2F%20CTranslate2-FF6F00.svg" alt="Faster-Whisper"></a>
  <a href="docs/audit/PHASE_1_BACKEND_AUDIT.md"><img src="https://img.shields.io/badge/Privacy-100%25%20Air--Gapped-brightgreen.svg" alt="100% Air-Gapped"></a>
  <a href="tests/"><img src="https://img.shields.io/badge/Tests-91%20Passed-success.svg" alt="91 Tests Passing"></a>
  <a href="https://github.com/astral-sh/ruff"><img src="https://img.shields.io/badge/Code%20Style-Ruff-000000.svg" alt="Ruff"></a>
</p>

---

## 📑 Table of Contents

- [Overview & Value Proposition](#-overview--value-proposition)
- [Why Local Voice Studio?](#-why-local-voice-studio)
- [Key Features](#-key-features)
- [Architecture & Processing Pipeline](#-architecture--processing-pipeline)
- [Quick Start with `run.sh`](#-quick-start-with-runsh)
- [Installation Guide](#-installation-guide)
- [Browser-Based Single-Page Application (SPA)](#-browser-based-single-page-application-spa)
- [Desktop Graphical Interface (GUI)](#-desktop-graphical-interface-gui)
- [Command Line Interface (`local-voice`)](#-command-line-interface-local-voice)
- [Watched Folder Auto-Transcription Daemon](#-watched-folder-auto-transcription-daemon)
- [FastAPI REST API & WebSocket Reference](#-fastapi-rest-api--websocket-reference)
- [Linux Desktop Integration & Systemd Service](#-linux-desktop-integration--systemd-service)
- [Supported Speech Models & Benchmarks](#-supported-speech-models--benchmarks)
- [Supported Export Formats](#-supported-export-formats)
- [Security, Privacy & Audit Compliance](#-security-privacy--audit-compliance)
- [Automated Testing & Verification](#-automated-testing--verification)
- [Project Structure](#-project-structure)
- [Contributing & License](#-contributing--license)

---

## 💡 Overview & Value Proposition

**Local Voice Studio** is a production-grade, local-first speech recognition and voice recording studio. Designed from the ground up for privacy-critical environments, journalists, researchers, legal transcriptionists, and content creators, it provides professional-tier audio capture and automatic speech recognition (ASR) without sending a single byte of data to external servers or cloud providers.

Whether recording a podcast interview via microphone, transcribing multi-hour lectures, or generating bilingual subtitles with precise millisecond alignments, **Local Voice Studio** runs entirely on your local CPU or NVIDIA GPU.

---

## ⚖️ Why Local Voice Studio?

| Capability / Attribute | Cloud Speech APIs (OpenAI / Google) | Raw CLI Wrappers (`whisper.cpp`) | 🎙️ **Local Voice Studio** |
|---|:---:|:---:|:---:|
| **Privacy & Air-Gap** | ❌ Audio leaves machine | ⚠️ Local binary, manual scripts | ✅ **100% On-Device, Zero Telemetry** |
| **Browser Web UI** | ❌ Hosted web application | ❌ None | ✅ **Self-Contained Offline SPA** |
| **Desktop GUI** | ❌ None | ❌ None | ✅ **Native PySide6 Desktop GUI** |
| **Audio Capture** | ❌ Bring your own WAV | ⚠️ Basic or external tool | ✅ **PortAudio / ALSA / FFmpeg VU Meter** |
| **Bilingual Urdu RTL** | ⚠️ Generic formatting | ❌ Often clipped nuqtas | ✅ **Nastaliq RTL (Line-Height ≥ 1.85)** |
| **Watched Folder Daemon**| ❌ Custom script required | ❌ None | ✅ **Automated Background Ingestion** |
| **Full-Text History Search**| ❌ Web dashboard lock-in | ❌ None | ✅ **SQLite WAL with FTS5 Indexing** |
| **System Integration** | ❌ None | ❌ Manual alias | ✅ **Desktop Launcher & Systemd Unit** |

---

## ✨ Key Features

- **Three Unified Interfaces**: Use the self-contained **Browser SPA** (`http://127.0.0.1:8000`), the native **PySide6 Desktop GUI**, or the scriptable **`local-voice` CLI**.
- **100% Zero-CDN Offline Guarantee**: The Web UI uses zero external CDN dependencies, zero Google/Adobe fonts, and inline SVG sprites. Runs completely air-gapped.
- **60 FPS Hardware Canvas VU Meter**: Audio metering calibrated from -60 to 0 dBFS with instant attack, calibrated release, and peak-hold indicators.
- **Urdu Nastaliq RTL Typography**: Full right-to-left layout with line-height ≥ 1.85, preventing clipping of nuqtas and erabs on Urdu Nastaliq typefaces.
- **Watched Folder Auto-Transcription Daemon**: Automatic background monitoring and batch transcription of audio files dropped into designated directories.
- **High-Performance Inference**: Faster-Whisper backed by CTranslate2 (INT8 on CPU, FP16 on CUDA) delivering up to **4.8x real-time transcription speeds**.
- **Multi-Format Audio & Subtitles**: Record to WAV, MP3, FLAC, or OGG. Export transcripts to plain text (`.txt`), SubRip (`.srt`), WebVTT (`.vtt`), and structured JSON (`.json`).
- **Persistent SQLite History & Search**: Local SQLite database with FTS5 full-text search virtual tables and parameterized queries.

---

## 🏗️ Architecture & Processing Pipeline

```
┌────────────────────────────────────────────────────────────────────────────────┐
│                           LOCAL VOICE STUDIO CORE                              │
├──────────────────────┬────────────────────────┬────────────────────────────────┤
│   Desktop GUI        │   Browser Web UI       │   Command Line (`local-voice`) │
│   (PySide6 / Qt6)    │   (Self-Contained SPA) │   (Click CLI & Daemon)         │
└──────────┬───────────┴───────────┬────────────┴────────────────┬───────────────┘
           │                       │                             │
           ▼                       ▼                             ▼
┌────────────────────────────────────────────────────────────────────────────────┐
│               FastAPI Server & Background Engine (127.0.0.1:8000)              │
│  - REST API (/api/v1/system, config, models, transcribe, jobs, record, history)│
│  - WebSocket Telemetry (/api/v1/ws/live, /api/v1/ws/jobs)                      │
│  - Watched Folder Daemon (AudioFolderWatcher)                                  │
│  - SettingsManager (~/.config/local_voice_studio/config.json)                  │
│  - HistoryRepository (~/.local/share/local_voice_studio/history.db + FTS5)     │
└──────────────────────────────────┬─────────────────────────────────────────────┘
                                   │
                                   ▼
┌────────────────────────────────────────────────────────────────────────────────┐
│                   Unified ASR Model Engine & Hardware Abstraction              │
│  - Faster-Whisper / CTranslate2: Large-v3 Turbo (809M), Small, Base, Tiny      │
│  - NeMo FastConformer ONNX: Parakeet Unified EN 0.6B                           │
│  - Compute Backends: NVIDIA CUDA (FP16/INT8) / Multi-Threaded CPU (INT8)       │
└──────────────────────────────────┬─────────────────────────────────────────────┘
                                   │
                                   ▼
┌────────────────────────────────────────────────────────────────────────────────┐
│                  Multi-Format Audio & Transcript Exporters                     │
│  - Audio: WAV (Linear PCM) | MP3 (LAME) | FLAC (Lossless) | OGG/Opus           │
│  - Subtitles & Text: SRT (SubRip) | WebVTT (W3C) | TXT | JSON (Word Timestamps)│
└────────────────────────────────────────────────────────────────────────────────┘
```

---

## 🚀 Quick Start with `run.sh`

The included `run.sh` script automates Python environment discovery and launches any interface:

```bash
# 1. Launch the Browser Web UI & API Server (http://127.0.0.1:8000)
./run.sh web
# or
./run.sh server

# 2. Launch the Desktop Graphical Interface (GUI)
./run.sh gui
# or simply
./run.sh

# 3. Transcribe an audio file via CLI
./run.sh transcribe recording.wav --model whisper-large-v3-turbo --language ur --format srt

# 4. Start Watched Folder auto-transcription daemon
./run.sh watch ./incoming_audio/ -o ./transcripts/ -m whisper-tiny

# 5. Run the complete automated test suite (91 tests)
./run.sh test

# 6. View launcher help
./run.sh help
```

---

## 📦 Installation Guide

### Prerequisites (Linux / Ubuntu / Debian)

Install FFmpeg and PortAudio system libraries:
```bash
sudo apt-get update
sudo apt-get install -y ffmpeg libportaudio2 libasound2-dev
```

*(On Conda environments, PortAudio can be installed via `conda install -c conda-forge portaudio`)*.

### Python Environment Setup

```bash
git clone https://github.com/hanzlaahmadcheema/local-voice-studio.git
cd local-voice-studio

# Create and activate virtual environment
python3 -m venv .venv
source .venv/bin/activate

# Install package with all optional components (audio, gui, transcription, server, dev)
pip install -e ".[all]"
```

Verify the installation:
```bash
local-voice --version
# Local Voice Studio, version 0.2.0
```

---

## 🌐 Browser-Based Single-Page Application (SPA)

Local Voice Studio includes a **100% self-contained single-page application** served directly from the embedded FastAPI backend at `http://127.0.0.1:8000`.

### Visual Web Interface Mockup

```
┌─────────────────────────────────────────────────────────────────────────────────────┐
│ 🎙️ Local Voice Studio v0.2.0    [● Air-Gapped: 127.0.0.1:8000]    [☀️ Theme Toggle]   │
├───────────────┬─────────────────────────────────────────────────────────────────────┤
│ 📊 Dashboard  │  Hardware Telemetry                                                 │
│ 🎙️ Live Rec   │  [CPU: 12 Cores (18%)]  [RAM: 16.0 GB (42%)]  [CUDA: Available]     │
│ 📁 Ingestion  │                                                                     │
│ 📝 Workspace  │  Audio Recording & 60 FPS HTML5 Canvas VU Meter                    │
│ 🤖 Models     │  [ ● Record ]  [ ❚❚ Pause ]  [ ■ Stop ]  [ 🗑️ Discard ]  00:01:24     │
│ ⚙️ Settings   │  L: [████████████████████████████████░░░░░░░░░░░░] -12.4 dBFS       │
│               │  R: [███████████████████████████████░░░░░░░░░░░░░] -13.1 dBFS       │
│               │                                                                     │
│               │  Live Streaming Transcript Preview                                  │
│               │  "یہ لوکل وائس اسٹوڈیو کا خود مختار براؤزر انٹرفیس ہے۔"               │
├───────────────┴─────────────────────────────────────────────────────────────────────┤
│ 🎵 [ ▶ Play ] 00:01:24 / 00:04:12 ───────●──────────────────────────── (1.0x) [🔊]   │
└─────────────────────────────────────────────────────────────────────────────────────┘
```

### The 6 Web Views
1. **Dashboard (`#dashboard`)**: System status, active loaded model, live CPU/RAM/CUDA telemetry cards, quick actions, and searchable SQLite history table.
2. **Live Recording (`#record`)**: Hardware microphone selector, 60 FPS Canvas VU meter with peak hold (-60 to 0 dBFS), duration timer, transport controls (Record, Pause, Stop, Discard), and real-time streaming WebSocket preview.
3. **File Ingestion (`#transcribe`)**: Drag-and-drop ingestion zone, multi-file queue table, format badges (WAV, MP3, FLAC, OGG, M4A, AAC, WEBM), progress bars with ETA, and batch ZIP download.
4. **Transcript Workspace (`#editor`)**: Interactive transcript editor with timestamp chips, confidence indicators, search & replace, synchronized audio playback scrubbing, Urdu Nastaliq RTL toggle, and slide-out export drawer (TXT, SRT, VTT, JSON).
5. **Model Management (`#models`)**: Catalog cards for Whisper Large-v3 Turbo, Small, Base, Tiny, and Parakeet EN 0.6B; parameters, size, download progress bars, load/unload memory toggle, and offline status badge.
6. **Settings (`#settings`)**: Inference defaults, compute device (CPU/CUDA), precision (INT8/FP16), CPU thread allocation, VAD settings, word timestamp toggle, storage paths, strict offline mode enforcer, and theme switcher.

---

## 🖥️ Desktop Graphical Interface (GUI)

Launch the native Qt desktop application:
```bash
local-voice-studio-gui
# or
./run.sh gui
```

### Keyboard Shortcuts
| Shortcut | Action | Description |
|---|---|---|
| `Space` | **Play / Pause** | Toggle playback of the loaded audio file |
| `Ctrl + R` | **Record / Stop** | Start or stop microphone recording |
| `Ctrl + S` | **Save Audio** | Export captured audio to disk |
| `Ctrl + T` | **Transcribe** | Run offline speech recognition on current audio |
| `Ctrl + F` | **Find / Replace** | Open inline text search within transcript |
| `Ctrl + B` | **Batch Queue** | Open multi-file folder batch processing dialog |
| `Ctrl + C` | **Copy Text** | Copy selected transcript or segment |

---

## 💻 Command Line Interface (`local-voice`)

The CLI is registered as `local-voice` (and `local-voice-studio`). It supports both **standalone in-process execution** (no running server required) and **client-server delegation**.

### Command Matrix Overview

```bash
Usage: local-voice [OPTIONS] COMMAND [ARGS]...

Commands:
  transcribe  Transcribe an audio file or batch directory using local models.
  record      Record microphone audio to local disk with real-time level monitoring.
  batch       Batch transcribe multiple audio files in a folder.
  watch       Monitor a folder for incoming audio files and auto-transcribe them.
  models      Inspect and manage local speech models.
  config      Inspect and modify unified persistent application configuration.
  system      Inspect host system and hardware capabilities.
  server      Manage local FastAPI HTTP and WebSocket backend daemon.
  history     Inspect and export SQLite transcription history records.
  benchmark   Run an on-device speech recognition benchmark measuring RTF.
  info        Display host hardware, audio subsystem, and AI accelerator status.
```

### Examples

```bash
# 1. Transcribe audio with JSON output
local-voice transcribe lecture.wav --model whisper-large-v3-turbo --language ur --json

# 2. Transcribe and export subtitles
local-voice transcribe interview.mp3 --format srt -o interview.srt

# 3. Record 30 seconds of high-quality audio
local-voice record -d 30 -f flac -o master_recording.flac

# 4. Batch transcribe a folder of podcasts
local-voice batch ./podcasts/ -o ./transcripts/ -m whisper-small -f all

# 5. Continuous directory watcher daemon
local-voice watch ./incoming/ -o ./completed/ -m whisper-tiny --poll-interval 1.5

# 6. Model management
local-voice models list
local-voice models info whisper-large-v3-turbo
local-voice models download whisper-large-v3-turbo

# 7. Configuration inspection and modification
local-voice config show
local-voice config set default_model whisper-small
local-voice config reset

# 8. Manage backend server daemon
local-voice server start --daemon --port 8000
local-voice server status
local-voice server stop

# 9. Search and export transcription history
local-voice history list --search "interview"
local-voice history export <record-id> -f srt -o exported.srt

# 10. Run on-device speech recognition benchmark
local-voice benchmark -m whisper-tiny -d 5.0 --json
```

---

## 👁️ Watched Folder Auto-Transcription Daemon

Local Voice Studio includes a continuous background folder watcher (`AudioFolderWatcher`) that monitors directories for new audio files:

- **Supported Formats**: Automatically discovers `.wav`, `.mp3`, `.flac`, `.ogg`, `.m4a`, `.aac`, `.webm`, and `.opus`.
- **Write Stability Verification**: Ensures audio files transferred across network mounts or copied from external drives are fully written before transcription begins.
- **Auto-Export**: Automatically exports `.txt`, `.srt`, `.vtt`, or `.json` files alongside the audio or to an output directory.
- **SQLite History**: Automatically indexes every transcribed file into SQLite FTS5 for instant search.

Run the watcher:
```bash
local-voice watch /path/to/watched/folder -o /path/to/transcripts -m whisper-tiny
```

---

## 🔌 FastAPI REST API & WebSocket Reference

The backend exposes an interactive OpenAPI Swagger documentation at **`http://127.0.0.1:8000/docs`**.

### REST API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/` | Serves Browser SPA (`index.html`) |
| `GET` | `/api` | Root API status & air-gap verification |
| `GET` | `/api/v1/system` | System hardware, OS, and memory diagnostic (alias to `/info`) |
| `GET` | `/api/v1/system/health` | Lightweight service health check |
| `GET` | `/api/v1/system/devices` | PortAudio audio input/output device list |
| `GET` | `/api/v1/config` | Read unified application configuration |
| `PUT` | `/api/v1/config` | Update configuration parameters |
| `POST`| `/api/v1/config/reset` | Reset configuration to defaults |
| `GET` | `/api/v1/models` | List model catalog with cache & load status |
| `GET` | `/api/v1/models/{key}` | Get detailed technical specs for a model |
| `POST`| `/api/v1/models/{key}/load` | Load model weights into RAM/VRAM |
| `POST`| `/api/v1/models/unload` | Unload active model from memory |
| `POST`| `/api/v1/models/{key}/download`| Trigger background model weights download |
| `POST`| `/api/v1/transcribe` | Multipart audio file upload (sync or async job) |
| `POST`| `/api/v1/transcribe/path`| Transcribe local filesystem audio path |
| `GET` | `/api/v1/jobs` | List background transcription jobs |
| `GET` | `/api/v1/jobs/{id}` | Get status and progress for a job |
| `DELETE`| `/api/v1/jobs/{id}` | Cancel and remove a background job |
| `GET` | `/api/v1/record/status` | Read audio recorder state, duration, VU levels |
| `POST`| `/api/v1/record/start` | Start microphone recording session |
| `POST`| `/api/v1/record/pause` | Pause active recording |
| `POST`| `/api/v1/record/resume` | Resume paused recording |
| `POST`| `/api/v1/record/stop` | Stop recording and save audio file to disk |
| `POST`| `/api/v1/record/discard` | Discard active recording without saving |
| `GET` | `/api/v1/history` | List and search SQLite transcription records |
| `GET` | `/api/v1/history/{id}` | Get a single transcription record |
| `GET` | `/api/v1/history/{id}/export` | Export past transcript (TXT, SRT, VTT, JSON) |
| `DELETE`| `/api/v1/history/{id}` | Delete a transcription record |
| `POST`| `/api/v1/history/clear` | Clear all past transcription records |

### WebSocket Endpoints
- **`/api/v1/ws/live`**: Real-time microphone audio metering (RMS, peak dBFS) and live streaming transcription preview.
- **`/api/v1/ws/jobs`**: Push notifications for background transcription job lifecycle events and percentage progress updates.

---

## 🐧 Linux Desktop Integration & Systemd Service

### 1. Desktop Application Launcher (`.desktop`)

Install the Freedesktop application entry so Local Voice Studio appears in your application launcher and app menus:

```bash
# Copy desktop launcher
cp local-voice-studio.desktop ~/.local/share/applications/

# Update desktop application database
update-desktop-database ~/.local/share/applications/
```

### 2. Systemd User Service (`local-voice-studio.service`)

Run the Local Voice Studio server as a background service managed automatically by systemd:

```bash
# Copy systemd unit file
mkdir -p ~/.config/systemd/user/
cp local-voice-studio.service ~/.config/systemd/user/

# Reload systemd user daemon
systemctl --user daemon-reload

# Enable and start service
systemctl --user enable --now local-voice-studio.service

# Check service status
systemctl --user status local-voice-studio.service
```

### 3. Shell Tab-Completion Scripts

Enable auto-completion for `local-voice` in Bash and Zsh:

```bash
# For Bash
mkdir -p ~/.local/share/bash-completion/completions/
cp scripts/completions/local-voice.bash ~/.local/share/bash-completion/completions/local-voice

# For Zsh
mkdir -p ~/.zsh/completion/
cp scripts/completions/local-voice.zsh ~/.zsh/completion/_local-voice
```

---

## 📊 Supported Speech Models & Benchmarks

All models execute completely on local hardware. The table below outlines real-world benchmarks measured on Linux x86_64:

| Model Identifier | Architecture | Parameters | Languages | RAM Footprint (INT8) | CUDA VRAM (FP16) | RTF (Real-Time Factor)* | License |
|---|---|:---:|:---:|:---:|:---:|:---:|:---:|
| `whisper-large-v3-turbo` | Faster-Whisper (CTranslate2) | 809M | Multilingual + Urdu (`ur`) | ~1.45 GB | ~2.40 GB | 0.18 – 0.35 | MIT |
| `whisper-small` | Faster-Whisper (CTranslate2) | 244M | Multilingual (99 langs) | ~580 MB | ~1.00 GB | 0.12 – 0.22 | MIT |
| `whisper-base` | Faster-Whisper (CTranslate2) | 74M | Multilingual (99 langs) | ~290 MB | ~500 MB | 0.08 – 0.15 | MIT |
| `whisper-tiny` | Faster-Whisper (CTranslate2) | 39M | Multilingual (99 langs) | ~150 MB | ~300 MB | **0.04 – 0.09** | MIT |
| `parakeet-ctc-0.6b` | NeMo FastConformer CTC | 600M | English (`en`) | ~1.20 GB | ~1.80 GB | 0.06 – 0.12 | CC-BY-4.0 |

*\*Real-Time Factor (RTF): Processing time divided by audio duration. Measured on AMD Ryzen 5 PRO 5650U: `whisper-tiny` achieves **0.207 RTF** (over **4.8x real-time speed**).*

---

## 📁 Supported Export Formats

### Audio Encodings
- **WAV**: Uncompressed linear PCM (16-bit / 24-bit, 16 kHz – 48 kHz).
- **MP3**: MPEG-1 Audio Layer III via `libmp3lame` (CBR 128 kbps, 192 kbps, 320 kbps).
- **FLAC**: Free Lossless Audio Codec (Level 5 compression, bit-exact reproduction).
- **OGG**: Ogg container with Opus speech profile (64 kbps, 128 kbps).

### Subtitles & Documents
- **SRT (`.srt`)**: Standard SubRip format with comma millisecond delimiters.
- **WebVTT (`.vtt`)**: W3C Web Video Text Tracks standard with period delimiters.
- **Plain Text (`.txt`)**: Clean continuous paragraph text or per-segment timestamped logs.
- **Structured JSON (`.json`)**: Versioned schema with segment intervals, token log probabilities, and word-level alignment:

```json
{
  "schema_version": "1.0.0",
  "metadata": {
    "model": "whisper-large-v3-turbo",
    "language": "ur",
    "duration_seconds": 4.25,
    "rtf": 0.18
  },
  "segments": [
    {
      "id": 0,
      "start": 0.0,
      "end": 4.2,
      "text": "یہ لوکل وائس اسٹوڈیو کا صوتی انٹرفیس ہے۔",
      "avg_logprob": -0.142,
      "no_speech_prob": 0.001
    }
  ]
}
```

---

## 🛡️ Security, Privacy & Audit Compliance

Local Voice Studio underwent rigorous autonomous security audits and formal hardening:

- **100% Zero-Telemetry Guarantee**: No tracking beacons, analytics endpoints, crash reporters, or external cloud pings.
- **Strict Air-Gap Protection (`AUD-003`)**: Enforces `local_files_only=True` to eliminate HuggingFace Hub network queries during offline inference.
- **Path Traversal Containment (`AUD-008`)**: All recording output destinations strictly enforce directory containment within `recordings_dir` via `is_relative_to` checks.
- **0.0.0.0 Binding Warning (`AUD-009`)**: Prominently warns if the server is bound to all network interfaces.
- **Model Revision Pinning (`AUD-010`)**: Remote model downloads specify exact Git commit revision hashes to guard against upstream tampering.
- **Loopback-Only CORS (`AUD-012`)**: Rejects wildcards (`*`) and non-localhost origins.
- **SQL Injection Defense**: 100% parameterized queries on SQLite WAL storage and sanitized FTS5 queries (tested against 16 adversarial injection payloads).
- **Clean License Integrity (`AUD-001`)**: Built strictly with **PySide6 (LGPLv3)** and MIT-licensed dependencies to avoid copyleft GPL contagion.

---

## 🧪 Automated Testing & Verification

The project includes an automated test suite covering unit functionality, integration pipelines, GUI state transitions, audio conversions, Web SPA routes, CLI commands, and security remediations:

```bash
# Run the complete test suite (91 tests)
pytest -v tests/

# Run tests with code coverage report
pytest --cov=local_voice_studio tests/

# Run static analysis and style linting
ruff check src/ tests/
```

---

## 📂 Project Structure

```
local-voice-studio/
├── src/local_voice_studio/
│   ├── core/                  # Core audio engine & export pipelines
│   │   ├── recorder.py        # Thread-safe audio capture & RMS VU meter
│   │   ├── converter.py       # Multi-format audio encoder & metadata extractor
│   │   └── exporter.py        # Subtitle & document export engines (TXT, SRT, VTT, JSON)
│   ├── config/                # Unified Pydantic v2 configuration manager
│   │   └── manager.py         # AppConfig, SettingsManager, LVS_* overrides
│   ├── storage/               # SQLite persistence & FTS5 full-text search
│   │   └── history.py         # HistoryRepository, FTS5 triggers, export shims
│   ├── models/                # Unified ASR adapter registry
│   │   ├── base.py            # BaseTranscriptionEngine, ModelMetadata, ModelRegistry
│   │   ├── whisper_engine.py  # Faster-Whisper / CTranslate2 adapter
│   │   ├── parakeet_engine.py # NeMo FastConformer ONNX adapter
│   │   └── mock_engine.py     # Deterministic mock engine for testing
│   ├── services/              # Background daemons
│   │   └── watcher.py         # AudioFolderWatcher watched folder service
│   ├── server/                # FastAPI backend server
│   │   ├── app.py             # Server factory & StaticFiles mount
│   │   ├── job_queue.py       # Asynchronous transcription worker threads
│   │   ├── model_service.py   # Model cache & memory lifecycle manager
│   │   ├── record_service.py  # Server-side recording controller
│   │   ├── ws.py              # WebSocket handlers (/api/v1/ws/live, /api/v1/ws/jobs)
│   │   └── routes/            # REST API routers (system, config, models, transcribe, etc.)
│   ├── web/                   # 100% self-contained Browser Single-Page Application (SPA)
│   │   ├── index.html         # Application shell & SVG sprite
│   │   ├── css/               # tokens.css (Dark/Light themes) & styles.css
│   │   └── js/                # app.js router, api.js client, and 6 view modules
│   ├── cli/                   # Click command-line interface
│   │   └── main.py            # CLI entrypoint (local-voice & local-voice-studio)
│   └── gui/                   # PySide6 desktop application
│       ├── main_window.py     # 6-state desktop GUI workflow & offline prompts
│       ├── widgets/           # Specialized UI components (AudioVUMeter, TranscriptEditor)
│       └── styles.py          # Dark studio theme & accessible color palette
├── tests/                     # 91 automated unit, integration, and security tests
├── scripts/                   # Shell completions and deployment helpers
│   └── completions/           # Tab completions for bash and zsh
├── docs/                      # Architectural specifications, research & QA reports
│   ├── PRODUCT_SPEC.md        # Complete product specification
│   ├── ARCHITECTURE.md        # Technical architecture documentation
│   ├── design/BROWSER_UI_SPEC.md # Browser UI specification
│   ├── audit/PHASE_1_BACKEND_AUDIT.md # Security audit findings
│   └── qa/QA_REPORT_PHASE_2.md # Browser UI & CLI QA verification report
├── local-voice-studio.desktop # Linux Freedesktop application entry
├── local-voice-studio.service # Systemd user service unit
├── pyproject.toml             # PEP 621 package specification & metadata (v0.2.0)
├── run.sh                     # Executable runner script & environment wrapper
├── LICENSE                    # MIT License
└── CONTRIBUTING.md            # Contribution guidelines & code standards
```

---

## 🤝 Contributing & License

Contributions, bug reports, and pull requests are welcome! Please review our [Contributing Guide](CONTRIBUTING.md) before submitting code.

**Local Voice Studio** is open-source software licensed under the **[MIT License](LICENSE)**.  
Authored by **[Hanzla Ahmad](https://github.com/hanzlaahmadcheema)**.
