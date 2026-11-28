"""Native OS Global Hotkey Management for Voice Typing.

Provides Win32 RegisterHotKey support via QAbstractNativeEventFilter for Windows,
enabling global activation shortcuts (default: Ctrl+Alt+Space).
"""

from __future__ import annotations

import logging
import platform
from typing import Any, Callable, Optional, Tuple

logger = logging.getLogger(__name__)

# Win32 Constants
WM_HOTKEY = 0x0312
MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000
VK_SPACE = 0x20

try:
    from PySide6.QtCore import QAbstractNativeEventFilter
    HAS_QT = True
except ImportError:
    class QAbstractNativeEventFilter:  # type: ignore[no-redef]
        pass
    HAS_QT = False


class Win32HotkeyFilter(QAbstractNativeEventFilter):
    """Native event filter intercepting WM_HOTKEY events on Windows (DEFECT-010)."""

    HOTKEY_ID = 1001

    def __init__(
        self,
        on_hotkey_callback: Optional[Callable[[], None]] = None,
        hotkey_str: str = "Ctrl+Alt+Space",
    ):
        if HAS_QT and hasattr(super(), "__init__"):
            super().__init__()
        self.on_hotkey_callback = on_hotkey_callback
        self.hotkey_str = hotkey_str
        self._registered = False

    def register(self) -> bool:
        """Register global hotkey via Win32 user32.RegisterHotKey."""
        if platform.system() != "Windows":
            return False

        try:
            import ctypes

            # Parse modifiers and key
            modifiers = MOD_NOREPEAT
            parts = [p.strip().lower() for p in self.hotkey_str.split("+")]
            vk = VK_SPACE

            for p in parts:
                if p in ("ctrl", "control"):
                    modifiers |= MOD_CONTROL
                elif p == "alt":
                    modifiers |= MOD_ALT
                elif p == "shift":
                    modifiers |= MOD_SHIFT
                elif p in ("win", "super", "meta"):
                    modifiers |= MOD_WIN
                elif p == "space":
                    vk = VK_SPACE
                elif len(p) == 1:
                    vk = ord(p.upper())

            user32 = ctypes.windll.user32
            res = user32.RegisterHotKey(None, self.HOTKEY_ID, modifiers, vk)
            if res:
                self._registered = True
                logger.info(
                    "Successfully registered Win32 global hotkey: %s (id=%d)",
                    self.hotkey_str,
                    self.HOTKEY_ID,
                )
                return True
            else:
                err = ctypes.GetLastError()
                logger.warning("Failed to register Win32 global hotkey (error code: %s)", err)
                return False
        except Exception as e:
            logger.error("Exception registering Win32 hotkey: %s", e)
            return False

    def unregister(self) -> None:
        """Unregister global hotkey via Win32 user32.UnregisterHotKey."""
        if platform.system() != "Windows" or not self._registered:
            return

        try:
            import ctypes

            ctypes.windll.user32.UnregisterHotKey(None, self.HOTKEY_ID)
            self._registered = False
            logger.info("Unregistered Win32 global hotkey (id=%d)", self.HOTKEY_ID)
        except Exception as e:
            logger.debug("Error unregistering Win32 hotkey: %s", e)

    def nativeEventFilter(self, event_type: Any, message: Any) -> Tuple[bool, int]:
        """Intercept native Windows MSG structures for WM_HOTKEY events."""
        try:
            from ctypes import wintypes

            if event_type in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
                msg = wintypes.MSG.from_address(int(message))
                if msg.message == WM_HOTKEY and msg.wParam == self.HOTKEY_ID:
                    logger.debug("Win32 WM_HOTKEY triggered (id=%d)", self.HOTKEY_ID)
                    if self.on_hotkey_callback:
                        self.on_hotkey_callback()
                    return True, 0
        except Exception as e:
            logger.debug("Win32 nativeEventFilter error: %s", e)
        return False, 0
