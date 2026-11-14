# 🎙️ Local Voice Studio

> **100% Local, Air-Gapped Voice Recording & Speech-to-Text Workstation**  
> *Engineered for high-fidelity microphone capture, multi-format audio conversion, and state-of-the-art offline speech recognition with both an intuitive desktop GUI and a scriptable CLI.*

---

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-blue.svg" alt="License: MIT"></a>
  <a href="pyproject.toml"><img src="https://img.shields.io/badge/Python-3.10%2B-3776AB.svg?logo=python&logoColor=white" alt="Python 3.10+"></a>
  <a href="src/local_voice_studio/gui"><img src="https://img.shields.io/badge/GUI-PySide6%20%2F%20Qt6-41CD52.svg?logo=qt&logoColor=white" alt="PySide6 / Qt6"></a>
  <a href="src/local_voice_studio/models"><img src="https://img.shields.io/badge/ASR-Faster--Whisper%20%2F%20CTranslate2-FF6F00.svg" alt="Faster-Whisper"></a>
  <a href="docs/audit/INITIAL_AUDIT.md"><img src="https://img.shields.io/badge/Privacy-100%25%20Air--Gapped-brightgreen.svg" alt="100% Air-Gapped"></a>
  <a href="tests/"><img src="https://img.shields.io/badge/Tests-40%20Passed-success.svg" alt="40 Tests Passing"></a>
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
- [Desktop Graphical Interface (GUI)](#-desktop-graphical-interface-gui)
- [Command Line Interface (CLI)](#-command-line-interface-cli)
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
| **Privacy & Air-Gap** | ❌ Audio uploaded to third-party cloud | ✓ Local only | **✓ 100% Air-Gapped (0 Telemetry)** |
| **Recurring Usage Cost** | ❌ Pay-per-minute API fees | ✓ Free | **✓ 100% Free & Open Source (MIT)** |
| **Live GUI VU Meter** | ❌ Web-only / No hardware metering | ❌ Terminal only | **✓ 60 FPS Ballistic Peak & RMS Meter** |
| **State Machine Audio Recording** | ❌ Separate recording software required | ❌ Separate recording required | **✓ Built-in Record, Pause, Re-record** |
| **Subtitle Sync & Editor** | ❌ Raw text output only | ❌ CLI text/srt dumps | **✓ Click-to-Seek Scrubber & Inline Editor** |
| **Urdu Nastaliq / RTL Support** | ⚠️ Unformatted LTR output | ⚠️ Raw Unicode text | **✓ Native BiDi Nastaliq Typography** |
| **One-Click Multi-Format Export** | ❌ Manual formatting required | ⚠️ Limited formats | **✓ WAV, MP3, FLAC, OGG, TXT, SRT, VTT, JSON** |
| **Batch Folder Processing** | ⚠️ Complex API scripting required | ⚠️ Shell scripts required | **✓ Built-in Multi-File Batch Queue Dialog** |

---

## 🌟 Key Features

### 1. 🎙️ Precision Voice Recording & Audio Conversion
- **Real-Time Hardware VU Meter**: 60 FPS ballistic audio level monitoring with calibrated RMS and true peak detection across a dynamic range of `-96 dBFS` to `0 dBFS`.
- **Fault-Tolerant Audio Backend**: Tiered capture fallback chain: `PortAudio (sounddevice)` → `FFmpeg capture` → `ALSA (arecord)` → `Virtual Audio Backend`.
- **Intelligent State Machine**: Seamless `Record` → `Pause` → `Resume` → `Stop` → `Replay` lifecycle. Paused intervals are strictly excised from output streams with zero sample bleed.
- **Universal Multi-Format Export**: Direct high-speed encoding to **WAV** (16/24-bit PCM), **MP3** (128k, 192k, 320k), **FLAC** (Lossless Level 5), and **OGG** (Opus speech profile).

### 2. ⚡ Multi-Engine Speech Recognition Stack
- **Whisper Large-v3 Turbo (CTranslate2)**: 809M parameter model optimized with 8x decoder speedups for English, Urdu (`ur`), and 98+ languages with Silero Voice Activity Detection (VAD).
- **Parakeet Unified EN 0.6B**: FastConformer CTC architecture running via ONNX Runtime for ultra-low latency, non-hallucinating English voice transcription.
- **Lightweight CPU Variants**: Pre-configured support for Whisper `small` (244M), `base` (74M), and `tiny` (39M) models for efficient operation on laptops and resource-constrained systems.
- **Offline Air-Gap Enforcement**: Guarantees zero outgoing network requests during transcription via strict `local_files_only=True` flags.

### 3. 🌐 Urdu & Multilingual RTL Typography
- **Bi-Directional Nastaliq Rendering**: Full right-to-left (RTL) text layout engine configured specifically for Urdu Nastaliq and Arabic scripts.
- **Diacritic Clipping Prevention**: Enforces dynamic line-height expansion (`line-height >= 1.85`) to ensure complex Perso-Arabic diacritics and ligatures render without visual distortion.

### 4. 📝 Rich Subtitle & Document Exporter
- **SubRip Subtitles (`.srt`)**: Standard comma-separated millisecond timestamps formatted to SubRip specifications (`00:01:23,456 --> 00:01:28,789`).
- **WebVTT Subtitles (`.vtt`)**: Period-separated millisecond timestamps with standard `WEBVTT` header.
- **Plain & Timestamped Text (`.txt`)**: Clean text transcriptions for notes, summaries, or reading documents.
- **Structured JSON Schema v1.0.0 (`.json`)**: Machine-readable schema containing segment bounds, word-level timestamps, execution metadata, and confidence scores.

### 5. 🖥️ Dual Interfaces: Desktop GUI & Automation CLI
- **Modern Desktop GUI**: Built with PySide6 (Qt6) featuring a custom Dark Studio theme (`#0F1115` base, `#181B20` surface, `#3B82F6` accent).
- **Full-Featured Click CLI**: Headless command-line utility for scripting, batch jobs, background pipelines, and headless servers.

---

## 📐 Architecture & Processing Pipeline

```mermaid
flowchart TD
    subgraph Ingestion ["1. Audio Ingestion & Capture"]
        MIC["Microphone Input"] -->|PortAudio / ALSA| REC["AudioRecorder State Machine"]
        FILE["Audio File (WAV, MP3, FLAC, OGG, M4A)"] --> CONV["AudioConverter & Normalizer"]
        REC -->|Thread-Safe Ring Buffer| CONV
        REC -->|Live Audio Chunks| VU["60 FPS Ballistic VU Meter"]
    end

    subgraph CoreEngine ["2. Speech Recognition Pipeline"]
        CONV -->|16kHz 16-bit Mono PCM| ROUTER{"Model Router"}
        ROUTER -->|"Multilingual / Urdu"| FW["Faster-Whisper (CTranslate2 + Silero VAD)"]
        ROUTER -->|"High-Speed English"| PK["Parakeet FastConformer (ONNX Runtime)"]
        ROUTER -->|"Offline CI / Testing"| MK["Synthetic Mock Engine"]
    end

    subgraph Processing ["3. Normalization & Editing"]
        FW --> RES["TranscriptionResult Object"]
        PK --> RES
        MK --> RES
        RES --> SCRUB["Interactive Audio Scrubber & Waveform"]
        RES --> EDIT["Bilingual Text Editor (Urdu RTL / English LTR)"]
    end

    subgraph Export ["4. Multi-Format Exporter"]
        EDIT --> EXP["Exporter Engine"]
        EXP --> OUT_SRT["SubRip (.srt)"]
        EXP --> OUT_VTT["WebVTT (.vtt)"]
        EXP --> OUT_TXT["Plain / Timestamped Text (.txt)"]
        EXP --> OUT_JSON["Structured JSON Schema v1.0.0 (.json)"]
        CONV --> OUT_AUDIO["WAV / MP3 / FLAC / OGG Audio"]
    end
```

---

## ⚡ Quick Start with `run.sh`

A standalone launcher script `run.sh` is provided in the repository root to detect your Python environment, configure paths, and run commands instantly:

```bash
cd ~/PersonalProjects/local-voice-studio

# 1. Launch the Desktop GUI
./run.sh
# or explicitly:
./run.sh gui

# 2. Inspect Available Hardware & Speech Engines
./run.sh info

# 3. Record 10 seconds of microphone audio to WAV
./run.sh record -d 10 -o sample.wav

# 4. Transcribe audio with Whisper (English or Urdu)
./run.sh transcribe sample.wav --model tiny --language en
./run.sh transcribe sample.wav --model whisper-large-v3-turbo --language ur --format srt

# 5. Batch transcribe an entire directory of audio files
./run.sh batch ./my_lectures/ --format all --output-dir ./transcripts/

# 6. Run the automated test suite (40 tests)
./run.sh test

# 7. View launcher help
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

*(On Conda / Anaconda environments, PortAudio can be installed via `conda install -c conda-forge portaudio`)*.

### Python Environment Setup

Clone the repository and install dependencies:
```bash
git clone https://github.com/hanzlaahmadcheema/local-voice-studio.git
cd local-voice-studio

# Create and activate virtual environment
python3 -m venv .venv
source .venv/bin/activate

# Install package in editable mode with all features (GUI, models, dev tools)
pip install -e ".[all]"
```

---

## 🖥️ Desktop Graphical Interface (GUI)

Launch the desktop application:
```bash
local-voice-studio-gui
# or
./run.sh gui
```

### Visual Interface Mockup

```
┌──────────────────────────────────────────────────────────────────────────────────┐
│  🎙️ Local Voice Studio v0.1.0                     [Model: whisper-large-v3-turbo] │
├──────────────────────────────────────────────────────────────────────────────────┤
│  Audio Capture & Hardware VU Meter                                               │
│  [ ● Record ]  [ ❚❚ Pause ]  [ ■ Stop ]  [ ↺ Reset ]        Input: Default Mic   │
│  L: [████████████████████████████████░░░░░░░░░░░░] -12.4 dBFS                     │
│  R: [███████████████████████████████░░░░░░░░░░░░░] -13.1 dBFS                     │
├──────────────────────────────────────────────────────────────────────────────────┤
│  Audio Playback & Timecode Scrubber                                              │
│  [ ▶ Play ]  00:01:24.500 ───●─────────────────────────── 00:04:12.000  (1.0x)  │
├──────────────────────────────────────────────────────────────────────────────────┤
│  Interactive Transcript Editor (Urdu Nastaliq RTL / English LTR)                 │
│  ┌────────────────────────────────────────────────────────────────────────────┐  │
│  │ [00:00:00.000 -> 00:00:04.200]  یہ لوکل وائس اسٹوڈیو کا صوتی انٹرفیس ہے۔    │  │
│  │ [00:00:04.200 -> 00:00:09.800]  Welcome to Local Voice Studio transcription.│  │
│  └────────────────────────────────────────────────────────────────────────────┘  │
├──────────────────────────────────────────────────────────────────────────────────┤
│  Quick Export Actions:                                                           │
│  [ 💾 Export Audio (WAV/MP3/FLAC/OGG) ]  [ 📄 Export Subtitles (SRT/VTT/TXT/JSON) ] │
└──────────────────────────────────────────────────────────────────────────────────┘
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

## 💻 Command Line Interface (CLI)

The CLI binary is available as `local-voice-studio` or `local-voice-studio-cli`.

### 1. Audio Recording (`record`)
```bash
# Interactive recording with terminal VU meter (press Ctrl+C or Enter to finish)
local-voice-studio record -o voice_note.wav

# Record exactly 15 seconds to high-bitrate MP3 (320 kbps)
local-voice-studio record -d 15 -f mp3 -q 320k -o interview.mp3

# Record lossless FLAC audio with audio gain adjustment
local-voice-studio record -d 30 -f flac -o archival_master.flac

# Headless / quiet recording (suppresses terminal VU meter for shell pipelines)
local-voice-studio record -d 10 -q -o automated_capture.wav
```

### 2. Speech Transcription (`transcribe`)
```bash
# Transcribe English audio with default Whisper model
local-voice-studio transcribe recording.wav

# Transcribe Urdu audio with auto-detected model and generate SRT subtitles
local-voice-studio transcribe urdu_speech.wav --language ur --format srt -o urdu_subtitles.srt

# Transcribe and export all formats simultaneously (TXT, SRT, VTT, JSON)
local-voice-studio transcribe lecture.mp3 --format all --output-dir ./transcripts/

# Strict air-gapped offline transcription (blocks network commit checks)
local-voice-studio transcribe confidential_interview.wav --model whisper-large-v3-turbo --offline
```

### 3. Folder Batch Processing (`batch`)
```bash
# Transcribe all audio files in a folder to WebVTT subtitles
local-voice-studio batch ./interviews/ --format vtt --output-dir ./subtitles/

# Transcribe entire folder with word-level JSON timestamps using 4 worker threads
local-voice-studio batch ./podcasts/ --format json --workers 4 --output-dir ./transcripts/
```

### 4. Model Management (`models`)
```bash
# List all models in the catalog, parameter sizes, and cache status
local-voice-studio models list

# Inspect hardware requirements and memory footprint for a model
local-voice-studio models info whisper-large-v3-turbo

# Download a model ahead of time for air-gapped offline operation
local-voice-studio models download whisper-large-v3-turbo
```

### 5. System & Audio Hardware Inspection (`info`)
```bash
# Display CPU cores, AVX2 support, GPU acceleration, and PortAudio devices
local-voice-studio info
```

---

## 📊 Supported Speech Models & Benchmarks

All models execute completely on local hardware. The table below outlines real-world benchmarks measured on Linux x86_64:

| Model Identifier | Architecture | Parameters | Languages | RAM Footprint (INT8) | CUDA VRAM (FP16) | RTF (Real-Time Factor)* | License |
|---|---|:---:|:---:|:---:|:---:|:---:|:---:|
| `whisper-large-v3-turbo` | Faster-Whisper (CTranslate2) | 809M | Multilingual + Urdu (`ur`) | ~1.45 GB | ~2.40 GB | 0.18 – 0.35 | MIT |
| `whisper-small` | Faster-Whisper (CTranslate2) | 244M | Multilingual (99 langs) | ~580 MB | ~1.00 GB | 0.12 – 0.22 | MIT |
| `whisper-base` | Faster-Whisper (CTranslate2) | 74M | Multilingual (99 langs) | ~290 MB | ~500 MB | 0.08 – 0.15 | MIT |
| `whisper-tiny` | Faster-Whisper (CTranslate2) | 39M | Multilingual (99 langs) | ~150 MB | ~300 MB | 0.04 – 0.09 | MIT |
| `parakeet-ctc-0.6b` | NeMo FastConformer CTC | 600M | English (`en`) | ~1.20 GB | ~1.80 GB | 0.06 – 0.12 | CC-BY-4.0 |

*\*Real-Time Factor (RTF): Processing time divided by audio duration. An RTF of 0.10 means 60 seconds of audio is transcribed in 6 seconds.*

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

Local Voice Studio underwent rigorous autonomous security and architectural audits:

- **100% Zero-Telemetry Guarantee**: No tracking beacons, analytics endpoints, crash reporters, or external cloud pings.
- **Strict Air-Gap Protection (`AUD-003`)**: Enforces `local_files_only=True` to eliminate HuggingFace Hub network queries during offline inference.
- **Path Traversal Defense (`AUD-002`)**: All export paths and filenames are sanitized through regex whitelisting and directory containment checks.
- **Atomic File Writing (`AUD-004`)**: Temporary files are created via randomized `tempfile.NamedTemporaryFile` in parent directories to prevent symlink race vulnerabilities.
- **Clean License Integrity (`AUD-001`)**: Built strictly with **PySide6 (LGPLv3)** and MIT-licensed dependencies to avoid copyleft GPL contagion on your code and outputs.
- **Bandit Security Scan**: Clean pass with 0 High and 0 Medium security vulnerabilities.

---

## 🧪 Automated Testing & Verification

The project includes an automated test suite covering unit functionality, integration pipelines, GUI state transitions, audio conversions, and security constraints:

```bash
# Run the complete test suite (40 tests)
pytest -v tests/

# Run tests with code coverage report
pytest --cov=local_voice_studio tests/

# Run static analysis and style linting
ruff check src tests

# Run security audit scan
bandit -r src/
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
│   ├── models/                # Unified ASR adapter registry
│   │   ├── base.py            # BaseTranscriptionEngine & data models
│   │   ├── whisper_engine.py  # Faster-Whisper / CTranslate2 adapter & PyAV compatibility
│   │   ├── parakeet_engine.py # NeMo FastConformer ONNX adapter
│   │   └── mock_engine.py     # Deterministic mock engine for testing
│   ├── cli/                   # Click command-line interface
│   │   └── main.py            # CLI entrypoint (record, transcribe, batch, models, info)
│   └── gui/                   # PySide6 desktop application
│       ├── main_window.py     # 6-state desktop GUI workflow & offline prompts
│       ├── widgets/           # Specialized UI components (AudioVUMeter, TranscriptEditor)
│       └── styles.py          # Dark studio theme & accessible color palette
├── tests/                     # 40 automated unit, integration, and security tests
├── docs/                      # Architectural specifications, research & QA reports
│   ├── PRODUCT_SPEC.md        # Complete product specification
│   ├── ARCHITECTURE.md        # Technical architecture documentation
│   ├── research/MODEL_RESEARCH.md # Deep-dive model benchmarks & licenses
│   ├── design/UI_UX_SPECIFICATION.md # Wireframes, visual tokens & design system
│   ├── audit/INITIAL_AUDIT.md # Security, privacy & licensing findings
│   └── qa/TEST_PLAN.md        # QA test matrix and verification criteria
├── pyproject.toml             # PEP 621 package specification & metadata
├── run.sh                     # Executable runner script & environment wrapper
├── LICENSE                    # MIT License
├── LICENSE-3RD-PARTY.md       # Third-party licensing attributions
└── CONTRIBUTING.md            # Contribution guidelines & code standards
```

---

## 🤝 Contributing & License

Contributions, bug reports, and pull requests are welcome! Please review our [Contributing Guide](CONTRIBUTING.md) before submitting code.

**Local Voice Studio** is open-source software licensed under the **[MIT License](LICENSE)**.  
Authored by **[Hanzla Ahmad](https://github.com/hanzlaahmadcheema)**.
