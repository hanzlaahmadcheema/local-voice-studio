"""System Tray Controller and Daemon Context Menu for Voice Typing.

Provides dynamic icon state badges, language/model radio switchers, recent transcript
history with 1-click re-copying, and preferences modal launcher.
"""

from __future__ import annotations

import logging
import webbrowser
from typing import Optional

from local_voice_studio.config.manager import get_settings_manager
from local_voice_studio.gui.qt import (
    QAction,
    QApplication,
    QColor,
    QIcon,
    QPainter,
    QPixmap,
    QWidget,
    Qt,
)
from local_voice_studio.gui.voice_typing_dialog import VoiceTypingPreferencesDialog
from local_voice_studio.voice_typing.service import (
    VoiceTypingService,
    VoiceTypingState,
    get_voice_typing_service,
)

try:
    from PySide6.QtGui import QActionGroup
    from PySide6.QtWidgets import QMenu, QSystemTrayIcon
except ImportError:
    from PyQt6.QtGui import QActionGroup
    from PyQt6.QtWidgets import QMenu, QSystemTrayIcon

logger = logging.getLogger(__name__)


def create_tray_pixmap(color_hex: str) -> QPixmap:
    """Create a crisp 24x24 in-memory circular status icon for the system tray."""
    pixmap = QPixmap(24, 24)
    pixmap.fill(Qt.transparent)

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)

    # Base circle
    painter.setBrush(QColor(color_hex))
    painter.setPen(Qt.NoPen)
    painter.drawEllipse(3, 3, 18, 18)

    # Inner microphone notch / studio dot
    painter.setBrush(QColor("#FFFFFF"))
    painter.drawEllipse(9, 9, 6, 6)

    painter.end()
    return pixmap


class VoiceTypingTray(QSystemTrayIcon):
    """System tray icon and context menu lifecycle manager."""

    def __init__(
        self,
        service: Optional[VoiceTypingService] = None,
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self.service = service or get_voice_typing_service()
        self.settings = get_settings_manager()

        # Cached state icons
        self._icon_idle = QIcon(create_tray_pixmap("#9CA3AF"))
        self._icon_listening = QIcon(create_tray_pixmap("#EF4444"))
        self._icon_transcribing = QIcon(create_tray_pixmap("#3B82F6"))
        self._icon_error = QIcon(create_tray_pixmap("#F43F5E"))

        self.setIcon(self._icon_idle)
        self.setToolTip("Local Voice Studio — Voice Typing (Idle)")

        self._build_context_menu()

        # Connect activation (click on tray icon toggles recording)
        self.activated.connect(self._on_tray_activated)

        # Connect service state changes
        self.service.add_state_listener(self.on_state_changed)

    def _build_context_menu(self) -> None:
        menu = QMenu()

        # 1. Header item
        self.act_header = QAction("Voice Typing: IDLE", menu)
        self.act_header.setEnabled(False)
        menu.addAction(self.act_header)

        menu.addSeparator()

        # 2. Toggle Voice Typing
        hotkey = self.settings.config.voice_typing_hotkey or "Ctrl+Alt+Space"
        self.act_toggle = QAction(f"Toggle Voice Typing ({hotkey})", menu)
        self.act_toggle.triggered.connect(lambda: self.service.toggle())
        menu.addAction(self.act_toggle)

        menu.addSeparator()

        # 3. Language Quick-Select Submenu
        lang_menu = menu.addMenu("Language")
        lang_group = QActionGroup(lang_menu)
        lang_group.setExclusive(True)

        languages = [
            ("Auto-Detect", "auto"),
            ("Urdu (اردو)", "ur"),
            ("English", "en"),
            ("Spanish (Español)", "es"),
            ("French (Français)", "fr"),
            ("German (Deutsch)", "de"),
            ("Arabic (العربية)", "ar"),
        ]
        curr_lang = self.service.language or "auto"
        for label, code in languages:
            act = QAction(label, lang_menu, checkable=True)
            if code == curr_lang or (code == "auto" and not self.service.language):
                act.setChecked(True)
            act.triggered.connect(lambda checked, c=code: self._set_language(c))
            lang_group.addAction(act)
            lang_menu.addAction(act)

        # 4. Model Quick-Select Submenu
        model_menu = menu.addMenu("Model")
        model_group = QActionGroup(model_menu)
        model_group.setExclusive(True)

        models = [
            ("Whisper Large-v3 Turbo (Fast)", "whisper-large-v3-turbo"),
            ("Whisper Small", "whisper-small"),
            ("Whisper Base", "whisper-base"),
            ("Whisper Tiny", "whisper-tiny"),
        ]
        curr_model = self.service.model_key
        for label, key in models:
            act = QAction(label, model_menu, checkable=True)
            if key == curr_model:
                act.setChecked(True)
            act.triggered.connect(lambda checked, m=key: self._set_model(m))
            model_group.addAction(act)
            model_menu.addAction(act)

        # 5. Recent History Submenu
        self.history_menu = menu.addMenu("Recent Transcripts")
        self.history_menu.aboutToShow.connect(self._populate_recent_history)

        menu.addSeparator()

        # 6. Preferences
        act_prefs = QAction("Preferences...", menu)
        act_prefs.triggered.connect(self._open_preferences)
        menu.addAction(act_prefs)

        # 7. Open Web UI
        act_web = QAction("Open Web UI (127.0.0.1:8000)", menu)
        act_web.triggered.connect(lambda: webbrowser.open("http://127.0.0.1:8000"))
        menu.addAction(act_web)

        menu.addSeparator()

        # 8. Quit
        act_quit = QAction("Quit Voice Typing Daemon", menu)
        act_quit.triggered.connect(QApplication.instance().quit)
        menu.addAction(act_quit)

        self.setContextMenu(menu)

    def _set_language(self, code: str) -> None:
        self.service.language = None if code == "auto" else code
        self.settings.update_config({"language": code})
        logger.info("Voice typing language changed to %s", code)

    def _set_model(self, key: str) -> None:
        self.service.model_key = key
        self.settings.update_config({"default_model": key})
        logger.info("Voice typing model changed to %s", key)

    def _populate_recent_history(self) -> None:
        """Dynamically populate the recent history submenu with the last 5 transcripts."""
        self.history_menu.clear()
        history = self.service.get_recent_history()[:5]

        if not history:
            act_empty = QAction("No recent transcripts", self.history_menu)
            act_empty.setEnabled(False)
            self.history_menu.addAction(act_empty)
            return

        for item in history:
            txt = item.get("text", "").replace("\n", " ")
            snippet = (txt[:36] + "...") if len(txt) > 36 else txt
            item_id = item.get("id", "")
            act = QAction(f"📋 {snippet}", self.history_menu)
            act.triggered.connect(lambda checked, i_id=item_id: self._recopy_item(i_id))
            self.history_menu.addAction(act)

    def _recopy_item(self, item_id: str) -> None:
        if self.service.recopy_transcript(item_id):
            self.showMessage("Transcript Re-copied", "Text copied to system clipboard.", QSystemTrayIcon.Information, 1500)

    def _open_preferences(self) -> None:
        dlg = VoiceTypingPreferencesDialog()
        dlg.exec()
        # Refresh hotkey label in toggle action
        hotkey = self.settings.config.voice_typing_hotkey or "Ctrl+Alt+Space"
        self.act_toggle.setText(f"Toggle Voice Typing ({hotkey})")

    def _on_tray_activated(self, reason) -> None:
        # Trigger toggle on single click
        if reason == QSystemTrayIcon.Trigger:
            self.service.toggle()

    def on_state_changed(self, state: VoiceTypingState, message: Optional[str] = None) -> None:
        """Update tray icon badge, tooltip, and header when service state changes."""
        if state == VoiceTypingState.LISTENING:
            self.setIcon(self._icon_listening)
            self.setToolTip("Local Voice Studio — Voice Typing (Listening...)")
            self.act_header.setText("Voice Typing: LISTENING")
        elif state == VoiceTypingState.TRANSCRIBING:
            self.setIcon(self._icon_transcribing)
            self.setToolTip("Local Voice Studio — Voice Typing (Transcribing...)")
            self.act_header.setText("Voice Typing: TRANSCRIBING")
        elif state == VoiceTypingState.ERROR:
            self.setIcon(self._icon_error)
            self.setToolTip(f"Local Voice Studio — Voice Typing (Error: {message})")
            self.act_header.setText(f"Voice Typing: ERROR ({message})")
        else:
            self.setIcon(self._icon_idle)
            self.setToolTip("Local Voice Studio — Voice Typing (Idle)")
            self.act_header.setText("Voice Typing: IDLE")
