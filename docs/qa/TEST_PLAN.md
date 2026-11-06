# Quality Assurance Test Plan & Verification Matrix
## Project: Local Voice Studio
**Document Reference**: `LVS-QA-PLAN-001`  
**Version**: `1.0.0`  
**Date**: November 6, 2026  
**Status**: APPROVED / ACTIVE  
**Owner**: Browser QA Tester  
**Reviewed By**: Chief (Project Lead), Engineer (Core Architect), Auditor (Security & Compliance)

---

## 1. Executive Summary & Quality Objectives

### 1.1 Objective
This Quality Assurance Test Plan defines the end-to-end verification strategy, execution matrix, compliance criteria, and defect governance for **Local Voice Studio**. The mission is to validate that the local-first voice recording and speech-to-text workstation behaves reliably, securely, and accessibly across both Command Line Interface (CLI) and Graphical User Interface (GUI) environments without relying on external cloud APIs or leaking telemetry.

### 1.2 Core Quality Mandates
1. **Zero Cloud Leaks**: Validate 100% local, air-gapped execution during audio capture, conversion, and transcription. No network sockets must be opened during inference.
2. **Audio Fidelity & Integrity**: Guarantee sample-accurate recording, pause-exclusion math, and bit-exact multi-format conversion (WAV, MP3, FLAC, OGG).
3. **Multilingual ASR Precision**: Verify speech-to-text accuracy and script fidelity for English (Parakeet 0.6B CTC and Whisper) and Urdu (Whisper large-v3 turbo, Perso-Arabic Nastaliq/Naskh typography, RTL layout).
4. **Format & Timecode Conformance**: Enforce strict syntax adherence for subtitle and transcript exports (`.txt`, `.srt`, `.vtt`, `.json`).
5. **Robust Exception & Edge Case Handling**: Prevent buffer overflows, memory accumulation, symlink races, audio device dropouts, and thread deadlocks.

### 1.3 Test Environments & Hardware Baselines
- **Primary Host Platform**: Linux x86_64 (Kernel 5.15+, Ubuntu 22.04 LTS / Debian 12 / PopOS / Arch / Fedora).
- **Reference CPU**: AMD Ryzen 5 PRO 5650U (6 Cores / 12 Threads, AVX2 enabled).
- **Reference RAM**: 16 GB DDR4 (INT8 budget <= 2.0 GB RSS during active transcription).
- **Secondary GPU Target**: NVIDIA GeForce RTX 3060 / 4060 (Compute Capability 8.6+, 6GB+ VRAM, CUDA 12.x).
- **Audio Subsystems**: ALSA, PulseAudio, PipeWire, and virtual dummy loopback devices (`snd-dummy`, PortAudio virtual capture).
- **Python Runtime**: Python 3.10 – 3.14 (packaged via modern `pyproject.toml`).

---

## 2. Test Strategy & Scope Matrix

```mermaid
graph TD
    subgraph Testing Pyramid
        Unit[Unit & Component Tests: Core Recorder, Converter, Exporters, Adapters]
        Integration[Integration Tests: CLI Pipeline, Subprocess Audio, Model Registry]
        E2E_GUI[GUI End-to-End Tests: Qt Event Loop, VU Meter Ballistics, Audio Scrubber, RTL Editor]
        Stress[Stress & Security Tests: Memory Leaks, Air-Gap Socket Scans, Symlink Races, Long Audio]
    end
    Unit --> Integration
    Integration --> E2E_GUI
    E2E_GUI --> Stress
```

### 2.1 Test Levels & Tooling
| Level | Scope | Execution Framework | Pass Threshold |
| :--- | :--- | :--- | :--- |
| **Unit Testing** | State machines, timecode math, format encoders, model registry catalog. | `pytest`, `pytest-cov`, `pytest-mock` | 100% pass, >=85% line coverage |
| **Integration Testing**| Audio backend fallback hierarchy (`sounddevice` -> `ffmpeg` -> `arecord` -> `virtual`). | `pytest`, `sox`, `ffmpeg`, `sndfile-info` | 100% pass |
| **CLI Functional** | Arg parsing, stdin/stdout pipelines, exit codes, batch globbing. | `pytest-subprocess`, Bash test harness | 100% pass, zero unhandled tracebacks |
| **GUI End-to-End** | 6 GUI states, canvas render, VU meters, audio scrubbing, transcript editor. | `pytest-qt`, QtBot, GUI headless offscreen platform | Zero crashes, WCAG AA compliance |
| **ASR Linguistic** | English & Urdu test corpus evaluation, WER/CER measurement, RTL text rendering. | Ground-truth benchmark harness | WER <= 8% EN, CER <= 6% UR |
| **Security & Privacy** | Local network audit, temp file isolation, traversal sanitization. | `tcpdump`, `unshare -n`, static audit | 0 external connections, 0 high vulnerabilities |

---

## 3. Section 1: Audio Recording Journey Test Suite

### 3.1 Test Cases: State Machine & Controls
| Test Case ID | Title | Pre-Conditions | Test Procedure | Expected Result | Severity |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `TC-REC-001` | Clean Initial State | Application launched. | Query recorder state on fresh boot. | Recorder is in `IDLE` state. Buffer frames = 0, elapsed time = 0.00s. | Critical |
| `TC-REC-002` | Normal Start Recording | System audio device available. | Invoke `recorder.start()`. Speak into mic or feed 440 Hz test tone. | State transitions to `RECORDING`. Worker thread starts. Frames accumulate. | Critical |
| `TC-REC-003` | Pause Recording State | Recorder is `RECORDING` for 5.0s. | Invoke `recorder.pause()`. Wait 3.0s in paused state. | State transitions to `PAUSED`. Buffer frame accumulation pauses. Timer freezes at 5.0s. | High |
| `TC-REC-004` | Resume Recording State | Recorder is `PAUSED` at 5.0s. | Invoke `recorder.resume()`. Record audio for an additional 4.0s. | State returns to `RECORDING`. Timer resumes from 5.0s to 9.0s. | High |
| `TC-REC-005` | Stop Recording Execution | Recorder is `RECORDING` (total active 9.0s). | Invoke `recorder.stop()`. | State transitions to `STOPPED`. Capture stream closed. Output audio file or raw buffer returned with exact active duration (9.0s +/- 50ms). | Critical |
| `TC-REC-006` | Pause Duration Exclusion | Recorder run: 3s record, 5s pause, 2s record, stop. | Measure output file header duration and timestamp calculations. | Duration is exactly 5.0s active time. Paused 5s is completely excluded from audio stream. | Critical |
| `TC-REC-007` | Rapid Toggle Transitions | Recorder in `IDLE`. | Rapidly cycle: `start` -> `pause` -> `resume` -> `pause` -> `stop` within 500ms. | Thread-safe locks prevent race condition or deadlocks. No audio buffer corruption. Clean transition to `STOPPED`. | High |
| `TC-REC-008` | Invalid State Transitions | Recorder in `IDLE`. | 1. Call `pause()` while `IDLE`.<br>2. Call `resume()` while `RECORDING`.<br>3. Call `start()` while already `RECORDING`. | `InvalidStateError` raised with descriptive message. State machine remains intact. | Medium |

### 3.2 Test Cases: Audio Level Meters & Ballistics
| Test Case ID | Title | Test Audio Input | Expected Measurement | Acceptance Criteria |
| :--- | :--- | :--- | :--- | :--- |
| `TC-REC-009` | Digital Silence Baseline | Zero input (all samples = 0.0). | RMS = 0.0, Peak = 0.0, dBFS = -96.0 dBFS (or noise floor). | Normalized level = 0.00. No phantom visual spikes. |
| `TC-REC-010` | 1 kHz Sine Tone Calibration | Pure sine wave at -20 dBFS. | RMS = -23.01 dBFS (+/-0.5 dB), Peak = -20.0 dBFS. | Meter displays steady green zone (safe speech range). |
| `TC-REC-011` | Loud Speech / Amber Warning | High energy speech at -6 dBFS. | RMS = -9.0 dBFS, Peak = -6.0 dBFS. | VU meter enters amber zone (optimal punchy speech). |
| `TC-REC-012` | Clipping Detection & Alert | Square wave or overloaded tone at 0.0 dBFS (clipping). | Peak = 0.0 dBFS (amplitude >= 1.0). | Clipping indicator illuminates red; hold latch stays lit for >=1.5s to warn user. |
| `TC-REC-013` | Level Meter Callback Frequency | 10 seconds of active recording. | Monitor callback delivery rate. | Callback invoked every 30ms to 50ms (20-33 Hz) without choking main UI event loop. |

### 3.3 Test Cases: Hardware Capture Fallback Hierarchy
| Test Case ID | Target Configuration | Simulated Environment | Expected Behavior |
| :--- | :--- | :--- | :--- |
| `TC-REC-014` | PortAudio / sounddevice (Primary) | Default ALSA / PulseAudio device present. | Captures at native 16,000 Hz or 44,100 Hz mono/stereo with lowest latency (<25ms). |
| `TC-REC-015` | FFmpeg Subprocess Fallback | PortAudio disabled / blocked. | Automatically spawns `ffmpeg -f alsa -i default` subprocess pipeline without crashing app. |
| `TC-REC-016` | Arecord Subprocess Fallback | Both PortAudio and ffmpeg unavailable. | Falls back to Linux native `arecord -D default -f S16_LE -r 16000`. |
| `TC-REC-017` | Virtual Synthetic Fallback | Fully headless Docker container with 0 audio hardware. | Automatically engages `VirtualAudioBackend` emitting simulated sine wave speech frames for headless CI. |
| `TC-REC-018` | Dynamic Device Disconnection | Microphone physically unplugged during active recording. | Capture catches `DeviceUnavailableError`. Recorder stops cleanly, persists all audio recorded up to the disconnect timestamp (`recording_salvaged_<timestamp>.wav`). Zero data loss. |

---

## 4. Section 2: Audio Format Export Verification Test Suite

### 4.1 Test Cases: Format Encoding & Specification Matrix
| Test Case ID | Output Format | Encoding Parameters | Verification Tool & Command | Success Criteria |
| :--- | :--- | :--- | :--- | :--- |
| `TC-EXP-001` | WAV (Uncompressed PCM) | 16-bit Little Endian, 16000 Hz, Mono | `sndfile-info output.wav` | Header: RIFF (little-endian) data, WAVE audio, Microsoft PCM, 16 bit, mono 16000 Hz. |
| `TC-EXP-002` | WAV Broadcast / Studio | 24-bit PCM, 48000 Hz, Stereo | `ffprobe -i output.wav` | Audio: pcm_s24le, 48000 Hz, stereo, s32 (24 bit), 2304 kb/s. |
| `TC-EXP-003` | MP3 Voice Standard | CBR 128 kbps, 44100 Hz, Mono | `ffprobe -v error -show_entries stream=codec_name,bit_rate -of json output.mp3` | Codec: `mp3`, Bitrate within 128 kbps (+/- 5%), valid ID3v2 container. |
| `TC-EXP-004` | MP3 High Quality | VBR V0 (~240-260 kbps) / CBR 320 kbps | `mediainfo output.mp3` | High-frequency content preserved up to 20 kHz without MP3 lowpass muffling. |
| `TC-EXP-005` | FLAC Lossless | Compression Level 5, 16-bit, 16000 Hz | `flac -t output.flac` | Bit-exact sample reconstruction against source PCM. `flac -t` returns `ok`. |
| `TC-EXP-006` | OGG / Opus | Opus codec, 64 kbps voice profile | `ogginfo output.ogg` | Vorbis/Opus stream valid, zero truncated packets, vendor string present. |

### 4.2 Test Cases: Audio Integrity & Metadata
| Test Case ID | Title | Test Steps | Expected Outcome |
| :--- | :--- | :--- | :--- |
| `TC-EXP-007` | Duration Parity Across Formats | Take 30.000s master WAV. Convert to MP3, FLAC, and OGG. | All converted files report duration of 30.000s (+/- 25ms due to encoder container padding). |
| `TC-EXP-008` | Auto-Naming Format | Trigger direct 1-click export with no user-specified name. | Filename matches pattern `recording_YYYYMMDD_HHMMSS.<ext>` with current local timestamp. |
| `TC-EXP-009` | Path Traversal Protection (AUD-002) | Supply filename prefix `../../../../tmp/malicious` or `foo/../../bar`. | Converter sanitizes or isolates filename using `Path(prefix).name`; prevents writing outside target directory. |
| `TC-EXP-010` | Non-Ascii & Unicode Paths | Export audio to `/home/user/آوازیں/ریکارڈنگ_01.wav`. | File writes successfully; UTF-8 file paths supported without encoding errors. |
| `TC-EXP-011` | Overwrite Collision Avoidance | Export twice within the same second to default directory. | File 2 appends incremental suffix (e.g., `recording_20261106_150000_1.wav`) without silently overwriting File 1. |

---

## 5. Section 3: Speech-to-Text Transcription Test Suite

### 5.1 Test Cases: Model Selection & Language Targets
| Test Case ID | Model Under Test | Language Target | Test Input Audio | Expected Performance & Script Output |
| :--- | :--- | :--- | :--- | :--- |
| `TC-ASR-001` | `parakeet-ctc-0.6b` | English (`en`) | 15s clean English speech: *"Welcome to Local Voice Studio, your private voice workstation."* | Output matches ground truth. Latency < 1.0s on CPU (RTF < 0.20). Punctuation and capitalization normalized. |
| `TC-ASR-002` | `whisper-large-v3-turbo` | Urdu (`ur`) | 20s formal Urdu speech: *"مقامی آواز سٹوڈیو میں خوش آمدید، یہ مکمل طور پر محفوظ ہے۔"* | Correct Perso-Arabic Urdu script (`خوش آمدید`). Word order and Nastaliq orthography preserved. |
| `TC-ASR-003` | `whisper-large-v3-turbo` | Code-Switching (Urdu + English) | *"آج ہم AI transcription کے ماڈلز کا جائزہ لے رہے ہیں۔"* | Accurate bilingual code-switching; Latin alphabet used for "AI transcription" and Urdu for remainder. |
| `TC-ASR-004` | `whisper-small` (Lightweight) | English / Urdu | Standard benchmark clip (30s). | INT8 inference consumes <650 MB RAM; runs cleanly on resource-constrained hardware. |
| `TC-ASR-005` | Auto Language Detection | Language = `None` (auto) | English clip followed by Urdu clip. | Engine detects `en` (prob > 0.95) and `ur` (prob > 0.90) respectively in metadata segment. |
| `TC-ASR-006` | Mock Engine Test Harness | English / Urdu mock data | Simulated audio buffer. | Returns deterministic segment timings, tokens, and confidence values without downloading weights. |

### 5.2 Test Cases: Transcription Segment Data Structure & Accuracy
| Test Case ID | Test Item | Validation Checks |
| :--- | :--- | :--- |
| `TC-ASR-007` | Word-Level Timings | Each word object contains `word`, `start_sec`, `end_sec`, and `probability`. `start_sec < end_sec`. Consecutive words monotonically increase. |
| `TC-ASR-008` | Segment Boundaries | No segment start time exceeds total audio duration. No negative timestamp values. |
| `TC-ASR-009` | Confidence Metrics | `avg_logprob` is negative float (typically between -0.10 and -1.50). `no_speech_prob` correctly distinguishes silence vs vocalization. |
| `TC-ASR-010` | Quantization Switching | Verify engine initializes with `compute_type="int8"` on CPU and `"float16"` on CUDA. Memory footprint drops by ~60% in INT8. |

---

## 6. Section 4: Transcript Editor & Export Validation Test Suite

### 6.1 Test Cases: Interactive Editor & Playback Scrubbing
| Test Case ID | Feature | User Action | Expected System Response |
| :--- | :--- | :--- | :--- |
| `TC-EDT-001` | Segment Click-to-Seek | Click on segment timestamp `[00:14.250]`. | Audio review scrubber jumps directly to 14.25s and starts synchronized playback. |
| `TC-EDT-002` | Inline Text Editing | Edit transcribed word "Studio" to "Studio Pro". | Text updates in editor buffer. Dirty flag sets. Re-export reflects modified text. |
| `TC-EDT-003` | Urdu RTL Bidirectional Rendering | Load Urdu transcript into GUI text editor. | Text displays Right-to-Left with appropriate Arabic/Urdu line height (>=1.8) to prevent diacritic clipping. |
| `TC-EDT-004` | Full-Text Search & Replace | Press `Ctrl+F`, enter query "voice", replace with "audio". | Matches highlighted in real-time. Replace and Replace All update segment strings and preserve timecodes. |
| `TC-EDT-005` | 1-Click Clipboard Copy | Click "Copy All" or press `Ctrl+Shift+C`. | Formatted plain text copied to system clipboard. Visual toast notification confirms copy. |

### 6.2 Test Cases: Export Syntax & Formatting Verification
| Test Case ID | Format | Standard / Spec | Syntax Verification Checks |
| :--- | :--- | :--- | :--- |
| `TC-EDT-006` | Plain Text (`.txt`) | UTF-8 Plain Text | Plain text without timecodes. Multi-line formatting preserved. Optional timestamps mode: `[HH:MM:SS] Text`. |
| `TC-EDT-007` | SubRip (`.srt`) | SubRip standard | 1. Numeric counter starts at 1.<br>2. Timecode format: `00:00:01,250 --> 00:00:04,500` (comma decimal separator).<br>3. Blank line between entries.<br>4. Verified with `subliminal` / VLC subtitle parser. |
| `TC-EDT-008` | WebVTT (`.vtt`) | W3C WebVTT standard | 1. Begins with `WEBVTT` header.<br>2. Timecode format: `00:00:01.250 --> 00:00:04.500` (period decimal separator).<br>3. Blank line between cue blocks.<br>4. Verified in Chromium `<track>` tag. |
| `TC-EDT-009` | Structured JSON (`.json`) | Schema v1.0.0 | Validated against JSON Schema: `schema_version`, `model`, `language`, `duration_seconds`, array of `segments` containing `id`, `start`, `end`, `text`, `words`. |
| `TC-EDT-010` | Non-Latin Unicode in SRT/VTT | Export Urdu text to SRT and VTT. | File saved in UTF-8 without BOM. Urdu characters render identically in subtitle players without mojibake (e.g., `Ø§Ø±Ø¯Ù`). |

---

## 7. Section 5: CLI Functional Test Suite & GUI End-to-End User Journey Tests

### 7.1 CLI Functional Test Suite
```bash
# Core CLI execution commands under automated test harness
local-voice-studio-cli record --duration 5 --output test_clip.wav
local-voice-studio-cli convert --input test_clip.wav --format mp3 --bitrate 192k
local-voice-studio-cli transcribe --audio test_clip.wav --model whisper-large-v3-turbo --language ur --format srt
local-voice-studio-cli batch --dir ./audio_samples/ --model parakeet-ctc-0.6b --out-dir ./transcripts/
local-voice-studio-cli models list
local-voice-studio-cli models download --model whisper-small
```

| Test Case ID | Command Invocation | Arguments / Flags | Expected CLI Output & Exit Code |
| :--- | :--- | :--- | :--- |
| `TC-CLI-001` | `local-voice-studio-cli --help` | None | Displays help menu, available commands, version string. Exit code 0. |
| `TC-CLI-002` | `record` command | `--duration 5 --output /tmp/rec.wav` | Captures 5s audio. Prints progress bar to stderr. Writes valid WAV file. Exit code 0. |
| `TC-CLI-003` | `convert` command | `-i in.wav -f flac -o out.flac` | Encodes FLAC. Prints input/output stats (size, compression ratio). Exit code 0. |
| `TC-CLI-004` | `transcribe` command | `-a sample.wav -m mock-engine -f json` | Emits valid JSON payload to stdout or file. Exit code 0. |
| `TC-CLI-005` | `transcribe` missing file | `-a nonexistent_audio.wav` | Prints clear error: `Error: Audio file 'nonexistent_audio.wav' not found.` Exit code 2. |
| `TC-CLI-006` | `batch` command | `--input-dir ./samples --out-dir ./out` | Sequentially processes all audio files. Generates summary report with success/fail counts. Exit code 0. |
| `TC-CLI-007` | Quiet flag `--quiet` / `-q` | `-q -a sample.wav -f txt` | Suppresses all logging/progress banners; outputs raw transcript only to stdout (pipeline friendly). |

### 7.2 GUI End-to-End User Journey Tests (Qt / PySide6)
| State / Journey | Test Case ID | User Journey Actions | Verification Points |
| :--- | :--- | :--- | :--- |
| **`IDLE_EMPTY`** | `TC-GUI-001` | Launch GUI app (`local-voice-studio-gui`). | Dropzone visible. Record button enabled. Input device dropdown populated with system microphones. Transcript viewer empty. |
| **`RECORDING_ACTIVE`**| `TC-GUI-002` | Click Record CTA or hit `Ctrl+R`. | Waveform oscilloscope activates. Dual VU meter updates at 30+ FPS. Timer increments in red pulse. Stop & Pause buttons visible. |
| **`RECORDING_ACTIVE`**| `TC-GUI-003` | Hit `Spacebar` while recording. | Pause state engaged. VU meter drops to zero. Pulse stops. Hitting `Spacebar` again resumes seamlessly. |
| **`AUDIO_REVIEW_READY`**| `TC-GUI-004` | Click Stop. | Recording halts. Audio player waveform renders. Playback scrub head moves with mouse click/drag. Audio export buttons active. |
| **`AUDIO_REVIEW_READY`**| `TC-GUI-005` | Click "Export MP3" (128 kbps). | Native file dialog opens (or direct saves if configured). MP3 file written to disk. Toast banner displayed. |
| **`TRANSCRIBING_PROCESSING`**| `TC-GUI-006` | Select "Whisper Large-v3 Turbo", Lang: "Urdu", click "Transcribe". | Processing state triggers. Spinner / progress bar shows progress %. Main UI remains responsive (non-blocking QThread). |
| **`TRANSCRIPT_VIEW_EDIT`**| `TC-GUI-007` | Transcription finishes. | Transcript editor loads segments. RTL direction automatically applied for Urdu. Search bar active. Export dock enabled. |
| **`TRANSCRIPT_VIEW_EDIT`**| `TC-GUI-008` | Click "Export SRT". | Generates `.srt` file matching SubRip standard. File readable by video players. |
| **`BATCH_QUEUE_ACTIVE`**| `TC-GUI-009` | Drag 5 audio files onto Studio dropzone. | Switches to batch view. Table displays filename, size, duration, format, status (Queued/Processing/Done). |
| **`ACCESSIBILITY`** | `TC-GUI-010` | Navigate entire UI using `Tab`, `Shift+Tab`, and Arrow keys. | 2px high-contrast blue focus ring surrounds active component. Accessible text read by screen reader. |

---

## 8. Section 6: Comprehensive Edge Case Test Matrix

| Category | Test Case ID | Edge Scenario | Injected Condition / Payload | Expected Fault Handling |
| :--- | :--- | :--- | :--- | :--- |
| **Audio Hardware** | `TC-EDG-001` | Mic Muted / Broken Hardware | Audio stream returns constant 0.0 float array. | Warning banner: *"Microphone input silent. Please verify input volume."* Recording aborts or warns user. |
| **Audio Hardware** | `TC-EDG-002` | Overdriven Input / Severe Clipping | Audio input sustained at >+6 dBFS over limit. | Red clip LED remains illuminated. Audio automatically soft-limited to prevent arithmetic overflow in converter. |
| **Audio Files** | `TC-EDG-003` | 0-Byte Audio Input | Empty file `empty.wav` supplied to transcriber. | Immediate validation error: `EmptyAudioError: File contains zero audio frames.` No crash. |
| **Audio Files** | `TC-EDG-004` | Corrupted Audio Header | Valid MP3 file with first 1024 bytes overwritten with random garbage. | Converter catches decode error; displays user-friendly message: *"Unable to decode audio format."* |
| **Audio Files** | `TC-EDG-005` | Massive Duration Stress | 3-hour continuous recording (or 2 GB uncompressed WAV). | Disk spooling active; memory does not exceed 400 MB. Audio split into manageable 30s chunks for ASR. |
| **ASR Models** | `TC-EDG-006` | Dense Background Noise | Audio with speech buried in 0 dB SNR white noise or traffic. | VAD (Voice Activity Filter) filters unvoiced frames; transcriber produces best-effort transcript without infinite hallucination loops. |
| **ASR Models** | `TC-EDG-007` | Non-Speech Audio | Audio recording containing only guitar music or dog barking. | Transcription returns empty string or low-confidence tag without crashing. |
| **ASR Models** | `TC-EDG-008` | Missing Model Weights | Model requested that is not yet downloaded locally in offline mode. | Application refuses execution; prompts user to download weights or switches to available fallback model. |
| **Filesystem / OS** | `TC-EDG-009` | Read-Only Target Directory | Export target directory permissions set to `chmod 444`. | Catches `PermissionError`. Alerts user with dialog: *"Cannot write to target directory. Please choose another location."* |
| **Filesystem / OS** | `TC-EDG-010` | Disk Full Condition | Export to partition with <1 MB remaining space. | Pre-flight disk space check alerts user before write; preserves current buffer in RAM. |
| **Security** | `TC-EDG-011` | Air-Gap Network Enforce | Execute with `unshare -n` (network namespace with loopback down). | Entire pipeline executes with 100% success. Zero DNS lookups or HTTP requests attempted. |
| **Security** | `TC-EDG-012` | Malicious Subtitle Injection | Transcribed text containing `<script>alert(1)</script>` or terminal escape sequences. | HTML characters escaped in WebVTT/JSON; terminal escapes stripped in CLI output. |

---

## 9. Section 7: QA Verification Checklist & Release Criteria

Before Local Voice Studio can be tagged for production release (`v1.0.0`), all five Quality Gates must be signed off:

```mermaid
graph LR
    Gate1[Gate 1: Functional] --> Gate2[Gate 2: Format & ASR]
    Gate2 --> Gate3[Gate 3: GUI & Accessibility]
    Gate3 --> Gate4[Gate 4: Security & Air-Gap]
    Gate4 --> Gate5[Gate 5: Performance & Memory]
```

- [ ] **Gate 1: Core Functional Integrity**
  - All automated unit tests passing (22/22 tests in `tests/`).
  - Recorder state machine verified across all valid and invalid transitions.
  - Recording duration calculation strictly excludes paused time.
- [ ] **Gate 2: Format & ASR Conformance**
  - WAV, MP3, FLAC, and OGG encoding verified via `ffprobe` and `sndfile-info`.
  - SRT subtitles strictly conform to comma timecode formatting (`00:00:00,000`).
  - WebVTT subtitles strictly conform to period timecode formatting (`00:00:00.000`).
  - JSON exports validate 100% against `schema_version 1.0.0`.
  - Urdu Perso-Arabic text rendered without glyph disintegration or character corruption.
- [ ] **Gate 3: GUI & Accessibility Standards**
  - All 6 application states (`IDLE_EMPTY` through `BATCH_QUEUE_ACTIVE`) visually verified.
  - Full keyboard accessibility navigation functional (`Space`, `Ctrl+R`, `Ctrl+S`, `Ctrl+T`, `Ctrl+F`).
  - 2px high-visibility focus indicator active.
  - WCAG 2.1 AA contrast ratio compliant on all UI text elements.
- [ ] **Gate 4: Security, Privacy & Air-Gap Compliance**
  - Zero external network requests during recording, conversion, and transcription.
  - Offline execution verified under `unshare -n` network isolation.
  - Path traversal protections verified on all export endpoints (AUD-002 resolved).
  - Temporary files created using secure `tempfile.NamedTemporaryFile` primitives.
- [ ] **Gate 5: Hardware & Performance Budgets**
  - CPU inference memory consumption stays strictly under 2.0 GB RSS for Whisper Large-v3 Turbo INT8.
  - Audio recording pipeline CPU usage < 5% during active recording.
  - Real-time VU meter runs at stable 30-60 FPS without dropping Qt frames.

---

## 10. Section 8: Defect Governance & Bug Reporting Standards

### 10.1 Defect Severity Classification Matrix
| Severity Level | Definition | Response / Triage SLA | Example Scenario |
| :--- | :--- | :--- | :--- |
| **P0 - Critical** | Application crash, permanent data loss of recorded audio, remote network leak, or total pipeline freeze. | Immediate block on release. Fix required within 4 hours. | Microphone disconnect crashes app and deletes temporary audio buffer. |
| **P1 - High** | Primary feature inoperable (e.g., MP3 conversion fails, Urdu transcription corrupts text, SRT timecodes wrong). | Must be fixed before release candidate. | SRT exporter produces period instead of comma; video players reject subtitle. |
| **P2 - Medium** | Secondary feature defect or unexpected behavior with a viable workaround. | Scheduled for current release sprint. | Level meter displays jerky motion at 10 FPS instead of 60 FPS. |
| **P3 - Low** | Cosmetic flaw, minor visual misalignment, typo in CLI help text. | Backlog / polish task. | 2px padding misalignment on export button dock in desktop dark mode. |

### 10.2 Standardized Bug Report Template
```markdown
### Bug Report: [Short Descriptive Summary]

**Defect ID**: `LVS-BUG-XXXX`
**Severity**: [P0-Critical | P1-High | P2-Medium | P3-Low]
**Component**: [AudioRecorder | AudioConverter | TranscriptExporter | ASR-Model | CLI | GUI]
**Environment**: 
- OS: Linux x86_64 (Kernel, Distro)
- Python Version: 3.x
- Hardware: CPU / GPU / RAM
- Audio Subsystem: PulseAudio / ALSA / PipeWire
- Backend Engine: Faster-Whisper / Parakeet / PortAudio

**Pre-Conditions**:
1. State of the application prior to defect reproduction.
2. Models downloaded or audio hardware connected.

**Steps to Reproduce**:
1. Launch application via command or desktop launcher.
2. Perform action X.
3. Observe behavior Y.

**Expected Behavior**:
Clear statement of what should have occurred according to the specification.

**Actual Behavior**:
Exact statement of what actually occurred (including crash traceback, error dialog, or corrupted file).

**Supporting Evidence / Artifacts**:
- Terminal log or console traceback output.
- Saved audio file or exported transcript.
- Screenshot or video capture (for GUI issues).

**Root Cause Hypothesis / Analysis**:
Technical context or code pointers (`src/local_voice_studio/...`).
```

---

## 11. Appendix: Test Automation Scripts & Run Commands

### 11.1 Automated Test Execution Command Reference
```bash
# 1. Run all unit and integration tests with coverage report
pytest --cov=local_voice_studio --cov-report=term-missing tests/

# 2. Run recording engine tests specifically
pytest -v tests/test_recorder.py

# 3. Run audio converter format verification tests
pytest -v tests/test_converter.py

# 4. Run transcript exporter verification tests
pytest -v tests/test_exporter.py

# 5. Run model adapter and registry tests
pytest -v tests/test_models.py

# 6. Run linter and static type validation
ruff check .
```
