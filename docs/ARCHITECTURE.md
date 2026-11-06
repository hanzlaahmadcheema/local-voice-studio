# System Architecture: Local Voice Studio

## 1. Architectural Principles
1. **Separation of Concerns**: Clean isolation between Core Audio/Recording, Model Adapters, Transcription Pipelines, Storage/Export formatters, and Frontends (CLI and GUI).
2. **Unified Core Engine**: The CLI (`local-voice-studio-cli` / `python -m local_voice_studio.cli`) and GUI (`local-voice-studio-gui` / `python -m local_voice_studio.gui`) consume the exact same underlying service layer.
3. **Extensible Plugin/Adapter Pattern**: Transcription models are wrapped in standard `TranscriptionEngine` interfaces. Adding new models requires implementing a single adapter class without modifying application logic.
4. **Resilient Local Audio Pipeline**: Audio recording uses robust native bindings (`sounddevice` / ALSA / PulseAudio / `ffmpeg`) with fallback mechanisms and buffered memory frames.
5. **Zero Cloud Leaks**: Explicit design ensuring no telemetry, remote uploads, or external API calls are made during recording or transcription.

## 2. Component Diagram

```mermaid
graph TD
    UI[GUI: PyQt6 / PySide6 Desktop App] --> Core[Core Engine: StudioCore]
    CLI[CLI: Click / Argparse Command Line] --> Core
    
    subgraph Core Engine [local_voice_studio.core]
        Recorder[AudioRecorder: sounddevice / ffmpeg fallback]
        AudioConverter[AudioConverter: wav, mp3, flac, ogg/opus]
        ModelManager[ModelManager: Download, Cache & Device Config]
        TranscriptionPipeline[TranscriptionPipeline: Batch & Stream Worker]
        Exporter[TranscriptExporter: txt, srt, vtt, json]
    end

    Core --> Recorder
    Core --> AudioConverter
    Core --> ModelManager
    Core --> TranscriptionPipeline
    Core --> Exporter

    subgraph Model Adapters [local_voice_studio.models]
        AdapterBase[BaseTranscriptionEngine]
        WhisperAdapter[FasterWhisperEngine: Turbo / Large-v3 / Base]
        ParakeetAdapter[ParakeetEngine: FastConformer ONNX/NeMo]
        CustomAdapter[Fallback / Extended Engines]
    end

    TranscriptionPipeline --> AdapterBase
    AdapterBase <|-- WhisperAdapter
    AdapterBase <|-- ParakeetAdapter
    AdapterBase <|-- CustomAdapter
```

## 3. Core Engine Modules
- `local_voice_studio.core.recorder`: Thread-safe recording state machine with audio peak level meters, pause/resume/stop, ring buffer.
- `local_voice_studio.core.converter`: Multi-format audio encoding & conversion using `ffmpeg` or `soundfile` / `pydub`.
- `local_voice_studio.core.models`: Model registry, weight download manager, quantization selector (int8, float16, float32), device loader (CPU/CUDA).
- `local_voice_studio.core.transcription`: Execution engine returning standardized `TranscriptionResult` containing segments, timestamps, confidence, language detection, and token details.
- `local_voice_studio.core.exporter`: Generates `.txt`, `.srt`, `.vtt`, and `.json` outputs.

## 4. Frontend Specifications
- **CLI**: Commands for `record`, `transcribe`, `batch`, `models list`, `models download`, `info`. Supports headless servers and automated scripting.
- **GUI**: Responsive desktop interface featuring live waveform/level meter, recording control dock, model & language selectors, batch audio queue, real-time transcription status, editable transcript viewer, and one-click audio & transcript download/export.
