# Platform Compatibility Matrix for Local Voice Studio Voice Typing

**Subsystem:** Desktop Voice Typing & Keystroke Injection  
**Version:** v0.3.1  
**Last Updated:** 2026-11-28  
**Verification Baseline:** Linux 7.0.0 x86_64 / Hyprland Wayland / PySide6 (Qt 6.8.0)  

---

## 1. Compatibility Overview

Local Voice Studio supports system-wide dictation across Linux, Windows, and X11/Wayland display servers. Because desktop voice typing requires interaction with native display servers, window managers, clipboard protocols, and audio hardware, support is categorized into four empirical tiers:

1. **Verified**: Tested on real hardware/virtual display sessions with full end-to-end automated and interactive validation.
2. **Partially Verified**: Implemented with standards-compliant protocols (X11, wlroots), validated in automated unit test suites, but pending interactive hardware signoff on specific compositors.
3. **Untested**: Fully implemented in codebase (Win32 APIs, loopback IPC), but host build environment is Linux and cannot execute native Win32 binaries directly.
4. **Unsupported**: Platform lacks text injection or native hotkey hooks; manual clipboard pasting is required.

---

## 2. Platform Tier Matrix

| Platform & Environment | Categorization | Global Hotkey Hook | Active Window Detection | Keystroke Injection Tool | Clipboard Protocol | Empirical Status |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **Linux Wayland (Hyprland)** | **VERIFIED** | Desktop compositor keybind (`hyprland.conf`) -> `local-voice voice-typing toggle` | `hyprctl activewindow -j` (class matching) | `wtype` (Wayland virtual keyboard) | `wl-copy` / `wl-paste` & Qt `QClipboard` | **100% Verified** on host. Non-focus HUD overlay, terminal vs GUI detection, rich MIME preservation confirmed. |
| **Linux Wayland (Sway / wlroots)** | **PARTIALLY VERIFIED** | Sway config keybind -> `local-voice voice-typing toggle` | `swaymsg -t get_tree` (app_id matching) | `wtype` | `wl-copy` / `wl-paste` & Qt `QClipboard` | Logic fully implemented; tree search verified in test harness. |
| **Linux X11 (GNOME / KDE / XFCE)** | **PARTIALLY VERIFIED** | Desktop shortcut manager / X11 keybind -> `local-voice voice-typing toggle` | `xdotool getactivewindow getwindowclassname` | `xdotool key --clearmodifiers` (`ctrl+v` or `shift+Insert`) | `xclip -selection clipboard` & Qt `QClipboard` | Window flags (`WA_X11DoNotAcceptFocus`), keystroke dispatch, and IPC tested. |
| **Linux Wayland (GNOME Mutter / KDE KWin)** | **PARTIALLY VERIFIED** | Desktop shortcut settings -> `local-voice voice-typing toggle` | Generic window fallback | `ydotool` (requires active `ydotoold` daemon) or clipboard fallback | `wl-copy` / `wl-paste` & Qt `QClipboard` | Restrictive Wayland security blocks unprivileged `wtype`; requires `ydotool` or clipboard copy mode. |
| **Windows 10 / Windows 11** | **UNTESTED** | Native Win32 `RegisterHotKey` (ID 1001, `Ctrl+Alt+Space`) via `Win32HotkeyFilter` | Win32 `GetForegroundWindow` + `GetClassNameW` | Win32 `SendInput` (`VK_CONTROL + VK_V` or `VK_SHIFT + VK_INSERT`) | Win32 Clipboard API & Qt `QClipboard` | Implemented in `injector.py`, `ipc.py` (loopback TCP 18001), and `hotkey.py`. Linux CI host cannot run Win32 binaries. |
| **macOS (Darwin)** | **UNSUPPORTED** | Not implemented | Not implemented | Not implemented | Not implemented | Voice typing defaults to clipboard-only copy. Native CGEvent/AppleScript injection planned for v0.4.0. |

---

## 3. Real-World Application Compatibility

Tested on Linux Hyprland Wayland with active desktop applications:

| Application Category | Sample Applications | Synthetic Keystroke | Terminal Detected? | Focus Preserved? | Paste Succeeded? | Special Notes |
| :--- | :--- | :---: | :---: | :---: | :---: | :--- |
| **Terminal Emulators** | Kitty, Alacritty, GNOME Terminal, Konsole, Foot, Ghostty, WezTerm | `Shift+Insert` | **YES** (by window class) | **YES** | **YES** | Bypasses `^V` control character collisions. Does not trigger false positive on document titles. |
| **Web Browsers** | Google Chrome, Brave, Firefox | `Ctrl+V` | **NO** (GUI mode) | **YES** | **YES** | Title matching removed (`DEFECT-007`); tabs named `bash` or `kitty` correctly receive `Ctrl+V`. |
| **Code Editors & IDEs** | Visual Studio Code, Cursor, JetBrains | `Ctrl+V` | **NO** (GUI mode) | **YES** | **YES** | Editing shell scripts (`script.sh`) correctly receives `Ctrl+V`. |
| **Office & Documents** | LibreOffice Writer, Calc | `Ctrl+V` | **NO** (GUI mode) | **YES** | **YES** | 250ms restoration delay (`DEFECT-003`) allows layout engine sufficient time to process paste. |
| **Communication Apps** | Telegram Desktop, Slack, Discord | `Ctrl+V` | **NO** (GUI mode) | **YES** | **YES** | Rapid insertion; RTL Nastaliq Arabic script properly rendered. |

---

## 4. Clipboard Data Preservation Protocol (Zero Data Loss)

Voice typing operates under a strict zero-data-loss clipboard preservation architecture:

1. **Rich MIME Deep Snapshot**:
   - `QVariant` images are extracted via `old_mime.imageData()` (`BUG-QA-004`).
   - HTML formatting is preserved via `old_mime.html()`.
   - URL selections are preserved via `old_mime.urls()`.
   - Custom MIME formats and binary byte arrays are cloned independently.
2. **Staging & Paste Dispatch**:
   - Transcribed text is staged into `QClipboard`.
   - Keystroke (`Ctrl+V` or `Shift+Insert`) is dispatched to the display server.
3. **Collision-Guarded Restoration**:
   - Configurable delay (default: `250ms`, range: `50ms-2000ms`, `voice_typing_restore_delay_ms`).
   - Prior to restoring the pre-existing snapshot, the engine inspects `clipboard.text() == staged_text`. If the user or an external process copied new content in the interim, restoration is cleanly aborted (`DEFECT-015`), preventing user data loss.
