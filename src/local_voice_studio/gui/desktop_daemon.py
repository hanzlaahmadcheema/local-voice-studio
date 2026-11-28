"""Desktop Voice Typing Daemon combining System Tray, Floating Overlay, and IPC Server.

Runs as a background desktop process without a main window, keeping QSystemTrayIcon
active, the non-focus overlay ready, and the Unix socket IPC listening for hotkeys.
"""

from __future__ import annotations

import logging
import signal
import sys
from typing import Optional

from local_voice_studio.gui.qt import QApplication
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

    # Graceful exit handling
    def cleanup():
        logger.info("Shutting down desktop voice typing daemon...")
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
