"""Unit tests for Voice Typing GUI components: Overlay, System Tray, Preferences Dialog, and Win32 Hotkey."""

import os
from unittest.mock import MagicMock, patch
import pytest

# Enforce offscreen Qt platform before importing Qt
os.environ["QT_QPA_PLATFORM"] = "offscreen"

from local_voice_studio.gui.qt import QApplication, Qt
from local_voice_studio.gui.tray import VoiceTypingTray
from local_voice_studio.gui.voice_typing_dialog import VoiceTypingPreferencesDialog
from local_voice_studio.gui.voice_typing_overlay import VoiceTypingOverlay
from local_voice_studio.voice_typing.hotkey import Win32HotkeyFilter
from local_voice_studio.voice_typing.service import (
    VoiceTypingService,
    VoiceTypingState,
)


@pytest.fixture(scope="session")
def qapp():
    """Ensure single persistent QApplication instance exists."""
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def test_overlay_critical_window_flags_and_attributes(qapp):
    """Verify VoiceTypingOverlay strictly enforces non-focus stealing window flags."""
    mock_service = MagicMock(spec=VoiceTypingService)
    mock_service.state = VoiceTypingState.IDLE
    mock_service.model_key = "whisper-large-v3-turbo"
    mock_service.language = "auto"

    overlay = VoiceTypingOverlay(service=mock_service)

    flags = overlay.windowFlags()
    # Check flags
    assert flags & Qt.WindowStaysOnTopHint
    assert flags & Qt.FramelessWindowHint
    assert flags & Qt.WindowDoesNotAcceptFocus
    assert flags & Qt.Tool

    # Check attributes
    assert overlay.testAttribute(Qt.WA_ShowWithoutActivating) is True
    assert overlay.testAttribute(Qt.WA_X11DoNotAcceptFocus) is True
    assert overlay.testAttribute(Qt.WA_TranslucentBackground) is True

    # Check base size
    assert overlay.width() == 280
    assert overlay.height() == 44


def test_overlay_state_visual_transitions(qapp):
    """Verify overlay updates primary label, badge, and VU meter across states."""
    mock_service = MagicMock(spec=VoiceTypingService)
    mock_service.state = VoiceTypingState.IDLE
    mock_service.model_key = "whisper-large-v3-turbo"
    mock_service.language = "en"

    overlay = VoiceTypingOverlay(service=mock_service)

    # 1. Listening State
    mock_service.state = VoiceTypingState.LISTENING
    overlay._apply_state(VoiceTypingState.LISTENING)
    assert overlay.vu_meter.isVisible() is True
    assert "Turbo" in overlay.lbl_badge.text()
    assert overlay.height() == 44

    # 2. Transcribing State
    mock_service.state = VoiceTypingState.TRANSCRIBING
    overlay._apply_state(VoiceTypingState.TRANSCRIBING)
    assert overlay.vu_meter.isVisible() is False
    assert "Transcribing" in overlay.lbl_primary.text()

    # 3. Inserted State
    mock_service.state = VoiceTypingState.INSERTED
    overlay._apply_state(VoiceTypingState.INSERTED, "✓ Inserted (340ms)")
    assert "Inserted" in overlay.lbl_primary.text()
    assert "Success" in overlay.lbl_badge.text()

    # 4. Error State
    mock_service.state = VoiceTypingState.ERROR
    overlay._apply_state(VoiceTypingState.ERROR, "Microphone disconnected")
    assert "Microphone disconnected" in overlay.lbl_primary.text()
    assert "Failed" in overlay.lbl_badge.text()


def test_overlay_urdu_height_expansion(qapp):
    """Verify overlay expands from 44px to 52px for Urdu Nastaliq vertical headroom."""
    mock_service = MagicMock(spec=VoiceTypingService)
    mock_service.state = VoiceTypingState.LISTENING
    mock_service.model_key = "whisper-large-v3-turbo"
    mock_service.language = "ur"

    overlay = VoiceTypingOverlay(service=mock_service)
    overlay._apply_state(VoiceTypingState.LISTENING)
    assert overlay.height() == 52


def test_tray_context_menu_structure(qapp):
    """Verify VoiceTypingTray menu hierarchy has all required submenus and actions."""
    mock_service = MagicMock(spec=VoiceTypingService)
    mock_service.state = VoiceTypingState.IDLE
    mock_service.model_key = "whisper-large-v3-turbo"
    mock_service.language = "auto"
    mock_service.get_recent_history.return_value = [
        {"id": "rec-1", "text": "Testing voice typing dictation"}
    ]

    tray = VoiceTypingTray(service=mock_service)
    menu = tray.contextMenu()
    assert menu is not None

    action_texts = [act.text() for act in menu.actions()]
    assert any("Voice Typing: IDLE" in txt for txt in action_texts)
    assert any("Toggle Voice Typing" in txt for txt in action_texts)
    assert any("Language" in txt for txt in action_texts)
    assert any("Model" in txt for txt in action_texts)
    assert any("Recent Transcripts" in txt for txt in action_texts)
    assert any("Preferences..." in txt for txt in action_texts)
    assert any("Open Web UI" in txt for txt in action_texts)
    assert any("Quit Voice Typing Daemon" in txt for txt in action_texts)


def test_preferences_dialog_defaults_and_save(qapp):
    """Verify VoiceTypingPreferencesDialog loads config and updates settings on save."""
    dlg = VoiceTypingPreferencesDialog()
    assert dlg.txt_hotkey.text() != ""
    assert dlg.slider_vad.value() >= 5
    assert dlg.combo_mode.count() >= 2

    # Change a preference and save
    dlg.slider_vad.setValue(18)  # 1.8s
    dlg.chk_vad_enabled.setChecked(True)

    with patch.object(dlg.settings, "update_config") as mock_update:
        dlg._save_preferences()
        mock_update.assert_called_once()
        saved = mock_update.call_args[0][0]
        assert saved["voice_typing_vad_timeout"] == 1.8
        assert saved["voice_typing_vad_enabled"] is True


def test_win32_hotkey_filter_registration():
    """Verify DEFECT-010 fix: Win32HotkeyFilter parses modifiers and invokes user32.RegisterHotKey."""
    cb = MagicMock()
    filter_obj = Win32HotkeyFilter(on_hotkey_callback=cb, hotkey_str="Ctrl+Alt+Space")

    with patch("platform.system", return_value="Windows"), \
         patch("ctypes.windll", create=True) as mock_windll:

        mock_user32 = MagicMock()
        mock_windll.user32 = mock_user32
        mock_user32.RegisterHotKey.return_value = 1

        registered = filter_obj.register()
        assert registered is True
        assert filter_obj._registered is True
        mock_user32.RegisterHotKey.assert_called_once()

        # Test unregister
        filter_obj.unregister()
        assert filter_obj._registered is False
        mock_user32.UnregisterHotKey.assert_called_once()
