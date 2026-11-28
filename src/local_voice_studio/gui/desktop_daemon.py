"""Desktop Voice Typing Daemon combining System Tray, Floating Overlay, and IPC Server.

Runs as a background desktop process without a main window, keeping QSystemTrayIcon
active, the non-focus overlay ready, and the Unix socket IPC listening for hotkeys.
"""

from __future__ import annotations

import logging
import platform
import signal
import sys
from typing import Optional

from local_voice_studio.config.manager import get_settings_manager
from local_voice_studio.gui.qt import QApplication, QTimer
from local_voice_studio.gui.tray import VoiceTypingTray
from local_voice_studio.gui.voice_typing_overlay import VoiceTypingOverlay
from local_voice_studio.voice_typing.ipc import VoiceTypingIPCServer
from local_voice_studio.voice_typing.service import (
    VoiceTypingService,
    get_voice_typing_service,
)

logger = logging.getLogger(__name__)


def run_desktop_daemon(service: Optional[VoiceTypingService] = None) -> int:
    """Run the native desktop voice typing background application."""
    # Ensure a QApplication exists
    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)

    app.setQuitOnLastWindowClosed(False)
    app.setApplicationName("Local Voice Studio")
    app.setApplicationDisplayName("Local Voice Studio — Voice Typing")

    # Initialize Core Service
    vts = service or get_voice_typing_service()

    # Initialize IPC Socket Server
    ipc_server = VoiceTypingIPCServer(service=vts)
    ipc_server.start()

    # Initialize Floating HUD Overlay & System Tray attached to app instance
    app._overlay = VoiceTypingOverlay(service=vts)
    app._tray = VoiceTypingTray(service=vts)
    app._tray.show()

    # Win32 Global Hotkey registration (DEFECT-010)
    win32_hotkey = None
    if platform.system() == "Windows":
        try:
            from local_voice_studio.voice_typing.hotkey import Win32HotkeyFilter

            cfg = get_settings_manager().config
            hotkey_str = getattr(cfg, "voice_typing_hotkey", "Ctrl+Alt+Space")
            win32_hotkey = Win32HotkeyFilter(on_hotkey_callback=vts.toggle, hotkey_str=hotkey_str)
            if win32_hotkey.register():
                app.installNativeEventFilter(win32_hotkey)
        except Exception as e:
            logger.warning("Failed to install Win32 global hotkey filter: %s", e)

    # Periodic timer to allow Python signal servicing in Qt event loop (DEFECT-011)
    sig_timer = QTimer()
    sig_timer.timeout.connect(lambda: None)
    sig_timer.start(200)

    # Graceful exit handling
    def cleanup():
        logger.info("Shutting down desktop voice typing daemon...")
        if win32_hotkey is not None:
            win32_hotkey.unregister()
        ipc_server.stop()
        vts.cancel()

    app.aboutToQuit.connect(cleanup)

    # Handle OS signals
    signal.signal(signal.SIGINT, lambda *_: QApplication.instance().quit())
    signal.signal(signal.SIGTERM, lambda *_: QApplication.instance().quit())

    logger.info("Voice typing desktop daemon running. Ready for dictation triggers.")
    return app.exec()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    sys.exit(run_desktop_daemon())
