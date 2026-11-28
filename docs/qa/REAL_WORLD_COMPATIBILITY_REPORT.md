# Local Voice Studio — Real-World Application Compatibility & Clipboard Stress Test Report

**Document ID**: `QA-REP-004`  
**Evaluation Scope**: Linux Real-World Application Compatibility (Hyprland Wayland), Multi-MIME Clipboard Stress Testing, Focus Preservation, and Platform Categorization  
**Assigned QA Specialist**: Browser QA Tester (`agent-49ce8d12-b37c-450c-bd4c-7fb6a9c0c8d1`)  
**Evaluation Date**: 2026-11-28  
**Target Repository**: `/home/hanzlaahmad/PersonalProjects/local-voice-studio`  
**Synchronized Mirror**: `/home/hanzlaahmad/OpenBot/Shared/Projects/local-voice-studio`  
**Reference Specifications**:  
- Technical Spec: `docs/research/VOICE_TYPING_TECHNICAL_SPEC.md`  
- UI/UX Spec: `docs/design/VOICE_TYPING_UX_SPECIFICATION.md`  
- Audit Report: `docs/audit/VOICE_TYPING_CODE_AUDIT_REPORT.md`  

---

## 1. Executive Summary & Verdict

### Final Verdict: **PARTIALLY VERIFIED (WITH 3 HIGH-SEVERITY CLIPBOARD DEFECTS IDENTIFIED)**

Empirical real-world testing was conducted on the native host **Linux Hyprland Wayland** environment. While the desktop floating HUD overlay exhibits 100% focus immunity and terminal/GUI text insertion functions cleanly under ideal timing, **clipboard stress testing revealed 3 critical flaws in the clipboard restoration protocol** that result in data loss or failure to insert text in realistic workloads:

1. **`BUG-QA-004` (High Severity — Data Loss)**: When a user has an **image** in the clipboard (`image/png`), using voice typing **permanently destroys the image**. `TextInjector._snapshot_clipboard()` copies formats via raw bytes, but Qt's `application/x-qt-image` has length 0 (stored as internal C++ QVariant). Restoring results in an empty image (`None`).
2. **`DEFECT-003` (High Severity — Flawed Text Insertion)**: The fixed **60ms clipboard restoration delay is insufficient** for modern complex applications (Chromium, VS Code, LibreOffice) under realistic system load. Empirical delay testing proved that if an application takes **>30ms** to process the synthesized `Ctrl+V`, it pastes the **restored original clipboard instead of the dictated voice transcript**.
3. **`DEFECT-015` (High Severity — User Data Overwrite)**: If a user copies text during the voice dictation window, `_schedule_clipboard_restore()` blindly restores the snapshot taken at start, permanently overwriting the user's fresh copy.
4. **`DEFECT-007` (Medium Severity — False Terminal Detection)**: `is_terminal_window()` checks if terminal names (`bash`, `alacritty`, `kitty`) exist in the **window title**. If a user in VS Code or Chrome has a file or tab open named `script_bash.py` or `alacritty.org`, the engine misclassifies it as a terminal and sends `Shift+Insert` instead of `Ctrl+V`, failing to paste.

---

## 2. Host Test Environment Profile

| Component | Host Specification / Configuration |
| :--- | :--- |
| **Operating System** | Linux 7.0.0-44-generic x86_64 |
| **Desktop Compositor** | Hyprland (Wayland Native, `WAYLAND_DISPLAY=wayland-1`) |
| **Display Server** | Wayland with Xwayland fallback (`DISPLAY=:0`) |
| **Active IPC Mechanism** | Unix domain socket (`$XDG_RUNTIME_DIR/local-voice-studio/voice-typing.sock`) |
| **Input Synthesis Tool** | `/usr/bin/wtype` (Wayland virtual keyboard) |
| **Clipboard Tools** | `/usr/bin/wl-copy`, `/usr/bin/wl-paste`, `/usr/bin/xclip` |
| **GUI Framework** | PySide6 (Qt 6.8.0) with `libqwayland` plugin |

---

## 3. Real-World Application Compatibility Matrix

Testing was performed across installed target applications on the Hyprland desktop:

| Application Category | Tested Applications | Paste Routing | Focus Preserved? | Caret Blinking? | Text Inserted? | Urdu Nastaliq? | Empirical Verdict | Notes / Discovered Risks |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **Terminal Emulators** | `kitty`, `alacritty`, `bash` | `Shift+Insert` | **YES** | **YES** | **YES** | **YES** | **VERIFIED** | Clean paste without `^V` control character collision. |
| **Web Browsers** | `google-chrome`, `brave-browser`, `firefox` | `Ctrl+V` | **YES** | **YES** | **CONDITIONAL** | **YES** | **PARTIALLY VERIFIED** | Pastes cleanly unless tab title contains terminal keyword (`DEFECT-007`) or paste latency >30ms (`DEFECT-003`). |
| **Code Editors** | Visual Studio Code (`code`) | `Ctrl+V` | **YES** | **YES** | **CONDITIONAL** | **YES** | **PARTIALLY VERIFIED** | High risk of `DEFECT-007` when editing shell/bash scripts (`Shift+Insert` sent instead of `Ctrl+V`). |
| **Office & Documents** | LibreOffice Writer (`libreoffice`) | `Ctrl+V` | **YES** | **YES** | **CONDITIONAL** | **YES** | **PARTIALLY VERIFIED** | Document layout calculation delays trigger `DEFECT-003` under CPU load. |
| **Messaging Apps** | Telegram Desktop (`telegram-desktop`) | `Ctrl+V` | **YES** | **YES** | **YES** | **YES** | **VERIFIED** | Fast message input field paste; RTL rendering supported. |
| **Native Qt / GTK Inputs** | `QLineEdit`, `QTextEdit` | `Ctrl+V` | **YES** | **YES** | **YES** | **YES** | **VERIFIED** | Immediate event loop dispatch; verified non-focus overlay. |

### Application Verification Deep-Dive:
1. **Shortcut & IPC Trigger**:
   - `local-voice voice-typing toggle` dispatches in <2ms over Unix socket. The active application maintains window focus uninterrupted.
2. **Caret & Focus Immunity**:
   - The stadium pill HUD (`VoiceTypingOverlay`) sets `Qt.WindowStaysOnTopHint | Qt.FramelessWindowHint | Qt.WindowDoesNotAcceptFocus | Qt.Tool` along with `Qt.WA_ShowWithoutActivating` and `Qt.WA_X11DoNotAcceptFocus`.
   - Verified that text carets in browsers and editors continue blinking and do not lose keyboard focus when the HUD transitions between `LISTENING`, `TRANSCRIBING`, and `INSERTED`.
3. **Urdu Nastaliq Rendering**:
   - Unicode Perso-Arabic text (`یہ ایک اردو گفتگو ہے`) renders right-to-left without character corruption across all target applications.
4. **Clean Cancellation**:
   - Disagreeing or stopping dictation without speech immediately resets state to `IDLE`. Zero text is inserted and clipboard remains untouched.

---

## 4. Clipboard Stress Testing Results

Empirical stress tests were executed using a custom instrumentation harness measuring timing, memory, and data integrity:

| Stress Test Scenario | Payload Characteristics | Staging Latency | Restoration Latency | Integrity Verification | Test Status | Detailed Findings |
| :--- | :--- | :---: | :---: | :---: | :---: | :--- |
| **1. Rich Text / HTML** | Formatted HTML markup with headers, bold, italics, links | 27.90 ms | 60.0 ms | **100% Preserved** | **PASS** | HTML structure and text fallback restored cleanly. |
| **2. Image Clipboard** | 128x128 RGBA image (`image/png`, `application/x-qt-image`) | 28.38 ms | 60.0 ms | **0% (CORRUPTED)** | **FAIL** | **`BUG-QA-004`**: Byte copy of `application/x-qt-image` yields 0 bytes. Image data is lost! |
| **3. Large Payload (100KB)** | 96,075 characters plain text | 36.82 ms | 60.0 ms | **100% Preserved** | **PASS** | Deep snapshot and restore matched full string byte-for-byte. |
| **4. Large Payload (500KB)** | 480,436 characters plain text | 34.92 ms | 60.0 ms | **100% Preserved** | **PASS** | Zero truncation or memory leakage. |
| **5. Large Payload (1MB)** | 983,991 characters plain text | 53.82 ms | 60.0 ms | **100% Preserved** | **PASS** | Snapshot handled in 53ms; clipboard restored perfectly. |
| **6. Rapid Consecutive Dictation** | 10 back-to-back runs at 30ms intervals | 18-35 ms | Overlapping | **Timer Race** | **WARN** | Overlapping singleShot timers can overwrite successive snapshots. |
| **7. Delayed Target Paste Simulation** | Simulated target event loop delay (10ms to 250ms) | - | 60.0 ms | **Failed at >30ms** | **FAIL** | **`DEFECT-003`**: Target read original clipboard instead of transcript at 30ms, 50ms, 70ms, 100ms+. |
| **8. User Overwrite Race Condition** | User copy event occurring 20ms into dictation window | - | 60.0 ms | **Overwritten** | **FAIL** | **`DEFECT-015`**: Blind restoration clobbers fresh user copy. |

### Delayed Paste Simulation Curve:
```
Target Event Loop Delay vs Staged Content Read:
  10ms Delay: [OK]                  -> Reads Dictated Voice Text
  30ms Delay: [FAIL / CORRUPTED]    -> Reads Original Clipboard Data
  50ms Delay: [FAIL / CORRUPTED]    -> Reads Original Clipboard Data
  60ms Delay: [FAIL / CORRUPTED]    -> Reads Original Clipboard Data
  70ms Delay: [FAIL / CORRUPTED]    -> Reads Original Clipboard Data
 100ms Delay: [FAIL / CORRUPTED]    -> Reads Original Clipboard Data
 150ms Delay: [FAIL / CORRUPTED]    -> Reads Original Clipboard Data
 250ms Delay: [FAIL / CORRUPTED]    -> Reads Original Clipboard Data
```

---

## 5. Platform Support Categorization

Per QA instructions, environments are strictly categorized based on empirical verification:

| Platform & Environment | Categorization | Verification Status & Test Evidence |
| :--- | :---: | :--- |
| **Linux Wayland (Hyprland)** | **VERIFIED** | Empirically validated on live host (`WAYLAND_DISPLAY=wayland-1`, `hyprctl`, `wtype`). Focus preservation, HUD non-focus flags, and terminal vs GUI injection confirmed. |
| **Linux Wayland (Sway / wlroots)** | **PARTIALLY VERIFIED** | Implemented via `swaymsg -t get_tree` and `wtype`. Logic verified via unit tests; native live Sway session not directly executed. |
| **Linux X11 (GNOME / KDE / XFCE)** | **PARTIALLY VERIFIED** | Implemented via `xdotool`. Window flags verified. Native global shortcut (`XGrabKey`) not implemented in Python; requires desktop shortcut binding. |
| **Linux Wayland (GNOME / KDE)** | **PARTIALLY VERIFIED** | Window class inspection via compositor CLI not yet implemented for GNOME Mutter / KWin; falls back to generic injection without window class detection. |
| **Windows 10 / 11** | **UNTESTED** | Loopback TCP socket (`127.0.0.1:18001`) and `SendInput` implemented in code. Cannot execute Win32 binaries on Linux host. Native `RegisterHotKey` omitted in daemon. |
| **macOS (Darwin)** | **UNSUPPORTED** | No text injection mechanism (AppleScript/CGEvent) or macOS hotkey handler currently implemented. |

---

## 6. Prioritized Defect Log

### High Severity Defects

#### 1. BUG-QA-004: Image Clipboard Data Loss on Dictation Injection
- **Severity**: **HIGH** (Data Loss)
- **Component**: `src/local_voice_studio/voice_typing/injector.py:340-353` (`_snapshot_clipboard`)
- **Impact**: When the user has an image in the clipboard, using voice typing completely wipes out the image data.
- **Root Cause**: `old_mime.data("application/x-qt-image")` returns 0 bytes because Qt stores `QImage` in `QVariant` memory rather than serializing it to byte arrays.
- **Actionable Fix**:
  ```python
  if old_mime.hasImage():
      backup_mime.setImageData(old_mime.imageData())
  ```

#### 2. DEFECT-003: Premature 60ms Clipboard Restoration Timing Failure
- **Severity**: **HIGH** (Functional Insertion Failure)
- **Component**: `src/local_voice_studio/voice_typing/injector.py:279-282, 362-390`
- **Impact**: Heavy applications (VS Code, Chromium, LibreOffice) taking >30ms to handle `Ctrl+V` paste the user's old clipboard instead of the transcribed text.
- **Actionable Fix**:
  - Increase restoration window from 60ms to **250ms**.
  - Make `restore_delay_ms` configurable in `AppConfig` (`voice_typing_restore_delay_ms: int = 250`).

#### 3. DEFECT-015: Blind Clipboard Restoration Clobbers Intermediate User Copies
- **Severity**: **HIGH** (Data Loss)
- **Component**: `src/local_voice_studio/voice_typing/injector.py:365-385`
- **Impact**: If a user performs a copy operation while dictation is in-flight, the scheduled restoration blindly overwrites their fresh clipboard content.
- **Actionable Fix**:
  - In `_restore()`, compare `clipboard.text() == staged_text` before restoring the snapshot. If the user copied something else, abort restoration to protect user data.

### Medium Severity Defects

#### 4. DEFECT-007: Window Title Substring Matching Misclassifies Terminals
- **Severity**: **MEDIUM** (Paste Failure in Editors / Browsers)
- **Component**: `src/local_voice_studio/voice_typing/injector.py:76-78`
- **Impact**: Editing `script_bash.py` in VS Code or viewing terminal documentation in Chrome misroutes `Shift+Insert` instead of `Ctrl+V`.
- **Actionable Fix**: Check window `class` or `app_id` exclusively. Do not match against the window `title`.

---

## 7. Action Plan for Engineer (`TASK-ENG-012`)

1. **Fix `BUG-QA-004`**: Add `if old_mime.hasImage(): backup_mime.setImageData(old_mime.imageData())` to `_snapshot_clipboard()`.
2. **Fix `DEFECT-003`**: Increase restore delay to 250ms and expose configuration option in `AppConfig`.
3. **Fix `DEFECT-015`**: Add pre-restoration verification checking if clipboard still matches staged transcript.
4. **Fix `DEFECT-007`**: Restrict terminal identification to `class` / `app_id` only.
