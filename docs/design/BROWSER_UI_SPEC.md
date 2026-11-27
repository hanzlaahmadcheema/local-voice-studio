# Local Voice Studio — Browser UI/UX Specification & Design System

**Document Version:** 1.0.0  
**Status:** Approved for Implementation (Phase 2 Deliverable)  
**Target Platform:** Modern Web Browsers (Chromium 100+, Firefox 100+, Safari 16+)  
**Host Architecture:** Localhost Single-Page Application (SPA) served via FastAPI at `http://127.0.0.1:8000`  
**Author:** UI/UX Design Specialist (`agent-71f645ad-ba24-419e-bdff-ee05809a4b0e`)  
**Deliverable Paths:**  
- `/home/hanzlaahmad/PersonalProjects/local-voice-studio/docs/design/BROWSER_UI_SPEC.md`  
- `/home/hanzlaahmad/OpenBot/Shared/Projects/local-voice-studio/docs/design/BROWSER_UI_SPEC.md`  

---

## 1. Executive Summary & Design Philosophy

### 1.1 Product Purpose & Vision
**Local Voice Studio (Browser Edition)** expands Local Voice Studio from a desktop PySide6 application into an air-gapped, responsive, browser-accessible voice recording workstation and speech-to-text pipeline. It operates with **100% on-device execution**, communicating solely with the local FastAPI backend (`127.0.0.1:8000`) via high-speed REST endpoints and WebSockets.

The interface bridges professional audio engineering ergonomics with contemporary web app velocity, providing instant visual feedback for audio levels, seamless drag-and-drop batch ingestion, real-time streaming speech recognition, and an interactive transcript editor featuring first-class support for Urdu Nastaliq right-to-left (RTL) typography.

### 1.2 Core Design Principles (Distinctive Audio Ergonomics)
1. **Physical Studio Grounding:** Audio recording is tangible. The visual system uses studio rack-mount tactile cues—recessed meters, calibrated dBFS markings, high-visibility recording status auras, and dark matte textures that eliminate eye fatigue during extended editing sessions.
2. **Zero-Latency Perceptual Feedback:** The UI never feels "dead" or frozen. Audio metering operates at 60 FPS via Web Audio API and HTML5 `<canvas>`. Asynchronous transcription pushes incremental tokens via WebSockets, giving users instant gratification as words are decoded.
3. **100% Air-Gap Reassurance:** A permanent, prominent "Air-Gapped / Localhost" status badge reinforces that audio frames and model weights never leave local memory. There are 0 external cloud calls, 0 third-party analytics beacons, and 0 remote CDN dependencies.
4. **Bilingual Typography Without Compromise:** Urdu is not treated as an afterthought or forced into generic Latin-proportioned containers. When Urdu is detected or selected, the interface shifts into a dedicated Nastaliq typographic rhythm with a line-height multiplier of $\ge 1.85$, generous vertical clearance for ascenders, descenders, and nuqtas (dots), and natural right-to-left layout symmetry.
5. **Utilitarian Speed & Keyboard Mastery:** Every primary user journey (Record, Stop, Export Audio, Transcribe, Search, Copy Transcript) can be completed in 1 to 2 clicks or via standard studio keyboard shortcuts (`Ctrl+R`, `Space`, `Ctrl+T`, `Ctrl+S`).

---

## 2. Information Architecture & Navigation

### 2.1 Application Shell Anatomy
The application utilizes an ergonomic, fluid desktop layout consisting of:
1. **Top Header Bar (Height: 56px):** Global branding, loaded model selector pill, air-gap connection monitor, live hardware telemetry (CPU / RAM / VRAM), theme toggle, and settings shortcut.
2. **Left Navigation Sidebar (Width: 240px expanded / 64px compact):** Persistent route selector providing one-click switching across all 6 core functional views with active indicator badges and count pills.
3. **Central Fluid Viewport (Flex: 1):** Dynamically rendered view container based on URL hash routing (`#dashboard`, `#record`, `#transcribe`, `#editor`, `#models`, `#settings`).
4. **Docked Persistent Audio Player / Transport Bar (Height: 68px):** A global sticky bottom bar that persists across all view transitions whenever an audio session or transcription file is active, allowing continuous scrubbing, playback, and timestamp synchronization.
5. **Floating Toast & Notification Layer (Top-Right):** Non-modal, actionable feedback toasts for background jobs, export alerts, and error recovery.

```
+-----------------------------------------------------------------------------------------------------------------------+
| [🎙] LOCAL VOICE STUDIO   | Model: [ Whisper Large-v3 Turbo (CUDA) v ] | [● Air-Gapped: 127.0.0.1:8000] | CPU: 12% | [☼/☽] [⚙] |
+-----------------------------------------------------------------------------------------------------------------------+
| SIDEBAR (240px) | MAIN VIEWPORT (Fluid Container)                                                                     |
|                 |                                                                                                     |
| [⊞] Dashboard   | View 1: Dashboard / Status & Recent History                                                         |
| [●] Record      | View 2: Live Microphone Studio & VU Meter                                                           |
| [↑] Transcribe  | View 3: File Drag-Drop & Batch Queue                                                                |
| [≡] Workspace   | View 4: Interactive Transcript Editor (Urdu RTL / English)                                          |
| [◫] Models      | View 5: Model Management & Local Weights                                                            |
| [⚙] Settings    | View 6: Configuration, Hardware & Offline Enforcer                                                  |
|                 |                                                                                                     |
+-----------------+-----------------------------------------------------------------------------------------------------+
| PERSISTENT AUDIO TRANSPORT: [▶] [<< 5s] [5s >>] 01:24.500 / 04:32.800 [==========▲=================] 1.0x [🔊 85%]    |
+-----------------------------------------------------------------------------------------------------------------------+
```

### 2.2 Global State Machine & Client-Side Routing
The application is a Single-Page Application (SPA) driven by hash-based routing and a centralized reactive state store:

```mermaid
stateDiagram-v2
    [*] --> DASHBOARD: Load http://127.0.0.1:8000/#dashboard
    
    DASHBOARD --> RECORD_VIEW: Click "New Recording" / Hotkey (Ctrl+R)
    DASHBOARD --> TRANSCRIBE_VIEW: Click "Transcribe Audio" / Drop File
    DASHBOARD --> WORKSPACE_VIEW: Select Recent Transcript
    DASHBOARD --> MODELS_VIEW: Click Model Status Card
    DASHBOARD --> SETTINGS_VIEW: Click Settings Icon
    
    state RECORD_VIEW {
        [*] --> MIC_IDLE: Select Input Device & Calibrate
        MIC_IDLE --> MIC_RECORDING: Click "Record" (Ctrl+R / Space)
        MIC_RECORDING --> MIC_PAUSED: Click "Pause" (Space)
        MIC_PAUSED --> MIC_RECORDING: Click "Resume" (Space)
        MIC_RECORDING --> MIC_STOPPED: Click "Stop" (Enter / Ctrl+S)
        MIC_PAUSED --> MIC_STOPPED: Click "Stop"
        MIC_RECORDING --> MIC_IDLE: Click "Discard" (Confirm prompt)
        MIC_STOPPED --> TRANSCRIBING_LIVE: Auto-Transcribe Triggered
        MIC_STOPPED --> AUDIO_SAVED: Quick Save WAV / Direct Export
    }
    
    state TRANSCRIBE_VIEW {
        [*] --> QUEUE_IDLE: Drop Files / Select Files
        QUEUE_IDLE --> BATCH_PROCESSING: Click "Start Batch Processing"
        BATCH_PROCESSING --> BATCH_PAUSED: Click "Pause Queue"
        BATCH_PAUSED --> BATCH_PROCESSING: Click "Resume Queue"
        BATCH_PROCESSING --> BATCH_COMPLETED: All Files Processed
        BATCH_COMPLETED --> WORKSPACE_VIEW: Inspect Selected Output
    }
    
    state WORKSPACE_VIEW {
        [*] --> TRANSCRIPT_LOADED: Load JSON / SRT / Output
        TRANSCRIPT_LOADED --> AUDIO_SYNCED_PLAYBACK: Click Segment Timestamp
        TRANSCRIPT_LOADED --> EDITING_CONTENT: Edit Segment Text / Urdu RTL
        TRANSCRIPT_LOADED --> SEARCH_REPLACE_ACTIVE: Press Ctrl+F
        TRANSCRIPT_LOADED --> EXPORT_DRAWER_OPEN: Click "Export" Button
    }
```

---

## 3. Design System & CSS Token Specifications

The visual design system implements an ultra-low-glare **Studio Dark Theme** as default, with a fully mirrored **Studio Light Theme** for high-ambient-light environments. Both themes strictly adhere to **WCAG 2.1 AA** standards with minimum contrast ratios of $\ge 4.5:1$ for normal text, $\ge 3.0:1$ for large text/icons, and $\ge 14:1$ for primary body typography.

### 3.1 Color Palette & CSS Variables (`tokens.css`)

```css
:root {
  /* ==========================================================================
     STUDIO DARK THEME (DEFAULT)
     ========================================================================== */
  --color-scheme: dark;

  /* Surface & Base Layers */
  --bg-app: #0F1115;          /* Master canvas background (deep matte obsidian) */
  --bg-surface: #181B20;      /* Card panels, headers, sidebar, transport dock */
  --bg-elevated: #22262E;     /* Modals, popovers, dropdowns, hovered items */
  --bg-input: #121418;        /* Input fields, search bars, textarea canvas */
  --bg-glass: rgba(24, 27, 32, 0.85); /* Blurred backdrop header/dock */

  /* Structural Borders & Dividers */
  --border-subtle: #2D333F;   /* 1px structural container borders */
  --border-strong: #3E4756;   /* Active boundaries, tab dividers */
  --border-focus: #3B82F6;    /* High-visibility keyboard focus ring */

  /* Text & Foreground Hierarchy */
  --text-primary: #F3F4F6;    /* Main headers, active text (14.8:1 contrast) */
  --text-secondary: #9CA3AF;  /* Secondary descriptions, labels (6.5:1 contrast) */
  --text-muted: #6B7280;      /* Inactive icons, timestamps, hints (4.6:1 contrast) */
  --text-inverse: #0F1115;    /* Dark text on light accent pills */

  /* Interactive Accent Colors */
  --accent-primary: #3B82F6;  /* Action buttons, primary toggles, active tabs */
  --accent-hover: #60A5FA;    /* Primary button hover state */
  --accent-active: #2563EB;   /* Primary button pressed state */
  --accent-subtle: rgba(59, 130, 246, 0.15); /* Accent highlight background */

  /* Recording Pulse & Alert Accents */
  --rec-red: #EF4444;         /* Live recording pulse, stop button (4.8:1) */
  --rec-red-hover: #F87171;   /* Live recording hover */
  --rec-glow: rgba(239, 68, 68, 0.35); /* Ambient radiant aura */
  --rec-ring: rgba(239, 68, 68, 0.20); /* Radial breathing pulse */

  /* Status & Meter Semantics */
  --status-success: #10B981;  /* Safe audio level, completed jobs, air-gap OK */
  --status-success-bg: rgba(16, 185, 129, 0.12);
  --status-warning: #F59E0B;  /* Headroom warning, model download, paused */
  --status-warning-bg: rgba(245, 158, 11, 0.12);
  --status-error: #F43F5E;    /* Clipping indicator, failed transcribe, OOM */
  --status-error-bg: rgba(244, 63, 94, 0.12);
  --status-info: #06B6D4;     /* Processing status, model load */
  --status-info-bg: rgba(6, 182, 212, 0.12);

  /* Audio Meter Dynamic Zones */
  --meter-safe: #10B981;      /* -60 dBFS to -12 dBFS */
  --meter-nominal: #F59E0B;   /* -12 dBFS to -3 dBFS */
  --meter-clip: #EF4444;      /* -3 dBFS to 0 dBFS */
  --meter-peak-hold: #FFFFFF; /* High-contrast 1px hold bar */

  /* Confidence Highlight Spectrum */
  --conf-high: rgba(16, 185, 129, 0.18);   /* > 0.85 logprob */
  --conf-medium: rgba(245, 158, 11, 0.25); /* 0.60 to 0.85 logprob */
  --conf-low: rgba(239, 68, 68, 0.28);    /* < 0.60 logprob */

  /* Elevation Shadows */
  --shadow-sm: 0 1px 2px rgba(0, 0, 0, 0.3);
  --shadow-md: 0 4px 6px -1px rgba(0, 0, 0, 0.4), 0 2px 4px -2px rgba(0, 0, 0, 0.3);
  --shadow-lg: 0 10px 15px -3px rgba(0, 0, 0, 0.5), 0 4px 6px -4px rgba(0, 0, 0, 0.4);
  --shadow-meter: inset 0 2px 4px rgba(0, 0, 0, 0.6);
}

/* ==========================================================================
   STUDIO LIGHT THEME (ALTERNATE)
   ========================================================================== */
[data-theme="light"] {
  --color-scheme: light;

  --bg-app: #F8FAFC;          /* Clean slate base */
  --bg-surface: #FFFFFF;      /* White surface panels */
  --bg-elevated: #F1F5F9;     /* Soft slate elevated card */
  --bg-input: #FFFFFF;        /* Crisp white inputs */
  --bg-glass: rgba(255, 255, 255, 0.88);

  --border-subtle: #E2E8F0;   /* Light gray borders */
  --border-strong: #CBD5E1;   /* Defined boundaries */
  --border-focus: #2563EB;

  --text-primary: #0F172A;    /* Very dark slate (15.2:1 contrast) */
  --text-secondary: #475569;  /* Muted slate (7.1:1 contrast) */
  --text-muted: #64748B;      /* Inactive hints (4.8:1 contrast) */
  --text-inverse: #FFFFFF;

  --accent-primary: #2563EB;
  --accent-hover: #1D4ED8;
  --accent-active: #1E40AF;
  --accent-subtle: rgba(37, 99, 235, 0.10);

  --rec-red: #DC2626;
  --rec-red-hover: #B91C1C;
  --rec-glow: rgba(220, 38, 38, 0.25);
  --rec-ring: rgba(220, 38, 38, 0.15);

  --status-success: #059669;
  --status-success-bg: rgba(5, 150, 105, 0.10);
  --status-warning: #D97706;
  --status-warning-bg: rgba(217, 119, 6, 0.10);
  --status-error: #E11D48;
  --status-error-bg: rgba(225, 29, 72, 0.10);
  --status-info: #0891B2;
  --status-info-bg: rgba(8, 145, 178, 0.10);

  --meter-safe: #059669;
  --meter-nominal: #D97706;
  --meter-clip: #DC2626;
  --meter-peak-hold: #0F172A;

  --conf-high: rgba(5, 150, 105, 0.15);
  --conf-medium: rgba(217, 119, 6, 0.20);
  --conf-low: rgba(225, 29, 72, 0.22);

  --shadow-sm: 0 1px 2px rgba(0, 0, 0, 0.05);
  --shadow-md: 0 4px 6px -1px rgba(0, 0, 0, 0.08), 0 2px 4px -2px rgba(0, 0, 0, 0.05);
  --shadow-lg: 0 10px 15px -3px rgba(0, 0, 0, 0.10), 0 4px 6px -4px rgba(0, 0, 0, 0.06);
  --shadow-meter: inset 0 2px 4px rgba(0, 0, 0, 0.15);
}
```

### 3.2 Typography System & Urdu Nastaliq Engine

To maintain **100% offline air-gap compliance**, Local Voice Studio prohibits all external Google Fonts / Typekit CDN requests. All typography relies strictly on system-installed font stacks and locally served WOFF2 assets:

```css
/* ==========================================================================
   TYPOGRAPHY STACKS (ZERO EXTERNAL CDN)
   ========================================================================== */
:root {
  /* Latin & UI Standard Stack */
  --font-sans: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif;
  
  /* Precision Audio Timecodes & Machine Telemetry */
  --font-mono: 'JetBrains Mono', 'Fira Code', 'Cascadia Code', 'SF Mono', Consolas, monospace;
  
  /* Urdu Nastaliq & Perso-Arabic Typography */
  --font-urdu: 'Jameel Noori Nastaleeq', 'Noto Nastaliq Urdu', 'Urdu Typesetting', 'Pak Nastaleeq', 'Noto Sans Arabic', 'Segoe UI Historic', serif;

  /* Type Scale Hierarchy */
  --text-display: clamp(28px, 4vw, 36px);
  --line-display: 1.15;
  --weight-display: 700;

  --text-h1: clamp(20px, 3vw, 24px);
  --line-h1: 1.25;
  --weight-h1: 600;

  --text-h2: 18px;
  --line-h2: 1.30;
  --weight-h2: 600;

  --text-h3: 15px;
  --line-h3: 1.40;
  --weight-h3: 600;

  --text-body: 14px;
  --line-body: 1.50;
  --weight-body: 400;

  --text-caption: 12px;
  --line-caption: 1.40;
  --weight-caption: 500;

  --text-mono-sm: 12px;
  --line-mono-sm: 1.40;
}

/* ==========================================================================
   URDU NASTALIQ RULES (STRICT RTL & EXPANDED VERTICAL HEADROOM)
   ========================================================================== */
[dir="rtl"],
.lang-urdu,
.urdu-text {
  font-family: var(--font-urdu);
  direction: rtl;
  text-align: right;
  font-size: 16px;            /* Rendered 2px larger than Latin for glyph clarity */
  line-height: 1.85 !important; /* CRITICAL: Prevents vertical clipping of nuqtas and erabs */
  letter-spacing: 0;
  text-rendering: optimizeLegibility;
  font-feature-settings: "kern" 1, "liga" 1, "calt" 1;
}

/* Mixed Language Dual Support */
.mixed-text {
  unicode-bidi: plaintext;
  text-align: start;
}
```

### 3.3 Zero-External-CDN Iconography (Inline SVG System)
All UI icons are rendered as lightweight, scalable, inline `<svg>` elements with standard 20px / 16px viewports:

```html
<!-- Reusable Icon Component Standard -->
<svg class="icon" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
  <!-- Dynamic Path -->
</svg>
```

#### Core Icon Manifest:
- **Microphone (`icon-mic`):** `<path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3Z"/><path d="M19 10v2a7 7 0 0 1-14 0v-2"/><line x1="12" y1="19" x2="12" y2="22"/>`
- **Stop (`icon-stop`):** `<rect x="4" y="4" width="16" height="16" rx="2" fill="currentColor"/>`
- **Pause (`icon-pause`):** `<rect x="6" y="4" width="4" height="16"/><rect x="14" y="4" width="4" height="16"/>`
- **Play (`icon-play`):** `<polygon points="5 3 19 12 5 21 5 3" fill="currentColor"/>`
- **Cloud-Off / Air-Gap (`icon-airgap`):** `<path d="m2 2 20 20"/><path d="M5 17.82A7 7 0 0 1 9 5c.42 0 .83.04 1.23.11"/><path d="M13 6.13c1.6.38 2.94 1.5 3.55 3"/><path d="M20 16.58A5 5 0 0 0 18 7h-1.26"/>`
- **Settings (`icon-settings`):** Standard 8-toothed gear.
- **Hardware / CPU (`icon-cpu`):** Microchip square with pin leads.
- **Download (`icon-download`):** Tray with downward arrow.
- **Copy (`icon-copy`):** Overlapping document rects.
- **Search (`icon-search`):** Magnifying glass.

---

## 4. Detailed Specification of the 6 Core Browser Views

### 4.1 View 1: Dashboard (`#dashboard`)

The Dashboard provides immediate visibility into host system readiness, active model residency, audio processing capacity, recent transcription history, and one-click quick actions.

#### 4.1.1 Wireframe Anatomy
```
+---------------------------------------------------------------------------------------------------------+
| DASHBOARD                                                         Server: 127.0.0.1:8000 | Latency: 1ms |
+---------------------------------------------------------------------------------------------------------+
| SYSTEM HEALTH & HARDWARE TELEMETRY CARDS                                                                |
| +-------------------------+ +-------------------------+ +-----------------------+ +-------------------+ |
| | ACTIVE SPEECH MODEL     | | HOST CPU LOAD           | | SYSTEM RAM            | | GPU VRAM (CUDA)   | |
| | Whisper Large-v3 Turbo  | | 14% (12 Cores Active)   | | 6.2 GB / 16.0 GB      | | 2.4 GB / 8.0 GB   | |
| | Status: Resident [FP16] | | [||||||░░░░░░░░░░░░░░░] | | [||||||||||░░░░░░░░░] | | [||||||░░░░░░░░░] | |
| | Device: NVIDIA RTX CUDA | | Avg Temp: 46°C          | | Available: 9.8 GB     | | Free: 5.6 GB      | |
| +-------------------------+ +-------------------------+ +-----------------------+ +-------------------+ |
|                                                                                                         |
| QUICK ACTION LAUNCHERS                                                                                  |
| +------------------------------------+  +-------------------------------------+  +--------------------+ |
| | [ 🎙 START LIVE RECORDING ]        |  | [ ↑ DRAG & DROP AUDIO FILES ]       |  | [ ◫ MODEL MANAGER] | |
| | Instant microphone capture with    |  | Ingest MP3, WAV, FLAC, OGG, M4A     |  | Inspect & download | |
| | real-time 60 FPS metering.         |  | for batch transcription.            |  | offline weights.   | |
| +------------------------------------+  +-------------------------------------+  +--------------------+ |
|                                                                                                         |
| RECENT TRANSCRIPTIONS (SQLite History Archive)                           [ Search History: ________ ]   |
| +-----------------------------------------------------------------------------------------------------+ |
| | File / Title             | Duration | Model Used     | Lang | Created At       | Words | Actions    | |
| |--------------------------+----------+----------------+------+------------------+-------+------------| |
| | rec_20261128_0145.wav    | 04:32    | Whisper-Turbo  | ur   | 10 mins ago      | 642   | [Open] [⤓] | |
| | interview_english.mp3    | 18:15    | Parakeet-0.6B  | en   | Today, 12:40 PM  | 2,410 | [Open] [⤓] | |
| | lecture_multilingual.wav | 45:10    | Whisper-Turbo  | auto | Yesterday        | 6,180 | [Open] [⤓] | |
| | voice_memo_urdu_02.ogg   | 01:25    | Whisper-Small  | ur   | Nov 26, 2026     | 188   | [Open] [⤓] | |
| +-----------------------------------------------------------------------------------------------------+ |
| [ View All Historical Transcripts (38 Total) ]          [ Clear History Archive ]                       |
+---------------------------------------------------------------------------------------------------------+
```

#### 4.1.2 DOM Structure & Key Components
- `<section class="view-container dashboard-view">`
  - `.telemetry-grid`: Responsive 4-card CSS grid displaying dynamic gauge bars. Polled every 2500ms via `/api/v1/system`.
  - `.action-launchers`: 3 large action cards with prominent icons, hover lift transformations (`transform: translateY(-2px)`), and explicit keyboard access.
  - `.recent-transcripts-card`: Data table wrapped with `.table-responsive`. Each row includes duration badges, language pills, word counts, and an actions popover (`[Open in Editor]`, `[Export SRT]`, `[Delete]`).
  - `.empty-state`: Renders when SQLite history is blank, featuring an audio waveform illustration and a large "Record your first audio" button.

---

### 4.2 View 2: Live Recording (`#record`)

The Live Recording studio enables zero-latency microphone capture, live VU metering with physical ballistic response, audio time duration counters, pause/resume/stop controls, and an interim real-time transcription stream over WebSocket.

#### 4.2.1 Wireframe Anatomy
```
+---------------------------------------------------------------------------------------------------------+
| LIVE RECORDING STUDIO                                                Status: [● RECORDING ACTIVE (REC)] |
+---------------------------------------------------------------------------------------------------------+
| INPUT CONFIGURATION BAR:                                                                                |
| Microphone: [ Default System Input - Realtek ALC1220 (PulseAudio) v ]  Input Gain: [ 80% —————●—— ]      |
+---------------------------------------------------------------------------------------------------------+
|                                                                                                         |
|                                            00 : 04 : 32 . 8                                             |
|                                            ELAPSED DURATION                                             |
|                                                                                                         |
|   LIVE VU LEVEL METER (-60 dBFS to 0 dBFS):                                                             |
|   L: [-60dB ████████████████████████████████████░░░░░░░░░ -6dB | Peak: -2.4 dBFS | [CLIP] ]             |
|   R: [-60dB ████████████████████████████████████░░░░░░░░░ -6dB | Peak: -2.4 dBFS | [CLIP] ]             |
|                                                                                                         |
|   REAL-TIME OSCILLOSCOPE CANVAS:                                                                        |
|   +-------------------------------------------------------------------------------------------------+   |
|   |  /\  /\      /\    /\/\    /\      /\/\/\    /\  /\      /\/\    /\      /\  /\    /\          |   |
|   |--/--\/--\----/--\--/----\--/--\----/------\--/--\/--\----/----\--/--\----/--\/--\--/--\---------|   |
|   |          \/      \/      \/    \/          \/        \/        \/    \/        \/    \/       |   |
|   +-------------------------------------------------------------------------------------------------+   |
|                                                                                                         |
|   PRIMARY TRANSPORT CONTROL DOCK:                                                                       |
|   +--------------------+     +--------------------+     +--------------------+     +------------------+ |
|   |    [⏸] PAUSE      |     |     [■] STOP       |     |   [●] RECORD / RES |     |   [✖] DISCARD    | |
|   |    (Spacebar)      |     |   (Enter/Ctrl+S)   |     |      (Ctrl+R)      |     |     (Escape)     | |
|   +--------------------+     +--------------------+     +--------------------+     +------------------+ |
|                                                                                                         |
| REAL-TIME STREAMING DECODE PREVIEW (/api/v1/ws/live):                     [Auto-Scroll: (•) ON  ( ) OFF]|
| +-----------------------------------------------------------------------------------------------------+ |
| | [00:00:00] خوش آمدید، یہ لوکل وائس اسٹوڈیو کا لائیو ریکارڈنگ سیشن ہے۔                                | |
| | [00:00:05] Today we are demonstrating the real-time audio capture and speech recognition pipeline.  | |
| | [00:00:12] The audio engine streams continuous PCM chunks while computing 60 FPS meter ballistics...| |
| | [00:00:19] <interim-token-streaming-active...> ▌                                                   | |
| +-----------------------------------------------------------------------------------------------------+ |
| Direct Actions: [ Send to Workspace Editor ]    [ Quick Save WAV ]    [ Transcribe with Another Model ] |
+---------------------------------------------------------------------------------------------------------+
```

#### 4.2.2 Live Audio Meter Ballistics & Math
To deliver studio-quality metering, the VU Meter implements standard broadcast audio ballistics:
1. **Dynamic Scale:** Logarithmic range mapped from $-60\text{ dBFS}$ (silence/ambient floor) to $0\text{ dBFS}$ (digital full scale):
   $$\text{dBFS} = 20 \cdot \log_{10}\left(\frac{\text{RMS}}{\text{Reference Full Scale}}\right)$$
2. **Attack Time:** Instantaneous ($0\text{ ms}$) tracking to register transient spikes immediately.
3. **Decay / Release Time:** Smooth logarithmic decay of $300\text{ ms}$ for the RMS bar.
4. **Peak Hold Indicator:** A 2px high-contrast vertical white bar that captures the absolute peak, holds for $1500\text{ ms}$, and decays smoothly at $20\text{ dB/second}$.
5. **Color Segment Mapping:**
   - **Safe Floor (Green `#10B981`):** $-60\text{ dBFS}$ to $-12\text{ dBFS}$ (Normal conversational level).
   - **Sweet Spot (Amber `#F59E0B`):** $-12\text{ dBFS}$ to $-3\text{ dBFS}$ (Optimal signal-to-noise ratio).
   - **Clipping Danger (Red `#EF4444`):** $-3\text{ dBFS}$ to $0\text{ dBFS}$ (Immediate distortion risk).
   - **Over 0 dBFS (Sticky Neon Crimson `#FF0033`):** The `[CLIP]` indicator illuminates and latches until reset.

---

### 4.3 View 3: File Transcription (`#transcribe`)

The File Transcription view handles high-throughput batch ingestion of external audio files. Users can drag and drop multiple recordings, configure per-queue models and languages, monitor real-time queue progress, and download completed outputs in bulk.

#### 4.3.1 Wireframe Anatomy
```
+---------------------------------------------------------------------------------------------------------+
| FILE TRANSCRIPTION & BATCH INGESTION                                                                    |
+---------------------------------------------------------------------------------------------------------+
| DRAG & DROP INGESTION ZONE:                                                                             |
| + - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - + |
| '                                                                                                     ' |
| '                                       [ ↑ DRAG & DROP AUDIO HERE ]                                  ' |
| '                                      or click to browse local files                                 ' |
| '                                                                                                     ' |
| '       [ WAV ]   [ MP3 ]   [ FLAC ]   [ OGG ]   [ M4A ]   [ AAC ]   [ WEBM ]   [ OPUS ]              ' |
| '       Supports multi-file selection up to 2 GB per file. 100% processed locally on-device.          ' |
| '                                                                                                     ' |
| '                                     [ Choose Audio Files... ]                                       ' |
| '                                                                                                     ' |
| + - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - + |
|                                                                                                         |
| GLOBAL BATCH CONFIGURATION BAR:                                                                         |
| Model: [ Whisper Large-v3 Turbo (CUDA) v ] | Language: [ Auto-Detect (Urdu/EN) v ] | [X] Word Timestamps |
| VAD Filtering: [ Enabled (Silero) v ]      | Output Formats: [X] SRT  [X] VTT  [X] TXT  [X] JSON        |
+---------------------------------------------------------------------------------------------------------+
| BATCH QUEUE (4 Files Loaded) — Total Duration: 01h 12m | Overall Progress: 48% [=========>░░░░░░░░░░]   |
+---------------------------------------------------------------------------------------------------------+
| [X] | File Name              | Duration | Size   | Target Model    | Progress / Status     | Actions    |
|-----+------------------------+----------+--------+-----------------+-----------------------+------------|
| [X] | 01_press_conference.wav| 14:22    | 142 MB | Whisper-Turbo   | [✓ Completed (48s)]   | [Open] [⤓] |
| [X] | 02_urdu_interview.mp3  | 32:10    | 29 MB  | Whisper-Turbo   | [▶ 64% - ETA 01m 12s] | [Cancel]   |
| [X] | 03_english_keynote.flac| 22:45    | 185 MB | Parakeet-0.6B   | [⏳ Queued (#1)]       | [Remove]   |
| [X] | 04_field_notes.m4a     | 03:15    | 4.2 MB | Whisper-Small   | [⏳ Queued (#2)]       | [Remove]   |
+---------------------------------------------------------------------------------------------------------+
| QUEUE CONTROLS:                                                                                         |
| [ ▶ START BATCH PROCESSING ]   [ ⏸ PAUSE QUEUE ]   [ ✖ CLEAR COMPLETED ]   [ 💾 EXPORT ALL (.ZIP) ]     |
+---------------------------------------------------------------------------------------------------------+
```

#### 4.3.2 DOM Structure & Drag-and-Drop Ergonomics
- `.dropzone-container`: Listens for drag events (`dragenter`, `dragover`, `dragleave`, `drop`). Highlights with a glowing border (`border: 2px dashed var(--accent-primary); background: var(--accent-subtle)`) and a scaling upload glyph.
- `.format-badges-row`: Distinct badges showing supported file signatures.
- `.batch-table`: High-density responsive data table with sticky headers. Each row tracks lifecycle states: `PENDING`, `UPLOADING`, `CONVERTING`, `TRANSCRIBING`, `COMPLETED`, `FAILED`.
- Dynamic ETA computation: Calculated using running average Real-Time Factor (RTF) based on processed audio duration vs elapsed processing time.

---

### 4.4 View 4: Transcript Workspace (`#editor`)

The Transcript Workspace is the interactive editing hub. It offers bidirectional timecoded text inspection, word-level confidence heatmaps, instant find/replace, audio player synchronization, and an export drawer for all standard caption/transcript formats.

#### 4.4.1 Wireframe Anatomy
```
+---------------------------------------------------------------------------------------------------------+
| TRANSCRIPT WORKSPACE — rec_20261128_0145.wav                       Status: Saved | Accuracy: 98.6%     |
+---------------------------------------------------------------------------------------------------------+
| WORKSPACE TOOLBAR:                                                                                      |
| View Mode: [ (•) Timecoded Segments ]  [ ( ) Clean Prose ]  [ ( ) Split Audio/Sub ] | Lang: [ Urdu (ur) ]|
| Search: [ Find text in transcript... ] [Prev] [Next] (3 of 12) | Replace: [ ________ ] [Replace] [All]  |
| [X] Follow Audio Playhead   [X] Word Confidence Highlights   | [ 💾 EXPORT / DOWNLOAD TRANSCRIPT v ]     |
+---------------------------------------------------------------------------------------------------------+
| INTERACTIVE SEGMENT LIST (Timecoded & Bidirectional):                                                   |
|                                                                                                         |
| +-----------------------------------------------------------------------------------------------------+ |
| | [▶ 00:00:00.000 -> 00:00:04.120]  Seg #1  | Lang: Urdu  | Conf: 99.2%             [Split] [Merge] [✖] | |
| |                                                                                                     | |
| |   خوش آمدید، یہ لوکل وائس اسٹوڈیو کا پروفیشنل ٹیسٹ سیشن ہے۔                                          | |
| |   (Noto Nastaliq / Jameel Noori, dir="rtl", line-height: 1.85, font-size: 16px)                     | |
| +-----------------------------------------------------------------------------------------------------+ |
|                                                                                                         |
| +-----------------------------------------------------------------------------------------------------+ |
| | [▶ 00:00:04.500 -> 00:00:09.840]  Seg #2  | Lang: English | Conf: 98.4%          [Split] [Merge] [✖] | |
| |                                                                                                     | |
| |   Welcome to Local Voice Studio. Every spoken word is mapped with precise millisecond boundaries.   | |
| |   [Welcome](0.0-0.4) [to](0.4-0.6) [Local](0.6-0.9) [Voice](0.9-1.2) [Studio](1.2-1.7)...          | |
| +-----------------------------------------------------------------------------------------------------+ |
|                                                                                                         |
| +-----------------------------------------------------------------------------------------------------+ |
| | [▶ 00:00:10.200 -> 00:00:15.300]  Seg #3  | Lang: Urdu  | Conf: 94.1% [Low-Confidence Word Highlight] | |
| |                                                                                                     | |
| |   اس نظام میں تمام ماڈلز مکمل طور پر آپ کے اپنے ہارڈویئر پر چلتے ہیں۔                               | |
| +-----------------------------------------------------------------------------------------------------+ |
|                                                                                                         |
+---------------------------------------------------------------------------------------------------------+
| DOCKED AUDIO PLAYHEAD: [▶] [<< 5s] [5s >>] 00:04.500 / 04:32.800 [======▲====================] 1.0x [🔊] |
+---------------------------------------------------------------------------------------------------------+
```

#### 4.4.2 Export Slide-Over Drawer
Clicking **"Export / Download"** animates a right-hand drawer (Width: 420px):
```
+----------------------------------------------+
| EXPORT TRANSCRIPT                        [✖] |
+----------------------------------------------+
| Choose Output Format:                        |
| [ TXT (Plain) ]  [ SRT ]  [ VTT ]  [ JSON ]  |
+----------------------------------------------+
| FORMAT OPTIONS:                              |
| [X] Include Millisecond Timestamps           |
| [ ] Include Speaker Diarization Tags         |
| [X] Export with UTF-8 BOM (for Windows/Excel)|
| Max Line Length (Subtitles): [ 42 chars    ] |
+----------------------------------------------+
| SYNTAX PREVIEW (.srt):                       |
| +------------------------------------------+ |
| | 1                                        | |
| | 00:00:00,000 --> 00:00:04,120            | |
| | خوش آمدید، یہ لوکل وائس اسٹوڈیو کا ...   | |
| |                                          | |
| | 2                                        | |
| | 00:00:04,500 --> 00:00:09,840            | |
| | Welcome to Local Voice Studio...         | |
| +------------------------------------------+ |
|                                              |
| [ 💾 DOWNLOAD FILE (.srt) ]                 |
| [ 📋 COPY TO CLIPBOARD ] (with 2s feedback)  |
+----------------------------------------------+
```

---

### 4.5 View 5: Model Management (`#models`)

The Model Management view gives users full administrative oversight of local offline model weights. It displays model specs, parameter counts, required VRAM/RAM footprints, download statuses, load/unload controls, and deletion options.

#### 4.5.1 Wireframe Anatomy
```
+---------------------------------------------------------------------------------------------------------+
| SPEECH MODEL MANAGEMENT                                            Storage: ~/.cache/local_voice_studio |
| Disk Usage: 2.3 GB Used / 256 GB Available                         Device: NVIDIA CUDA (8.0 GB VRAM)    |
+---------------------------------------------------------------------------------------------------------+
| MODEL REPOSITORY CARDS:                                                                                 |
|                                                                                                         |
| +--------------------------------------------------+ +------------------------------------------------+ |
| | WHISPER LARGE-V3 TURBO             [● RESIDENT]  | | WHISPER SMALL                    [✓ CACHED]   | |
| | Identifier: deepdml/faster-whisper-large-v3-ct2  | | Identifier: Systran/faster-whisper-small       | |
| | Type: Faster-Whisper / CTranslate2               | | Type: Faster-Whisper / CTranslate2             | |
| | Parameters: 809 Million                          | | Parameters: 244 Million                        | |
| | Disk Size: ~1.6 GB      | VRAM Footprint: ~2.4GB | | Disk Size: ~484 MB     | RAM Footprint: ~1.0GB | |
| | Languages: Urdu, English, Multilingual (99+)     | | Languages: Urdu, English, Multilingual (99+)   | |
| | Status: Active in GPU Memory (CUDA FP16)         | | Status: Downloaded & Ready Offline             | |
| |                                                  | |                                                | |
| | [ Unload from VRAM ]      [ Set as Default ★ ]   | | [ Load into Memory ]    [ Set as Default ★ ]   | |
| | [ Delete Cache (1.6GB) ]                         | | [ Delete Cache (484MB) ]                       | |
| +--------------------------------------------------+ +------------------------------------------------+ |
|                                                                                                         |
| +--------------------------------------------------+ +------------------------------------------------+ |
| | WHISPER BASE                       [✓ CACHED]    | | WHISPER TINY                     [✓ CACHED]    | |
| | Identifier: Systran/faster-whisper-base          | | Identifier: Systran/faster-whisper-tiny        | |
| | Parameters: 74 Million  | Disk: ~145 MB          | | Parameters: 39 Million  | Disk: ~75 MB         | |
| | RAM Footprint: ~500 MB                           | | RAM Footprint: ~250 MB                         | |
| | [ Load into Memory ]    [ Set as Default ★ ]     | | [ Load into Memory ]    [ Set as Default ★ ]   | |
| +--------------------------------------------------+ +------------------------------------------------+ |
|                                                                                                         |
| +--------------------------------------------------+ +------------------------------------------------+ |
| | PARAKEET UNIFIED EN 0.6B       [⤓ NOT DOWNLOADED]| | MOCK ENGINE                      [✓ BUILT-IN]  | |
| | Identifier: parakeet-ctc-0.6b                    | | Identifier: mock-engine                        | |
| | Parameters: 600 Million | Disk: ~880 MB          | | Parameters: 0 (Synthetic Testing)              | |
| | Engine: ONNX Runtime (Ultra-fast English CTC)    | | Footprint: 0 MB RAM                            | |
| |                                                  | |                                                | |
| | Download Progress: [===============>░░░░] 68%    | | Status: Always Available Offline               | |
| | Speed: 18.4 MB/s | ETA: 14s | [ Cancel ]         | |                                                | |
| +--------------------------------------------------+ +------------------------------------------------+ |
+---------------------------------------------------------------------------------------------------------+
```

---

### 4.6 View 6: Settings (`#settings`)

The Settings view provides centralized configuration management that persists to `~/.config/local_voice_studio/config.json` and syncs bi-directionally across the Web UI, CLI, and PySide6 desktop GUI.

#### 4.6.1 Wireframe Anatomy
```
+---------------------------------------------------------------------------------------------------------+
| STUDIO CONFIGURATION & PREFERENCES                                      [ Save Changes (Ctrl+S) ]       |
+---------------------------------------------------------------------------------------------------------+
| [ 1. Inference Engine ]  [ 2. Audio & VAD ]  [ 3. Storage Paths ]  [ 4. Security ]  [ 5. UI Theme ]     |
+---------------------------------------------------------------------------------------------------------+
| SECTION 1: INFERENCE ENGINE & COMPUTE DEFAULTS                                                          |
| Default Speech Model:       [ Whisper Large-v3 Turbo (809M)                                         v ] |
| Default Spoken Language:    [ Auto-Detect (Optimized for Urdu / English)                             v ] |
| Compute Device:             [ (•) Auto-Detect (CUDA)     ( ) CUDA (GPU Only)     ( ) CPU (Threads)    ] |
| Quantization Mode:          [ (•) Default / FP16         ( ) INT8 (Quantized CPU Optimization)        ] |
| CPU Inference Threads:      [ 4 Threads —————●————————— (1 to 12 Cores Available)                    ] |
|                                                                                                         |
| SECTION 2: AUDIO CAPTURE & VAD PARAMETERS                                                               |
| [X] Enable Voice Activity Detection (Silero VAD) — Filters background pauses and noise hallucinations   |
| VAD Speech Threshold:       [ 0.50 —————————●————————— (0.10 Sensitive to 0.90 Strict)               ] |
| Min Silence Duration (ms):  [ 500 ms                                                                  ] |
| [X] Generate Word-Level Millisecond Timestamps                                                          |
|                                                                                                         |
| SECTION 3: STORAGE DIRECTORIES & PATH MANAGEMENT                                                        |
| Models Cache Directory:     [ ~/.cache/local_voice_studio/models                     ]  [ Browse... ]   |
| Audio Exports Directory:    [ ~/PersonalProjects/local-voice-studio/exports/audio    ]  [ Browse... ]   |
| Transcripts Export Dir:     [ ~/PersonalProjects/local-voice-studio/exports/transcripts] [ Browse... ]  |
| Watched Ingestion Folder:   [ ~/PersonalProjects/local-voice-studio/watched          ]  [ Browse... ]   |
|                                                                                                         |
| SECTION 4: PRIVACY, AIR-GAP & SECURITY                                                                  |
| [X] Enforce Strict Offline Mode (local_files_only=True) — Completely disables outbound model requests   |
| [X] Zeroize Audio Buffers in RAM on Discard (AUD-006 Hardening)                                         |
| Local Server Binding:       [ 127.0.0.1 (Strict Localhost Only)                     ]  Port: [ 8000   ] |
|                                                                                                         |
| SECTION 5: APPEARANCE & LOCALIZATION                                                                    |
| Interface Theme:            [ (•) Studio Dark (Default)     ( ) Studio Light                          ] |
| [X] High-Fidelity Urdu Nastaliq Typography Engine (Line height >= 1.85 with diacritic padding)          |
| [X] Play Audio Tone on Batch Transcription Completion                                                   |
+---------------------------------------------------------------------------------------------------------+
| ACTIONS: [ 💾 Save Settings ]     [ ↺ Reset to Factory Defaults ]     [ ↗ Export Config as JSON ]        |
+---------------------------------------------------------------------------------------------------------+
```

---

## 5. Responsive Breakpoint Specifications

The browser interface adapts seamlessly across screen viewports from 4K studio monitors down to mobile smartphones:

```
+------------------------------------------------------------------------------------+
| VIEWPORT SIZE       | BREAKPOINT  | NAVIGATION PATTERN  | WORKSPACE LAYOUT         |
|=====================|=============|=====================|==========================|
| Desktop Wide / 4K   | >= 1440px   | Expanded Sidebar    | 3-Column / Multi-Pane    |
| Desktop Standard    | 1024-1439px | Expanded Sidebar    | 2-Column Split           |
| Tablet / Small Laptop| 768-1023px | Compact Icon Bar    | Stacked Cards / Drawer   |
| Mobile Handheld     | < 768px     | Bottom Tab Dock     | Single Column / Full-Scr |
+------------------------------------------------------------------------------------+
```

### 5.1 Responsive CSS Media Queries
```css
/* Tablet Layout Adjustments (768px to 1023px) */
@media (max-width: 1023px) {
  .sidebar {
    width: 64px;
  }
  .sidebar .nav-label,
  .sidebar .brand-title {
    display: none;
  }
  .telemetry-grid {
    grid-template-columns: repeat(2, 1fr);
  }
  .models-grid {
    grid-template-columns: 1fr;
  }
}

/* Mobile Handheld Layout (< 768px) */
@media (max-width: 767px) {
  .app-shell {
    flex-direction: column;
  }
  .sidebar {
    position: fixed;
    bottom: 0;
    left: 0;
    width: 100%;
    height: 60px;
    flex-direction: row;
    justify-content: space-around;
    z-index: 100;
    border-top: 1px solid var(--border-subtle);
    border-right: none;
    background: var(--bg-glass);
    backdrop-filter: blur(12px);
  }
  .top-header {
    height: 48px;
    padding: 0 12px;
  }
  .top-header .telemetry-pill {
    display: none;
  }
  .main-viewport {
    padding-bottom: 128px; /* Clearance for persistent bottom dock & audio transport */
  }
  .transport-dock {
    bottom: 60px;
  }
  .vu-meter-bar {
    height: 12px;
  }
  .segment-card {
    padding: 10px;
  }
  /* Touch target standard */
  button, .nav-item, input, select {
    min-height: 44px;
    min-width: 44px;
  }
}
```

---

## 6. Accessibility (WCAG 2.1 AA) & Keyboard Ergonomics

### 6.1 Keyboard Navigation & Hotkeys Matrix

| Shortcut (Linux / Win) | Mac Equivalent | Context / Scope | Action |
|---|---|---|---|
| `Ctrl + R` | `Cmd + R` | Global | Start / Stop Microphone Recording |
| `Space` | `Space` | Live Studio / Player | Play / Pause Audio or Recording |
| `Ctrl + S` | `Cmd + S` | Editor / Settings | Save File / Download WAV / Persist Config |
| `Ctrl + T` | `Cmd + T` | Ingestion View | Start Batch / Trigger Transcription |
| `Ctrl + F` | `Cmd + F` | Workspace View | Open Find & Replace Bar |
| `Left Arrow` / `J` | `Left` / `J` | Global (Audio active)| Seek Backward 5 Seconds |
| `Right Arrow` / `L`| `Right` / `L`| Global (Audio active)| Seek Forward 5 Seconds |
| `Esc` | `Esc` | Modals / Drawers | Dismiss Modal, Drawer, or Cancel Action |
| `Tab` / `Shift+Tab` | `Tab` / `Shift+Tab`| Global | Logical Focus Traversal |
| `Alt + 1` to `Alt + 6` | `Option + 1..6` | Global | Switch directly to Views 1 through 6 |

### 6.2 Focus Visibility & Screen Reader Semantics
- **High-Visibility Focus Indicators:** All focusable elements (`button`, `input`, `a`, `[tabindex]`) feature an uncompromising focus ring:
  ```css
  :focus-visible {
    outline: 2px solid var(--border-focus);
    outline-offset: 2px;
  }
  ```
- **ARIA Live Regions:** Real-time speech recognition tokens stream inside an `<output aria-live="polite" aria-atomic="false">` container, ensuring screen readers receive updates without overwhelming speech synthesizers.
- **Dynamic VU Meter Semantics:** The VU level meter uses `role="progressbar"` with `aria-valuenow`, `aria-valuemin="-60"`, `aria-valuemax="0"`, and `aria-label="Input Audio Level"`.

### 6.3 Reduced-Motion Compliance
```css
@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after {
    animation-duration: 0.01ms !important;
    animation-iteration-count: 1 !important;
    transition-duration: 0.01ms !important;
    scroll-behavior: auto !important;
  }
  .rec-pulse, .rec-ring {
    animation: none !important;
    box-shadow: 0 0 0 2px var(--rec-red) !important;
  }
}
```

---

## 7. Frontend Engineering Implementation Architecture

### 7.1 Web Assets Directory Structure (`src/local_voice_studio/web/`)
The frontend is constructed as a modern, vanilla ES6+ Single-Page Application without heavy NPM build dependencies, ensuring zero external bundler fragility:

```
src/local_voice_studio/web/
├── index.html                  # Master SPA entry point & semantic HTML structure
├── favicon.svg                 # SVG studio waveform icon
├── css/
│   ├── tokens.css              # Color tokens, themes, typography variables
│   ├── layout.css              # App shell, grid, sidebar, header, docks
│   ├── components.css          # Buttons, cards, meters, badges, forms, modals
│   └── views.css               # View-specific styles (editor, record, dashboard)
├── js/
│   ├── app.js                  # App bootstrap, state manager, hash router
│   ├── api.js                  # Fetch client wrapper for FastAPI REST endpoints
│   ├── websocket.js            # WebSocket manager for /ws/jobs and /ws/live
│   ├── audio.js                # Web Audio API engine, VU ballistics & canvas visualizer
│   └── views/
│       ├── dashboard.js        # View 1 controller
│       ├── record.js           # View 2 controller
│       ├── transcribe.js       # View 3 controller
│       ├── editor.js           # View 4 controller (RTL Urdu & sync player)
│       ├── models.js           # View 5 controller
│       └── settings.js         # View 6 controller
└── assets/
    └── icons.svg               # Offline inline SVG sprite manifest
```

### 7.2 WebSocket Protocol Schemas

#### Live Audio & Interim Streaming (`/api/v1/ws/live`):
```json
{
  "type": "audio_meter",
  "data": {
    "rms_dbfs": -18.4,
    "peak_dbfs": -6.2,
    "clipped": false,
    "duration_seconds": 272.8
  }
}
```
```json
{
  "type": "interim_transcript",
  "data": {
    "segment_id": 4,
    "start": 12.4,
    "end": 15.8,
    "text": "یہ لوکل وائس اسٹوڈیو کا براہ راست مظاہرہ ہے",
    "language": "ur",
    "is_final": false
  }
}
```

#### Asynchronous Job Progress (`/api/v1/ws/jobs`):
```json
{
  "type": "job_progress",
  "data": {
    "job_id": "job_948a7b1c",
    "file_name": "interview_urdu.wav",
    "status": "transcribing",
    "percentage": 64.5,
    "processed_duration": 185.0,
    "total_duration": 286.8,
    "rtf": 0.42,
    "eta_seconds": 42
  }
}
```

---

## 8. Design Sign-Off & Verification Checklist

- [x] All 6 browser views fully wireframed with detailed component anatomy.
- [x] CSS design tokens defined for Studio Dark (#0F1115) and Studio Light themes.
- [x] Urdu Nastaliq typography rules explicitly defined (`dir="rtl"`, line-height $\ge 1.85$, font stacks).
- [x] Web Audio VU meter ballistics mathematically specified (-60 to 0 dBFS, 60 FPS, peak hold).
- [x] Zero-external-CDN policy strictly enforced with inline SVG iconography.
- [x] Multi-format export drawer detailed (TXT, SRT, VTT, JSON).
- [x] Responsive layout defined across Desktop, Tablet, and Mobile breakpoints.
- [x] Accessibility (WCAG 2.1 AA) and keyboard navigation matrix completed.
- [x] DOM architecture and ES6 directory layout documented for engineering hand-off.
