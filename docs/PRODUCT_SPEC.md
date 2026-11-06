# Product Specification: Local Voice Studio

## 1. Executive Summary
**Local Voice Studio** is an open-source, local-first voice recording and speech-to-text workstation with both a Graphical User Interface (GUI) and a Command Line Interface (CLI). It operates 100% locally with zero cloud dependencies, mandatory accounts, or subscription barriers, respecting user privacy.

## 2. Core Capabilities

### 2.1 Audio Recording & File Creation
- **Microphone Capture**: Local hardware microphone recording with live audio level feedback (RMS meter) and elapsed recording timer.
- **State Machine Controls**: Start, Pause, Resume, Stop, Replay, and Re-record.
- **Export Formats**: Multi-format audio export supporting WAV (uncompressed PCM), MP3, FLAC (lossless compressed), and OGG/Opus with selectable quality/bitrate options.
- **Import Capability**: Import external audio files (WAV, MP3, FLAC, OGG, M4A, AAC, WEBM) via file picker or drag-and-drop.
- **Immediate Downloads/Saves**: One-click direct save action to local disk with sensible auto-naming (`recording_YYYYMMDD_HHMMSS.<ext>`).

### 2.2 Local Speech-to-Text Transcription
- **Model Support**:
  - **Parakeet Unified EN 0.6B**: High-throughput, low-latency streaming/offline English ASR (FastConformer CTC/RNNT).
  - **Whisper large-v3 turbo**: Multilingual transcription with deep support for Urdu, English, and 90+ languages.
  - **Modular Model Registry**: Extensible adapter pattern supporting tiny/base/small/medium/turbo whisper models (via Faster-Whisper / CTranslate2 / ONNX / Whisper.cpp) and NeMo/ONNX Parakeet architectures.
- **Language Selection**: Explicit language targeting (e.g., Urdu `ur`, English `en`) plus automatic language detection.
- **Progress & Observability**: Real-time progress bar/indicators, elapsed processing time, error diagnostics, and hardware usage metrics.
- **Interactive Transcript Editor**: Rich editable text viewer with search, timestamp toggle, copy to clipboard, and instant download.
- **Transcript Formats**: Plain text (`.txt`), SubRip Subtitles (`.srt`), WebVTT (`.vtt`), and structured JSON with word/segment timestamps (`.json`).
- **Batch Processing**: Multi-file queuing and sequential/parallel transcription for folder or multi-file inputs.

## 3. System Constraints & Requirements
- **Target OS**: Linux (Ubuntu 22.04+ / Debian / PopOS / Arch / Fedora), architected for future cross-platform compatibility (macOS, Windows).
- **Offline Guarantee**: Complete air-gapped operation after initial model weights download.
- **Hardware Agnostic**: Automatic device selection: NVIDIA CUDA if available; highly optimized multi-threaded CPU execution (INT8/FP16/FP32 via CTranslate2 / ONNXRuntime / OpenVINO) when running without a discrete GPU.
- **Shared Core Engine**: Zero logic duplication between GUI and CLI. Both wrap the same underlying `local_voice_studio.core` library.
