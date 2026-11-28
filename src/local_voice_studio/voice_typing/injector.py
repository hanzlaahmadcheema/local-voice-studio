"""Universal Zero-Data-Loss Text Injector for Voice Typing.

Preserves pre-existing clipboard contents across all MIME formats, stages
transcription text, synthesizes appropriate paste keystrokes across GUI and terminal
windows, and restores the original clipboard state after a safe consumption window.
"""

from __future__ import annotations

import logging
import os
import platform
import shutil
import subprocess
import threading
import time
from typing import Any, List, Optional

logger = logging.getLogger(__name__)

TERMINAL_IDENTIFIERS = {
    "kitty",
    "alacritty",
    "konsole",
    "gnome-terminal",
    "xterm",
    "foot",
    "wezterm",
    "wezterm-gui",
    "terminator",
    "urxvt",
    "rxvt",
    "st",
    "tilix",
    "hyper",
    "windowsterminal",
    "cmd.exe",
    "powershell.exe",
    "bash",
    "zsh",
    "fish",
    "ghostty",
    "kgx",
    "rio",
    "contour",
    "warp",
    "tabby",
}


class TextInjector:
    """Zero-data-loss text injection engine supporting Linux (Wayland/X11) and Windows."""

    def __init__(
        self,
        insertion_mode: str = "auto_insert",
        restore_clipboard: bool = True,
        restore_delay_ms: int = 250,
    ):
        self.insertion_mode = insertion_mode
        self.restore_clipboard = restore_clipboard
        self.restore_delay_ms = restore_delay_ms
        self._last_injected_text: Optional[str] = None
        self._last_pre_snapshot: Optional[Any] = None

    def is_terminal_window(self) -> bool:
        """Detect whether the current foreground/active window is a terminal emulator."""
        system = platform.system()
        if system == "Linux":
            # 1. Wayland Hyprland
            if os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"):
                try:
                    out = subprocess.check_output(
                        ["hyprctl", "activewindow", "-j"],
                        text=True,
                        stderr=subprocess.DEVNULL,
                        timeout=0.15,
                    )
                    import json

                    data = json.loads(out)
                    cls_name = str(data.get("class", "")).lower()
                    for term in TERMINAL_IDENTIFIERS:
                        if term in cls_name:
                            return True
                    return False
                except Exception as e:
                    logger.debug("Hyprland active window check failed: %s", e)

            # 2. Wayland Sway
            if os.environ.get("SWAYSOCK"):
                try:
                    out = subprocess.check_output(
                        ["swaymsg", "-t", "get_tree"],
                        text=True,
                        stderr=subprocess.DEVNULL,
                        timeout=0.2,
                    )
                    import json

                    def search_focused(node: dict) -> Optional[dict]:
                        if node.get("focused"):
                            return node
                        for child in node.get("nodes", []) + node.get("floating_nodes", []):
                            res = search_focused(child)
                            if res:
                                return res
                        return None

                    tree = json.loads(out)
                    focused = search_focused(tree)
                    if focused:
                        app_id = str(focused.get("app_id", "")).lower()
                        for term in TERMINAL_IDENTIFIERS:
                            if term in app_id:
                                return True
                    return False
                except Exception as e:
                    logger.debug("Sway active window check failed: %s", e)

            # 3. Linux X11 (xdotool)
            if shutil.which("xdotool"):
                try:
                    out = subprocess.check_output(
                        ["xdotool", "getactivewindow", "getwindowclassname"],
                        text=True,
                        stderr=subprocess.DEVNULL,
                        timeout=0.15,
                    ).strip().lower()
                    for term in TERMINAL_IDENTIFIERS:
                        if term in out:
                            return True
                except Exception as e:
                    logger.debug("xdotool window check failed: %s", e)

        elif system == "Windows":
            try:
                import ctypes

                hwnd = ctypes.windll.user32.GetForegroundWindow()
                if hwnd:
                    buf = ctypes.create_unicode_buffer(256)
                    ctypes.windll.user32.GetClassNameW(hwnd, buf, 256)
                    cls_name = buf.value.lower()
                    for term in TERMINAL_IDENTIFIERS:
                        if term in cls_name:
                            return True
            except Exception as e:
                logger.debug("Windows window class check failed: %s", e)

        return False

    def synthesize_paste_keystroke(self, is_terminal: bool = False) -> bool:
        """Synthesize a paste key combination based on active window type and display server.

        Returns True if a synthetic keystroke was successfully dispatched, False otherwise.
        """
        system = platform.system()

        if system == "Linux":
            # Determine target key sequence
            # For terminals: Shift+Insert (or Ctrl+Shift+V)
            # For standard GUI: Ctrl+V (or Shift+Insert)
            if shutil.which("wtype"):
                try:
                    if is_terminal:
                        subprocess.run(["wtype", "-M", "shift", "-k", "Insert", "-m", "shift"], check=True, timeout=0.2)
                    else:
                        subprocess.run(["wtype", "-M", "ctrl", "-k", "v", "-m", "ctrl"], check=True, timeout=0.2)
                    return True
                except Exception as e:
                    logger.debug("wtype dispatch failed: %s", e)

            if shutil.which("ydotool"):
                try:
                    # ydotool key keycodes: LeftCtrl=29, v=47, LeftShift=42, Insert=110
                    if is_terminal:
                        subprocess.run(["ydotool", "key", "42:1", "110:1", "110:0", "42:0"], check=True, timeout=0.2)
                    else:
                        subprocess.run(["ydotool", "key", "29:1", "47:1", "47:0", "29:0"], check=True, timeout=0.2)
                    return True
                except Exception as e:
                    logger.debug("ydotool dispatch failed: %s", e)

            if shutil.which("xdotool"):
                try:
                    combo = "shift+Insert" if is_terminal else "ctrl+v"
                    subprocess.run(["xdotool", "key", "--clearmodifiers", combo], check=True, timeout=0.2)
                    return True
                except Exception as e:
                    logger.debug("xdotool dispatch failed: %s", e)

            # Native wl-paste / xclip doesn't synthesize keypresses, rely on clipboard copy fallback
            return False

        elif system == "Windows":
            try:
                import ctypes
                from ctypes import wintypes

                # Win32 SendInput for Ctrl+V or Shift+Insert
                VK_CONTROL = 0x11
                VK_SHIFT = 0x10
                VK_INSERT = 0x2D
                VK_V = 0x56
                KEYEVENTF_KEYUP = 0x0002

                class KEYBDINPUT(ctypes.Structure):
                    _fields_ = [
                        ("wVk", wintypes.WORD),
                        ("wScan", wintypes.WORD),
                        ("dwFlags", wintypes.DWORD),
                        ("time", wintypes.DWORD),
                        ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong)),
                    ]

                class INPUT(ctypes.Structure):
                    class _INPUT(ctypes.Union):
                        _fields_ = [("ki", KEYBDINPUT)]

                    _anonymous_ = ("_input",)
                    _fields_ = [("type", wintypes.DWORD), ("_input", _INPUT)]

                def make_key_input(vk: int, flags: int = 0) -> INPUT:
                    inp = INPUT()
                    inp.type = 1  # INPUT_KEYBOARD
                    inp.ki.wVk = vk
                    inp.ki.wScan = 0
                    inp.ki.dwFlags = flags
                    inp.ki.time = 0
                    inp.ki.dwExtraInfo = None
                    return inp

                if is_terminal:
                    inputs = [
                        make_key_input(VK_SHIFT, 0),
                        make_key_input(VK_INSERT, 0),
                        make_key_input(VK_INSERT, KEYEVENTF_KEYUP),
                        make_key_input(VK_SHIFT, KEYEVENTF_KEYUP),
                    ]
                else:
                    inputs = [
                        make_key_input(VK_CONTROL, 0),
                        make_key_input(VK_V, 0),
                        make_key_input(VK_V, KEYEVENTF_KEYUP),
                        make_key_input(VK_CONTROL, KEYEVENTF_KEYUP),
                    ]

                arr = (INPUT * len(inputs))(*inputs)
                ctypes.windll.user32.SendInput(len(inputs), arr, ctypes.sizeof(INPUT))
                return True
            except Exception as e:
                logger.debug("Windows SendInput failed: %s", e)
                return False

        return False

    def inject(self, text: str) -> dict[str, Any]:
        """Inject transcribed text with zero clipboard loss.

        Returns a dictionary with result metadata:
            {"status": "inserted" | "copied_to_clipboard" | "error", "terminal": bool, "text": str}
        """
        clean_text = text.strip()
        if not clean_text:
            return {"status": "error", "reason": "empty_text", "text": ""}

        self._last_injected_text = clean_text
        is_terminal = self.is_terminal_window()

        # If user explicitly requested clipboard-only mode
        if self.insertion_mode == "clipboard_only":
            self._set_clipboard_text(clean_text)
            return {"status": "copied_to_clipboard", "terminal": is_terminal, "text": clean_text}

        # Universal Zero-Data-Loss Clipboard Flow
        snapshot = self._snapshot_clipboard()
        self._last_pre_snapshot = snapshot
        self._set_clipboard_text(clean_text)

        # Small pause before paste dispatch to ensure clipboard sync
        time.sleep(0.01)

        pasted = self.synthesize_paste_keystroke(is_terminal=is_terminal)

        if pasted and self.restore_clipboard and snapshot is not None:
            # Asynchronously restore previous clipboard content after consumer window
            self._schedule_clipboard_restore(snapshot, staged_text=clean_text, delay_ms=self.restore_delay_ms)
            return {"status": "inserted", "terminal": is_terminal, "text": clean_text}
        elif pasted:
            return {"status": "inserted", "terminal": is_terminal, "text": clean_text}
        else:
            # Fallback mode: Keystroke synthesis failed; leave text in clipboard so user can press Ctrl+V
            # DEFECT-014: pre-snapshot remains stored in self._last_pre_snapshot for user retrieval
            logger.info("Direct paste synthesis unavailable; falling back to clipboard copy")
            return {"status": "copied_to_clipboard", "terminal": is_terminal, "text": clean_text}

    def _get_qt_clipboard(self) -> Optional[Any]:
        """Obtain QClipboard instance if PySide6/Qt is running."""
        try:
            from PySide6.QtGui import QGuiApplication

            app = QGuiApplication.instance()
            if app:
                return app.clipboard()
        except Exception:
            pass
        return None

    def _snapshot_clipboard(self) -> Optional[Any]:
        """Create a deep snapshot of current clipboard data across all MIME types.
        
        Fixes BUG-QA-004 by explicitly preserving image variants, HTML, URLs, and text.
        """
        clipboard = self._get_qt_clipboard()
        if clipboard:
            try:
                from PySide6.QtCore import QByteArray, QMimeData

                old_mime = clipboard.mimeData()
                if not old_mime:
                    return None

                backup_mime = QMimeData()
                # BUG-QA-004: Explicitly preserve rich MIME data stored in QVariant
                if old_mime.hasImage():
                    backup_mime.setImageData(old_mime.imageData())
                if old_mime.hasHtml():
                    backup_mime.setHtml(old_mime.html())
                if old_mime.hasUrls():
                    backup_mime.setUrls(old_mime.urls())
                if old_mime.hasText():
                    backup_mime.setText(old_mime.text())

                formats: List[str] = old_mime.formats()
                for fmt in formats:
                    if fmt in ("text/plain", "text/html", "text/uri-list", "application/x-qt-image") or fmt.startswith("image/"):
                        continue
                    data: QByteArray = old_mime.data(fmt)
                    backup_mime.setData(fmt, QByteArray(data))
                return backup_mime
            except Exception as e:
                logger.debug("Qt clipboard snapshot exception: %s", e)

        # Fallback for non-Qt or text-only environments
        try:
            if shutil.which("wl-paste"):
                return subprocess.check_output(["wl-paste"], timeout=0.1, stderr=subprocess.DEVNULL).decode("utf-8", errors="ignore")
            elif shutil.which("xclip"):
                return subprocess.check_output(["xclip", "-o", "-selection", "clipboard"], timeout=0.1, stderr=subprocess.DEVNULL).decode("utf-8", errors="ignore")
        except Exception:
            pass
        return None

    def _set_clipboard_text(self, text: str) -> None:
        """Stage new text into the system clipboard."""
        clipboard = self._get_qt_clipboard()
        if clipboard:
            try:
                from PySide6.QtCore import QMimeData

                mime = QMimeData()
                mime.setText(text)
                clipboard.setMimeData(mime)
                return
            except Exception as e:
                logger.debug("Qt clipboard set error: %s", e)

        # Fallback system CLI
        if shutil.which("wl-copy"):
            try:
                proc = subprocess.Popen(["wl-copy"], stdin=subprocess.PIPE)
                proc.communicate(input=text.encode("utf-8"), timeout=0.2)
                return
            except Exception:
                pass
        if shutil.which("xclip"):
            try:
                proc = subprocess.Popen(["xclip", "-selection", "clipboard"], stdin=subprocess.PIPE)
                proc.communicate(input=text.encode("utf-8"), timeout=0.2)
                return
            except Exception:
                pass

    def _schedule_clipboard_restore(self, snapshot: Any, staged_text: str = "", delay_ms: int = 250) -> None:
        """Restore previous clipboard state after consumer window elapsed.
        
        Fixes DEFECT-003 (250ms default delay), DEFECT-015 (collision guard), and DEFECT-004 (thread safety).
        """
        clipboard = self._get_qt_clipboard()

        def _restore():
            if clipboard:
                try:
                    from PySide6.QtCore import QMimeData

                    # DEFECT-015: Collision guard - abort if user copied other text in the interim
                    if staged_text:
                        curr_text = clipboard.text()
                        if curr_text != staged_text:
                            logger.debug("Clipboard content changed during restore window; aborting restore")
                            return

                    if isinstance(snapshot, QMimeData):
                        clipboard.setMimeData(snapshot)
                        logger.debug("Qt clipboard restored successfully (%d ms)", delay_ms)
                        return
                except Exception as e:
                    logger.debug("Qt clipboard restoration failed: %s", e)

            # Fallback text restore
            if isinstance(snapshot, str):
                if staged_text:
                    try:
                        if shutil.which("wl-paste"):
                            curr = subprocess.check_output(["wl-paste"], timeout=0.1, stderr=subprocess.DEVNULL).decode("utf-8", errors="ignore")
                            if curr != staged_text:
                                logger.debug("Fallback clipboard changed; aborting restore")
                                return
                        elif shutil.which("xclip"):
                            curr = subprocess.check_output(["xclip", "-o", "-selection", "clipboard"], timeout=0.1, stderr=subprocess.DEVNULL).decode("utf-8", errors="ignore")
                            if curr != staged_text:
                                logger.debug("Fallback clipboard changed; aborting restore")
                                return
                    except Exception:
                        pass
                self._set_clipboard_text(snapshot)

        # DEFECT-004: Ensure timer callback dispatches on Qt GUI event loop if available
        try:
            from PySide6.QtCore import QTimer
            from PySide6.QtGui import QGuiApplication

            app = QGuiApplication.instance()
            if app:
                QTimer.singleShot(delay_ms, _restore)
            else:
                timer = threading.Timer(delay_ms / 1000.0, _restore)
                timer.daemon = True
                timer.start()
        except Exception:
            timer = threading.Timer(delay_ms / 1000.0, _restore)
            timer.daemon = True
            timer.start()
