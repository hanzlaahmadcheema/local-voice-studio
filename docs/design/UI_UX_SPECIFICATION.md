# Local Voice Studio — UI/UX Design Specification

**Document Version:** 1.0.0  
**Status:** Approved for Implementation  
**Target Platform:** Desktop GUI (PyQt6 / PySide6 on Linux x86_64, Windows, macOS)  
**Author:** UI/UX Design Specialist  
**Deliverable Path:** `docs/design/UI_UX_SPECIFICATION.md`

---

## 1. Executive Summary & Design Philosophy

### 1.1 Product Objective
**Local Voice Studio** is an open-source, local-first voice recording workstation and speech-to-text pipeline. It operates with 100% on-device execution, ensuring zero telemetry, no third-party API dependencies, and complete data privacy.

### 1.2 Target Personas
1. **Journalists & Field Interviewers:** Need rapid microphone capture, resilient audio backup, instant playback, and immediate multi-format export (WAV/MP3) without cloud lag.
2. **Multilingual Researchers & Transcribers (English & Urdu):** Require high-accuracy transcription for mixed languages, side-by-side timecoded inspection, bidirectional (LTR/RTL) text editing, and subtitle export (`.srt`, `.vtt`).
3. **Privacy-Conscious Developers & Professionals:** Demand explicit local verification (air-gap badge), lightweight resource footprint, flexible hardware acceleration controls (CUDA/CPU), and batch audio transcription.
4. **Content Creators & Podcasters:** Rely on clean visual feedback (RMS meter, waveform scrubber), quick-trim capabilities, and fast direct downloads.

### 1.3 Core Design Tenets
- **100% Local Transparency:** Prominently display local execution status. The UI must reassure users that audio never leaves their hardware.
- **Zero-Friction Audio Ergonomics:** Every critical flow (Record, Stop, Export Audio, Transcribe, Copy Transcript) must be achievable in 1 to 2 clicks or via standard keyboard shortcuts.
- **Resilient & Non-Blocking:** Long transcription tasks must never freeze the interface. Background worker threads stream real-time progress, time elapsed, and hardware telemetry.
- **Accessible & Utilitarian Aesthetics:** A refined, distraction-free dark studio aesthetic featuring high-contrast typography, precise audio metering, and full keyboard navigation meeting WCAG 2.1 AA standards.

---

## 2. Information Architecture & Navigation

### 2.1 Workspace Layout Anatomy
The application features a responsive three-pane modular layout with collapsible sidebars:

```
+---------------------------------------------------------------------------------------------------------+
| [O] Local Voice Studio   | Model: Whisper Large-v3 Turbo (CUDA) [v] | Status: Air-Gapped (Local) [⚙ Settings] |
+------------------------------------+---------------------------------------------------+----------------+
| LEFT PANEL (260px)                 | CENTRAL WORKSPACE (Fluid Flex)                    | RIGHT PANEL    |
| [ Collapsible ]                    |                                                   | (340px)        |
|                                    | 1. Mode Selector Tabs:                            | [Collapsible]  |
| * Studio Sessions                  |    [ 🎙 Live Studio ]  [ 📁 Batch Queue (3) ]     |                |
|   - rec_20261106_1430.wav          |                                                   | * Audio Info & |
|   - interview_urdu_01.mp3          | 2. Active Canvas / State View:                    |   Quick Export |
|   - notes_draft.flac               |    (Idle / Recording / Review / Progress)         |   Format: WAV  |
|                                    |                                                   |   Bitrate: 16b |
| * Batch Queue                      | 3. Transport Dock & Metering:                     |   Sample: 48k  |
|   - 2 Pending                      |    [ VU Meter: -18 dBFS ████████░░░░ ]            |                |
|   - 1 Completed                    |    [ Record ] [ Pause ] [ Stop ] [ Transcribe ]   | * Transcript   |
|                                    |                                                   |   Quick Actions|
| * Hardware Telemetry               | 4. Integrated Waveform / Scrubber                 |   [Copy All]   |
|   CPU: 14% | VRAM: 3.2/8.0 GB      |                                                   |   [Export SRT] |
+------------------------------------+---------------------------------------------------+----------------+
| FOOTER: Ready | 48kHz Stereo | sounddevice: default_mic | Output: ~/OpenBot/Projects/local-voice-studio/exports |
+---------------------------------------------------------------------------------------------------------+
```

### 2.2 Global State Machine & Transitions

```mermaid
stateDiagram-v2
    [*] --> IDLE_EMPTY: Application Launch
    
    IDLE_EMPTY --> RECORDING_ACTIVE: Click "Start Recording" / Hotkey (Ctrl+R)
    IDLE_EMPTY --> AUDIO_REVIEW_READY: Drag & Drop File / Open File Picker
    IDLE_EMPTY --> BATCH_QUEUE_ACTIVE: Switch Tab "Batch Queue"
    
    RECORDING_ACTIVE --> RECORDING_PAUSED: Click "Pause" / Spacebar
    RECORDING_PAUSED --> RECORDING_ACTIVE: Click "Resume" / Spacebar
    RECORDING_ACTIVE --> AUDIO_REVIEW_READY: Click "Stop Recording" (Saves temp buffer)
    RECORDING_PAUSED --> AUDIO_REVIEW_READY: Click "Stop Recording"
    RECORDING_ACTIVE --> IDLE_EMPTY: Click "Discard" (Confirm prompt)
    
    AUDIO_REVIEW_READY --> TRANSCRIBING_PROCESSING: Click "Transcribe" (Active Model)
    AUDIO_REVIEW_READY --> RECORDING_ACTIVE: Click "Re-record" (Confirm overwrite/save)
    AUDIO_REVIEW_READY --> IDLE_EMPTY: Click "New Session"
    
    TRANSCRIBING_PROCESSING --> TRANSCRIPT_VIEW_EDIT: Worker Emits Success
    TRANSCRIBING_PROCESSING --> ERROR_STATE: Worker Emits Failure (OOM / Missing Weights)
    
    TRANSCRIPT_VIEW_EDIT --> AUDIO_REVIEW_READY: Toggle Audio Scrubbing / Replay
    TRANSCRIPT_VIEW_EDIT --> TRANSCRIBING_PROCESSING: Re-transcribe with different model
    
    ERROR_STATE --> IDLE_EMPTY: Dismiss Error / Fallback to CPU
    ERROR_STATE --> SETTINGS_MODAL: Download Weights / Configure Engine
```

---

## 3. End-to-End User Journeys

### Journey 1: Quick Microphone Capture & Direct Audio Export
**User Goal:** Record a voice memo or interview segment and immediately save it in high-fidelity MP3/WAV format.
1. **Entry:** User opens Local Voice Studio. The system detects the default microphone (`PulseAudio / ALSA / CoreAudio`). The live input monitor shows faint ambient signal.
2. **Input Check:** User speaks into the microphone; the horizontal RMS bar jumps reactively between `-42 dBFS` and `-18 dBFS`.
3. **Capture:** User hits `Ctrl+R` or clicks the large circular **"Record"** button.
   - Status changes to `RECORDING_ACTIVE`. A prominent red recording pill pulses gently.
   - Elapsed time counter starts ticking (`00:00:01`).
   - Waveform scrolls live across the central monitor canvas.
4. **Pause/Resume (Optional):** User pauses recording during an interruption (`Spacebar`); timer halts, VU-meter greys out. User resumes (`Spacebar`).
5. **Stop:** User clicks **"Stop"** (`Ctrl+S` or click button).
   - Audio buffer instantly renders to a waveform display.
   - Default auto-generated title is assigned: `recording_20261106_150822`.
6. **Direct Export:** User clicks the **"Export Audio"** button:
   - One-click quick action: clicking the icon immediately saves as `WAV` to the project export folder and shows a non-intrusive toast notification: *"Saved to exports/recording_20261106_150822.wav" [Open Folder]*.
   - Dropdown menu allows selecting: `MP3 (320 kbps)`, `FLAC (Lossless)`, `OGG (Opus 128 kbps)`.

---

### Journey 2: Record-to-Transcript Pipeline (English & Urdu)
**User Goal:** Record speech in English or Urdu and obtain an accurate, timecoded transcript ready for publication.
1. **Model Selection:** In the top header bar, user confirms model:
   - For English speech: Selects `Parakeet Unified EN 0.6B` (Ultra-fast CTC/RNNT) or `Whisper Turbo`.
   - For Urdu speech: Selects `Whisper large-v3 turbo` and sets language to `Urdu (ur)` or `Auto-detect`.
2. **Audio Capture:** User records or imports audio file (`interview_urdu.wav`).
3. **Trigger Transcription:** User clicks **"Transcribe"**.
   - UI shifts smoothly into `TRANSCRIBING_PROCESSING`.
   - Real-time progress bar shows phase: *Loading weights (0.4s) -> Generating features -> Decoding audio*.
   - Streaming token preview displays words as decoded.
4. **Interactive Review:**
   - Completed transcript opens in the **Transcript Editor**.
   - If Urdu is detected, the editor activates RTL (Right-to-Left) rendering with typography optimized for Urdu script (`Noto Sans Arabic` / `Jameel Noori Nastaleeq` fallback) at 1.8 line height.
5. **Playback Synchronization:** Clicking any timestamp (e.g. `[00:01:24.500]`) jumps the audio playhead directly to that millisecond and plays back that segment.
6. **Export:** User clicks **"Download SRT"** or **"Copy Text"** for immediate clipboard usage.

---

### Journey 3: Batch Audio Import & Queue Processing
**User Goal:** Transcribe 15 recorded audio files from an external recorder.
1. **Batch Tab Navigation:** User switches to the **"Batch Queue"** tab.
2. **Multi-File Ingestion:**
   - User drags and drops 15 files (`.mp3`, `.wav`, `.m4a`) into the dropzone, or uses native OS multi-select file dialog.
   - Files populate a clean tabular queue displaying: File Name, Size, Audio Duration, Format, Target Model, Target Language, Status (`Pending`).
3. **Batch Configuration:**
   - User sets global settings: Model = `Whisper large-v3 turbo`, Device = `Auto (CUDA if available)`, Default Output = `.srt + .json`.
4. **Queue Execution:** User clicks **"Start Batch Processing"**.
   - Engine processes files sequentially or with 2 concurrent worker threads.
   - Individual progress rings show real-time percentage; overall batch progress bar at the top updates (`5 of 15 completed - ETA: 02m 45s`).
5. **Bulk Download / Single Inspection:**
   - Completed rows show a green checkmark `✓` with direct download icons: `[TXT] [SRT] [JSON]`.
   - A global **"Export All Transcripts (.ZIP / Folder)"** button exports all outputs cleanly formatted.

---

## 4. Complete Wireframe & Layout Specifications

### 4.1 Master Window Frame
```
+---------------------------------------------------------------------------------------------------------+
| [●][▲][■] Local Voice Studio v1.0.0                      [Device: NVIDIA RTX 4090 - CUDA | Temp: 42°C]  |
+---------------------------------------------------------------------------------------------------------+
| [=] Sidebar  | Model: [ Whisper large-v3 turbo        v ] | Lang: [ Auto-Detect (Urdu/EN) v ] | [⚙ Prefs] |
+---------------------------------------------------------------------------------------------------------+
```

---

### 4.2 State 1: Idle Workspace (`IDLE_EMPTY`)
```
+---------------------------------------------------------------------------------------------------------+
|                                                                                                         |
|                                       [ 🎙 LOCAL VOICE STUDIO ]                                          |
|                               High-Fidelity Audio Capture & Local STT                                   |
|                                                                                                         |
|                           +-----------------------------------------------+                             |
|                           |                                               |                             |
|                           |          +-------------------------+          |                             |
|                           |          |       ( ● RECORD )      |          |                             |
|                           |          +-------------------------+          |                             |
|                           |              Click or Press Space             |                             |
|                           |                                               |                             |
|                           |   - - - - - - - - OR - - - - - - - - - - -    |                             |
|                           |                                               |                             |
|                           |        Drag & Drop Audio Files Here           |                             |
|                           |        Supports WAV, MP3, FLAC, OGG, M4A      |                             |
|                           |                                               |                             |
|                           |             [ Browse Files... ]               |                             |
|                           |                                               |                             |
|                           +-----------------------------------------------+                             |
|                                                                                                         |
|   Active Input Device: [ Default System Microphone (Realtek ALC1220)              v ]                   |
|   Monitor Level: [ -60dB ░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░ 0dB ]                   |
|                                                                                                         |
+---------------------------------------------------------------------------------------------------------+
```

---

### 4.3 State 2: Active Recording (`RECORDING_ACTIVE`)
```
+---------------------------------------------------------------------------------------------------------+
| [● REC] RECORDING IN PROGRESS                                        Format: WAV PCM 48kHz 24-bit       |
+---------------------------------------------------------------------------------------------------------+
|                                                                                                         |
|                                            00 : 04 : 32 . 8                                             |
|                                            Elapsed Duration                                             |
|                                                                                                         |
|   LIVE WAVEFORM OSCILLOSCOPE:                                                                           |
|   +-------------------------------------------------------------------------------------------------+   |
|   |   |     | |   ||| |   |  || | |||| |   || | | |||   |||| | |  |||   | | |||  || | | |||  | |        |   |
|   |---|-----|-|-|-|||-|-|-|--||-|-||||-|---||-|-|-|||---||||-|-|--|||---|-|-|||--||-|-|-|||--|-|- - - - |
|   |   |     | |   ||| |   |  || | |||| |   || | | |||   |||| | |  |||   | | |||  || | | |||  | |        |   |
|   +-------------------------------------------------------------------------------------------------+   |
|                                                                                                         |
|   VU METER (RMS & Peak Hold):                                                                           |
|   L: [-60dB ████████████████████████████████████░░░░░░░░░ -6dB | Peak: -2.1 dB ]                        |
|   R: [-60dB ████████████████████████████████████░░░░░░░░░ -6dB | Peak: -2.1 dB ]                        |
|                                                                                                         |
|                 +------------------+   +------------------+   +------------------+                      |
|                 |    [⏸] PAUSE    |   |    [■] STOP      |   |   [✖] DISCARD    |                      |
|                 |    (Spacebar)    |   |     (Enter)      |   |     (Escape)     |                      |
|                 +------------------+   +------------------+   +------------------+                      |
|                                                                                                         |
+---------------------------------------------------------------------------------------------------------+
```

---

### 4.4 State 3: Audio Review & Playback (`AUDIO_REVIEW_READY`)
```
+---------------------------------------------------------------------------------------------------------+
| Track: recording_20261106_150822.wav | Duration: 04:32.800 | Peak: -1.4 dBFS | Status: Unsaved Temp     |
+---------------------------------------------------------------------------------------------------------+
|                                                                                                         |
|   INTERACTIVE SCRUBBER WAVEFORM:                                                                        |
|   +-------------------------------------------------------------------------------------------------+   |
|   |█████████████████████████|░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░|   |
|   |█████████████████████████|░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░|   |
|   +-------------------------▲-----------------------------------------------------------------------+   |
|                           01:45.200 / 04:32.800                                                         |
|                                                                                                         |
|   TRANSPORT CONTROLS:                                                                                   |
|   [ |<< -5s ]  [ ▶ Play (Space) ]  [ >>| +5s ]    Speed: [ 1.0x v ]   Vol: [ 85% ████████░░ ]           |
|                                                                                                         |
|   ACTION DOCK:                                                                                          |
|   +-------------------------------+   +-------------------------------------------------------------+   |
|   | 💾 EXPORT AUDIO FILE          |   | ⚡ TRANSCRIBE WITH LOCAL AI                                  |   |
|   | [ Quick Save WAV ] [ v Other] |   | Model: Whisper Large-v3 Turbo (CUDA)                        |   |
|   | * MP3 (320k)                  |   | Language: [ Auto-Detect (Urdu/English) v ]                  |   |
|   | * FLAC (Lossless)             |   |                                                             |   |
|   | * OGG (Opus 128k)             |   | [ > START TRANSCRIPTION (Ctrl+T) ]                          |   |
|   +-------------------------------+   +-------------------------------------------------------------+   |
|                                                                                                         |
+---------------------------------------------------------------------------------------------------------+
```

---

### 4.5 State 4: Transcription Processing (`TRANSCRIBING_PROCESSING`)
```
+---------------------------------------------------------------------------------------------------------+
| Transcribing: recording_20261106_150822.wav  | Engine: Whisper Large-v3 Turbo | Device: CUDA (FP16)     |
+---------------------------------------------------------------------------------------------------------+
|                                                                                                         |
|                                              68 % COMPLETE                                              |
|                           [=====================================>░░░░░░░░░░░░░░]                        |
|                                 Processed: 03:05 / 04:32 | Speed: 14.2x realtime                        |
|                                   Elapsed: 00:13s        | Remaining: ~00:06s                           |
|                                                                                                         |
|   REAL-TIME STREAMING DECODE PREVIEW:                                                                   |
|   +-------------------------------------------------------------------------------------------------+   |
|   | [00:02:45] ...hamari recording mukammal ho chuki hai aur ab hum iska tajziya kar rahe hain...   |   |
|   | [00:02:58] The local model executes with zero cloud dependencies and high accuracy.             |   |
|   | [00:03:02] Next we will verify timestamp alignment and export the SubRip subtitles...          |   |
|   +-------------------------------------------------------------------------------------------------+   |
|                                                                                                         |
|                                       [ ✖ CANCEL TRANSCRIPTION ]                                        |
|                                                                                                         |
+---------------------------------------------------------------------------------------------------------+
```

---

### 4.6 State 5: Interactive Transcript Editor (`TRANSCRIPT_VIEW_EDIT`)
```
+---------------------------------------------------------------------------------------------------------+
| Transcript: recording_20261106_150822 | Words: 642 | Lang: Mixed (Urdu / EN) | Accuracy: 98.4%           |
+---------------------------------------------------------------------------------------------------------+
| View Mode: [ (•) Timecoded Segments ]  [ ( ) Clean Prose ]   | Search: [ Find text...   ] [Prev] [Next] |
+---------------------------------------------------------------------------------------------------------+
| [▶] 00:00:00.000 -> 00:00:04.120                                                       [Urdu] [Edit]    |
|     خوش آمدید، یہ لوکل وائس اسٹوڈیو کا ٹیسٹ آڈیو ریکارڈنگ سیشن ہے۔                                      |
|                                                                                                         |
| [▶] 00:00:04.500 -> 00:00:09.840                                                    [English] [Edit]    |
|     Welcome to Local Voice Studio, a fully private, offline voice recording and transcription tool.     |
|                                                                                                         |
| [▶] 00:00:10.200 -> 00:00:15.300                                                       [Urdu] [Edit]    |
|     اس سسٹم کے اندر وسپر لارج تھری ٹربو اور پیراکیٹ ماڈلز مقامی طور پر کام کرتے ہیں۔                     |
|                                                                                                         |
| [▶] 00:00:15.800 -> 00:00:21.050                                                    [English] [Edit]    |
|     You can click on any timestamp to trigger synchronous playback from that exact time.                |
+---------------------------------------------------------------------------------------------------------+
| DIRECT EXPORT & DOWNLOAD BAR:                                                                           |
| [ 📋 Copy Raw Text ]   [ 💾 Download .TXT ]   [ 💾 Download .SRT ]   [ 💾 Download .VTT ]   [ 💾 JSON ] |
|                                                                                                         |
| Options: [X] Include Timestamps   [ ] Include Speaker Tags   [X] RTL Autodetection                      |
+---------------------------------------------------------------------------------------------------------+
```

---

### 4.7 State 6: Batch Queue Manager (`BATCH_QUEUE_ACTIVE`)
```
+---------------------------------------------------------------------------------------------------------+
| BATCH TRANSCRIPTION QUEUE (4 Files)                                       [ + Add Audio Files... ]      |
+---------------------------------------------------------------------------------------------------------+
| [X] | File Name              | Duration | Size    | Model            | Status       | Actions           |
|-----+------------------------+----------+---------+------------------+--------------+-------------------|
| [X] | 01_interview_urdu.wav  | 14:22    | 142 MB  | Whisper-Turbo    | ✓ Done (48s) | [SRT] [TXT] [JSON]|
| [X] | 02_lecture_en.mp3      | 45:10    | 41 MB   | Parakeet-0.6B    | ▶ 42% (02m)  | [ Cancel ]        |
| [X] | 03_meeting_audio.m4a   | 08:15    | 9 MB    | Whisper-Turbo    | ⏳ Queued    | [ Remove ]        |
| [X] | 04_voicenote_raw.ogg   | 02:40    | 2.1 MB  | Whisper-Turbo    | ⏳ Queued    | [ Remove ]        |
+---------------------------------------------------------------------------------------------------------+
| Global Actions: [ ▶ Start Processing Queue ]   [ ⏸ Pause ]   [ 💾 Export All Completed (.zip) ]          |
+---------------------------------------------------------------------------------------------------------+
```

---

## 5. Visual System Specification

### 5.1 Palette & Contrast Ratios (WCAG 2.1 AA Compliant)

| Token Name | Hex Code | Purpose / Application | Contrast vs `#0F1115` |
|---|---|---|---|
| `bg-app` | `#0F1115` | Main window background | Baseline |
| `bg-surface` | `#181B20` | Cards, panels, toolbars | 1.2 : 1 |
| `bg-elevated`| `#22262E` | Modals, active inputs, dropdowns | 1.6 : 1 |
| `border-subtle`| `#2D333F` | Component borders & dividers | 2.1 : 1 |
| `text-primary` | `#F3F4F6` | Headers, primary titles, body | **14.8 : 1** (Passes AAA) |
| `text-secondary`| `#9CA3AF` | Subtitles, labels, inactive hints | **6.5 : 1** (Passes AA) |
| `text-muted` | `#6B7280` | Placeholder text, hotkey tags | **4.6 : 1** (Passes AA) |
| `accent-primary` | `#3B82F6` | Primary action buttons, sliders | **4.9 : 1** (Passes AA) |
| `accent-hover` | `#60A5FA` | Hover state for interactive primary | **7.4 : 1** (Passes AA) |
| `rec-red` | `#EF4444` | Recording pulse, stop button | **4.8 : 1** (Passes AA) |
| `rec-glow` | `rgba(239,68,68,0.25)` | Recording ambient radial aura | Functional glow |
| `status-success`| `#10B981` | Completed checkmark, normal VU level | **6.8 : 1** (Passes AA) |
| `status-warning`| `#F59E0B` | Audio peak warnings, model download | **8.2 : 1** (Passes AA) |
| `status-error` | `#F43F5E` | OOM alert, clipping indicator | **5.2 : 1** (Passes AA) |

---

### 5.2 Typography Scale

```css
/* Typography Scale Hierarchy */
--font-sans: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
--font-mono: 'JetBrains Mono', 'Fira Code', 'Cascadia Code', monospace;
--font-urdu: 'Noto Sans Arabic', 'Jameel Noori Nastaleeq', 'Segoe UI Historic', serif;

/* Scale Definitions */
--text-display:    32px / 1.20 ; font-weight: 700; /* Main Timer Displays */
--text-h1:         24px / 1.25 ; font-weight: 600; /* Section Headings */
--text-h2:         18px / 1.30 ; font-weight: 600; /* Modal & Card Titles */
--text-body:       14px / 1.50 ; font-weight: 400; /* Standard Content */
--text-body-urdu:  16px / 1.85 ; font-weight: 400; /* Urdu Script (Extra leading prevents diacritic clip) */
--text-caption:    12px / 1.40 ; font-weight: 500; /* Metadata, status labels */
--text-mono-sm:    12px / 1.40 ; font-family: var(--font-mono); /* Timestamps & Timecodes */
```

---

### 5.3 Audio Level Visualizer Specification (VU Meter)
The live level meter provides real-time peak and RMS audio feedback to prevent clipping during recording.
- **Physical Dimensions:** Height 16px (compact) to 28px (expanded studio mode), segmented or gradient bar.
- **Dynamic Range:** `-60 dBFS` to `0 dBFS` (Full Scale).
- **Update Frequency:** 60 FPS (approx. 16.6ms frame tick) synchronized via Qt timer or GUI event loop.
- **Ballistics:**
  - **Attack Time:** 0ms (instant peak tracking).
  - **Release / Decay Time:** Logarithmic release, 300ms for RMS bar.
  - **Peak Hold Indicator:** Thin vertical line holding highest value for 1500ms before decaying at 20 dB/s.
- **Color Threshold Segments:**
  - `-60 dBFS` to `-12 dBFS`: **Safe Zone** (Green `#10B981`)
  - `-12 dBFS` to `-3 dBFS`: **Optimal Dynamic Speech Zone** (Amber `#F59E0B`)
  - `-3 dBFS` to `0 dBFS`: **Critical Headroom / Clipping Hazard** (Red `#EF4444`)
  - Over `0 dBFS`: Persistent sticky clip warning pill turns bright neon crimson (`#FF0033`).

---

## 6. Direct Download & Export Ergonomics

### 6.1 Audio Export Ergonomics
The application avoids multi-step modal labyrinths. Saving audio is a first-class citizen:
- **Instant Default Quick-Save:** Clicking the primary audio export button immediately writes the audio file using the auto-naming scheme:
  ```
  exports/audio/recording_YYYYMMDD_HHMMSS.{ext}
  ```
- **Supported Audio Formats & Presets:**
  1. **WAV (PCM 16-bit / 24-bit, Uncompressed):** Native studio archive standard.
  2. **MP3 (MPEG Audio Layer III):** Presets for `128 kbps` (Voice / Compact), `192 kbps` (Standard), and `320 kbps` (High Quality CBR).
  3. **FLAC (Free Lossless Audio Codec):** Compression Level 5; 50% smaller than WAV with bit-for-bit lossless fidelity.
  4. **OGG / Opus:** Modern ultra-low bitrate speech codec (`64 kbps`, `96 kbps`, `128 kbps`).
- **Post-Export UX Feedback:**
  - Desktop system toast notification with actionable triggers: `[Open File]` and `[Show in Folder]`.
  - In-app status bar confirmation with copyable absolute path.

---

### 6.2 Transcript Export Ergonomics
Transcripts can be downloaded directly in four standardized formats:
1. **Plain Text (`.txt`):** Clean, unencumbered prose or paragraph-separated timecodes.
2. **SubRip Subtitles (`.srt`):**
   ```srt
   1
   00:00:00,000 --> 00:00:04,120
   خوش آمدید، یہ لوکل وائس اسٹوڈیو کا ٹیسٹ آڈیو سیشن ہے۔

   2
   00:00:04,500 --> 00:00:09,840
   Welcome to Local Voice Studio, a fully private speech workstation.
   ```
3. **WebVTT Subtitles (`.vtt`):** Standard web video caption format with Millisecond period formatting.
4. **Structured JSON (`.json`):**
   ```json
   {
     "metadata": {
       "filename": "recording_20261106_150822.wav",
       "duration_seconds": 272.8,
       "model": "whisper-large-v3-turbo",
       "language": "ur",
       "device": "cuda:0"
     },
     "segments": [
       {
         "id": 1,
         "start": 0.0,
         "end": 4.12,
         "text": "خوش آمدید، یہ لوکل وائس اسٹوڈیو کا ٹیسٹ آڈیو سیشن ہے۔",
         "avg_logprob": -0.18,
         "no_speech_prob": 0.002
       }
     ]
   }
   ```
- **1-Click Clipboard Copy:** Dedicated `[Copy Text]` button with an animated 2-second checkmark icon feedback (`Copied!`).

---

## 7. Accessibility, Contrast & Keyboard Navigation

### 7.1 Keyboard Shortcuts Matrix

| Action | Primary Shortcut (Linux / Win) | Mac Equivalent | Focus Requirement |
|---|---|---|---|
| **Toggle Record / Stop** | `Ctrl + R` | `Cmd + R` | Global (when not editing text) |
| **Play / Pause Audio** | `Space` | `Space` | Global (outside text area) |
| **Seek Backward 5s** | `Left Arrow` / `J` | `Left Arrow` / `J` | Global |
| **Seek Forward 5s** | `Right Arrow` / `L` | `Right Arrow` / `L` | Global |
| **Start Transcription** | `Ctrl + Enter` / `Ctrl + T`| `Cmd + Enter` / `Cmd + T` | Studio Screen |
| **Quick Save Audio (WAV)**| `Ctrl + S` | `Cmd + S` | Audio Review Screen |
| **Copy Full Transcript**| `Ctrl + Shift + C` | `Cmd + Shift + C` | Transcript View |
| **Find in Transcript** | `Ctrl + F` | `Cmd + F` | Transcript View |
| **Open Settings** | `Ctrl + ,` | `Cmd + ,` | Global |

### 7.2 Focus States & Screen Reader ARIA Semantics
- **Focus Rings:** Visible `2px solid #3B82F6` focus outline with a `2px` offset on all keyboard-navigable components (`QPushButton`, `QLineEdit`, `QSlider`, `QTableWidget`).
- **Tab Order:** Strict, intuitive logical tab order: Transport Controls -> Waveform -> Model Selector -> Action Buttons -> Transcript Editor.
- **Assistive Technology:** Every icon button has an explicit tooltip and Qt `accessibleName` / `accessibleDescription` (e.g. `btn_record.setAccessibleName("Start Microphone Recording")`).

### 7.3 Multilingual & RTL (Urdu) Typography Ergonomics
- **Directional Switching:** Dynamic automatic switching of text direction: `dir="rtl"` and `text-align: right` when Arabic/Urdu unicode blocks (`U+0600` to `U+06FF`) are detected.
- **Line Spacing:** Urdu Nastaliq glyphs feature tall vertical ascenders and descenders. The editor enforces `line-height: 1.85` to avoid clipping nuqtas (dots) and erabs (vowel marks).

---

## 8. Error Handling & Edge Case UX

### 8.1 Disconnected or Missing Microphone
- **Detection:** Audio engine queries hardware via `sounddevice.query_devices()`.
- **UX Treatment:** Non-blocking warning banner: *"No microphone detected. Connect an audio input device to record, or import an existing file."*
- **Action Button:** `[Refresh Audio Devices]`.

### 8.2 In-Flight Hardware Disconnection
- **Scenario:** USB microphone unplugged mid-recording.
- **UX Safeguard:** Audio engine immediately flushes all memory frames up to the disconnection moment into a salvage file: `exports/salvaged_recording_YYYYMMDD_HHMMSS.wav`.
- **Modal Dialog:** Friendly alert informing user that recording was interrupted and preserved safely without data loss.

### 8.3 Out of Memory (VRAM / RAM) Warning
- **Scenario:** User selects `Whisper large-v3 turbo` on a system with only 4GB VRAM.
- **Pre-flight Check:** Model Manager inspects available VRAM/RAM before loading.
- **UX Recommendation:** Banner: *"Whisper large-v3 turbo requires ~6 GB VRAM. Your system has 4 GB. Recommended: Run in CPU INT8 mode or use Whisper Base / Small."*
- **One-Click Fix:** Button: `[Switch to Optimized CPU (INT8)]`.

### 8.4 Network Air-Gap & Missing Local Weights
- **Scenario:** Model weights are not downloaded yet and the system is offline.
- **UX Guidance:** Clear indicator detailing exact model size (e.g. `1.6 GB for Turbo`), terminal command to download or direct download link, and path where weights must reside (`~/.cache/local-voice-studio/models/`). Zero silent hangs.

---

## 9. Design Sign-Off & Implementation Hand-off Checklist
- [x] All 6 GUI states fully specified with ASCII wireframes.
- [x] Complete end-to-end user journeys mapped for both single and batch workflows.
- [x] Full visual palette and typography scale verified for WCAG 2.1 AA compliance.
- [x] Ergonomic direct downloads defined for 4 audio formats and 4 transcript formats.
- [x] Urdu / Multilingual RTL typography and font fallbacks fully detailed.
- [x] Non-blocking worker states, hardware telemetry, and edge-case handling documented.
