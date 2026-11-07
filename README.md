# Local Voice Studio

> **Polished, open-source, local-first voice recording and speech-to-text workstation with both a modern GUI and powerful CLI.**

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](pyproject.toml)
[![PySide6](https://img.shields.io/badge/GUI-PySide6%20%2F%20Qt-green.svg)](src/local_voice_studio/gui)
[![Privacy First](https://img.shields.io/badge/Privacy-100%25%20Local%20%2F%20Air--Gapped-success.svg)](docs/audit/INITIAL_AUDIT.md)

---

## Overview

**Local Voice Studio** is designed for users who require high-fidelity microphone voice capture and state-of-the-art automatic speech recognition (ASR) without ever sending audio to the cloud. Everything executes locally on your hardware.

### Key Capabilities

1. **Speak & Create Audio Files**:
   - **Direct Hardware Recording**: Low-latency capture with live 60 FPS RMS/Peak VU meter (-96 dBFS to 0 dBFS).
   - **State Machine Control**: `Start`, `Pause`, `Resume`, `Stop`, `Replay`, and `Re-record`. Paused duration is strictly excluded from output audio.
   - **Multi-Format Export**: One-click direct export to **WAV** (16/24-bit PCM), **MP3** (128k/192k/320k), **FLAC** (Lossless level 5), and **OGG/Opus** (64k/128k).
   - **Audio Import**: Drag-and-drop or file picker for existing audio files (`.wav`, `.mp3`, `.flac`, `.ogg`, `.m4a`, `.aac`, `.webm`).
   - **Sensible Naming**: Automatic timestamped filename generator (`recording_YYYYMMDD_HHMMSS.<ext>`) with path traversal sanitization.

2. **Convert Voice into Text**:
   - **Dual Model Engine**:
     - **Whisper large-v3 turbo**: State-of-the-art Urdu (`ur`), multilingual, and English transcription with 8x decoder speedup and Perso-Arabic Nastaliq/Naskh orthography support.
     - **Parakeet Unified EN 0.6B**: High-throughput, non-hallucinating FastConformer CTC architecture for pure English speech.
     - **Lightweight Variants**: Built-in support for Whisper `small`, `base`, and `tiny` for low-resource CPU environments.
   - **Language Selection**: Auto-detection or explicit language targeting (`en`, `ur`, etc.).
   - **Real-Time Observability**: Elapsed processing time, live decoding progress, RTF (Real-Time Factor), and device status.
   - **Interactive Transcript Editor**: Timecode click-to-seek audio scrubber, inline text editing, search & replace (`Ctrl+F`), and copy to clipboard.
   - **Multi-Format Subtitle & Transcript Export**: Instant downloads in **TXT** (plain & timestamped), **SRT** (SubRip with comma timecodes), **VTT** (WebVTT standard), and **JSON** (structured schema v1.0.0 with word-level timings).
   - **Batch Processing**: Concurrent/sequential folder transcription with bulk export.

3. **Privacy & Offline Guarantee**:
   - 100% offline air-gapped operation after initial model download. Zero telemetry, zero external network queries, no API keys, and no user accounts.

---

## Architecture

Both the GUI and CLI share the exact same underlying core engine (`local_voice_studio.core` and `local_voice_studio.models`):

```
local-voice-studio/
├── src/local_voice_studio/
│   ├── core/                  # Core audio & transcription pipeline
│   │   ├── recorder.py        # Thread-safe audio capture & RMS VU metering
│   │   ├── converter.py       # Multi-format encoder & audio metadata
│   │   └── exporter.py        # TXT, SRT, VTT, and JSON export engines
│   ├── models/                # Unified ASR adapter registry
│   │   ├── base.py            # BaseTranscriptionEngine & data models
│   │   ├── whisper_engine.py  # CTranslate2 / Faster-Whisper adapter
│   │   ├── parakeet_engine.py # NeMo / ONNX FastConformer adapter
│   │   └── mock_engine.py     # Deterministic mock engine for tests
│   ├── cli/                   # Click-based command-line interface
│   │   └── main.py            # CLI entrypoint (record, transcribe, batch, models, info)
│   └── gui/                   # Modern PySide6 Desktop Application
│       ├── main_window.py     # 6-state desktop GUI workflow
│       ├── widgets/           # Reusable widgets (VU meter, editor, batch dialog)
│       └── styles.py          # Dark studio theme & accessible visual system
├── tests/                     # 39 automated unit, integration, and security tests
├── docs/                      # Comprehensive specifications, research, audit, and QA
│   ├── PRODUCT_SPEC.md        # Complete product requirements
│   ├── ARCHITECTURE.md       # Technical architecture specification
│   ├── research/MODEL_RESEARCH.md # Deep-dive model benchmarks & licenses
│   ├── design/UI_UX_SPECIFICATION.md # Wireframes, visual system & tokens
│   ├── audit/INITIAL_AUDIT.md # Security, privacy & licensing findings
│   └── qa/TEST_PLAN.md        # Comprehensive QA test plan & test matrices
├── LICENSE                    # MIT License
└── LICENSE-3RD-PARTY.md       # Attribution & third-party component licenses
```

---

## Installation

### Prerequisites (Ubuntu / Linux)

Ensure `ffmpeg` and system audio libraries are available:
```bash
sudo apt-get update
sudo apt-get install -y ffmpeg libportaudio2
```

*(On Conda/Anaconda environments, PortAudio can also be installed via `conda install -c conda-forge portaudio`)*.

### Install Local Voice Studio

Clone the repository and install in editable mode:
```bash
cd /home/hanzlaahmad/OpenBot/Shared/Projects/local-voice-studio
pip install -e .
```

To install with full optional speech-model dependencies:
```bash
pip install -e ".[gui,transcription,dev]"
```

---

## Quick Start with `run.sh`

A portable executable launcher script `run.sh` is provided in the repository root:

```bash
cd ~/PersonalProjects/local-voice-studio

# 1. Launch the Qt Desktop Graphical Interface (Default)
./run.sh
# or explicitly:
./run.sh gui

# 2. Run CLI Commands directly
./run.sh info
./run.sh record -d 5 -o sample.wav
./run.sh transcribe sample.wav --model tiny --language en
./run.sh batch ./audio_folder --export-all

# 3. Run the Automated Test Suite (39 passing tests)
./run.sh test

# 4. Display help overview
./run.sh help
```

---

## Command Line Interface (CLI)

The CLI binary is accessible as `local-voice-studio` or `local-voice-studio-cli`.

### 1. Audio Recording
Record audio with a live terminal VU meter:
```bash
# Record interactively (press Ctrl+C or Enter to stop)
local-voice-studio record

# Record 10 seconds directly to MP3 (192kbps)
local-voice-studio record -d 10 -f mp3 -q 192k -o my_recording.mp3

# Record lossless FLAC
local-voice-studio record -d 15 -f flac -o speech.flac

# Pipeline mode (suppress terminal VU meter)
local-voice-studio record -d 5 -q -o test.wav
```

### 2. Audio Transcription
Transcribe single files with language selection and subtitles:
```bash
# Transcribe English audio using Whisper large-v3 turbo
local-voice-studio transcribe speech.wav --model whisper-large-v3-turbo --language en

# Transcribe Urdu audio with auto-detected language and generate SRT subtitles
local-voice-studio transcribe urdu_speech.wav --language ur --format srt -o urdu_subs.srt

# Export all formats simultaneously (TXT, SRT, VTT, JSON)
local-voice-studio transcribe meeting.mp3 --format all --output-dir ./transcripts/

# Air-gapped offline transcription (blocks network commit checks)
local-voice-studio transcribe interview.flac --offline
```

### 3. Batch Transcription
Transcribe multiple files in a folder:
```bash
local-voice-studio batch ./audio_folder/ --format srt --output-dir ./batch_results/
```

### 4. Model Management
List available models, download weights, or inspect hardware:
```bash
# View model catalog, sizes, licenses, and memory requirements
local-voice-studio models list

# Inspect model specifications
local-voice-studio models info whisper-large-v3-turbo

# Download model weights to local cache for offline use
local-voice-studio models download whisper-large-v3-turbo

# Inspect system hardware (CPU cores, AVX2, CUDA status, audio subsystems)
local-voice-studio info
```

---

## Graphical User Interface (GUI)

Launch the desktop application:
```bash
local-voice-studio-gui
# or
local-voice-studio gui
```

### GUI Highlights
- **State-Driven Workflow**: Smooth transitions between `IDLE`, `RECORDING`, `AUDIO REVIEW`, `TRANSCRIBING`, and `TRANSCRIPT EDITOR`.
- **Hardware VU Meter**: 60 FPS real-time peak and RMS audio level meter with green/amber/red grading.
- **Urdu Nastaliq / RTL Typography**: Native Right-To-Left bidirectional text rendering for Urdu with line-height safeguards to prevent diacritic clipping.
- **Audio Scrubber**: Interactive seek slider and playback control (0.75x–2.0x speeds).
- **Direct 1-Click Docks**:
  - Instant Audio Download (WAV, MP3, FLAC, OGG).
  - Instant Transcript Download (TXT, SRT, VTT, JSON).
  - Instant Clipboard Copy with visual toast confirmation.
- **Keyboard Shortcuts**:
  - `Space`: Play / Pause Audio
  - `Ctrl + R`: Start / Stop Recording
  - `Ctrl + S`: Save / Export Audio
  - `Ctrl + T`: Transcribe Current Audio
  - `Ctrl + F`: Search within Transcript
  - `Ctrl + B`: Open Batch Queue Manager

---

## Supported Formats & Models

### Supported Audio Formats
| Format | Codec | Typical Bitrate / Settings | Use Case |
|---|---|---|---|
| **WAV** | Uncompressed PCM | 16-bit / 24-bit (16kHz–48kHz) | Lossless raw recording & editing |
| **MP3** | libmp3lame | 128 kbps / 192 kbps / 320 kbps | Lightweight portable distribution |
| **FLAC** | FLAC | Compression Level 5 (Lossless) | Archival audio storage |
| **OGG** | Opus / Vorbis | 64 kbps / 128 kbps | High-efficiency web streaming |

### Supported Speech Models
| Model Key | Architecture | Languages | CPU RAM (INT8) | CUDA VRAM | License |
|---|---|---|---|---|---|
| `whisper-large-v3-turbo` | Faster-Whisper (CTranslate2) | Multilingual & Urdu (`ur`) | ~1.45 GB | ~2.4 GB (FP16) | MIT |
| `whisper-small` | Faster-Whisper (CTranslate2) | Multilingual (99 langs) | ~580 MB | ~1.0 GB | MIT |
| `whisper-base` | Faster-Whisper (CTranslate2) | Multilingual (99 langs) | ~290 MB | ~500 MB | MIT |
| `whisper-tiny` | Faster-Whisper (CTranslate2) | Multilingual (99 langs) | ~150 MB | ~300 MB | MIT |
| `parakeet-ctc-0.6b` | NeMo FastConformer CTC | English (`en`) | ~1.2 GB | ~1.8 GB | CC-BY-4.0 |

---

## Quality Assurance & Verification

Run the full automated test suite (39 tests):
```bash
pytest -v tests/
```

Run test suite with code coverage:
```bash
pytest --cov=local_voice_studio tests/
```

Run static analysis & code style check:
```bash
ruff check src tests
```

---

## Security, Privacy & Air-Gap Compliance

Local Voice Studio was developed under rigorous autonomous audit controls (`docs/audit/INITIAL_AUDIT.md`):
- **Zero Remote Telemetry**: No tracking beacons, analytics, or external phone-home logic.
- **Strict Offline Flag**: Enforces `local_files_only=True` to prevent HuggingFace Hub network checks when offline.
- **Safe Path Sanitization**: Defends against directory traversal via regex sanitization and directory containment validation (`AUD-002`).
- **Secure Atomic Temp Files**: Uses randomized `tempfile.NamedTemporaryFile` to prevent symlink race vulnerabilities (`AUD-004`).
- **License Integrity**: Standardized on PySide6 (LGPLv3) and MIT-compatible dependencies, avoiding copyleft GPL contagion on application code (`AUD-001`).

---

## Contributing & License

Local Voice Studio is licensed under the [MIT License](LICENSE).
Third-party component notices and licenses are documented in [LICENSE-3RD-PARTY.md](LICENSE-3RD-PARTY.md).
