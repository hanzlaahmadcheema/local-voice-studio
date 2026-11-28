"""Unit tests for TextInjector, Clipboard Preservation Protocol, and Terminal Routing."""

from unittest.mock import MagicMock, patch

from local_voice_studio.voice_typing.injector import (
    TERMINAL_IDENTIFIERS,
    TextInjector,
)


def test_terminal_identifier_coverage():
    """Verify common Linux and Windows terminal emulators are in detection set, including modern terminals."""
    assert "kitty" in TERMINAL_IDENTIFIERS
    assert "alacritty" in TERMINAL_IDENTIFIERS
    assert "konsole" in TERMINAL_IDENTIFIERS
    assert "gnome-terminal" in TERMINAL_IDENTIFIERS
    assert "xterm" in TERMINAL_IDENTIFIERS
    assert "foot" in TERMINAL_IDENTIFIERS
    assert "wezterm" in TERMINAL_IDENTIFIERS
    assert "wezterm-gui" in TERMINAL_IDENTIFIERS
    assert "ghostty" in TERMINAL_IDENTIFIERS
    assert "kgx" in TERMINAL_IDENTIFIERS
    assert "cmd.exe" in TERMINAL_IDENTIFIERS


def test_is_terminal_window_hyprland():
    """Verify terminal detection using Hyprland active window JSON output."""
    injector = TextInjector()
    with patch("platform.system", return_value="Linux"), \
         patch.dict("os.environ", {"HYPRLAND_INSTANCE_SIGNATURE": "dummy"}), \
         patch("subprocess.check_output") as mock_sub:

        # Case 1: Active window is kitty
        mock_sub.return_value = '{"class": "kitty", "title": "bash"}'
        assert injector.is_terminal_window() is True

        # Case 2: Active window is firefox
        mock_sub.return_value = '{"class": "firefox", "title": "Mozilla Firefox"}'
        assert injector.is_terminal_window() is False


def test_is_terminal_window_ignores_title_false_positives():
    """Verify DEFECT-007 fix: window titles containing terminal names do NOT trigger terminal mode."""
    injector = TextInjector()
    with patch("platform.system", return_value="Linux"), \
         patch.dict("os.environ", {"HYPRLAND_INSTANCE_SIGNATURE": "dummy"}), \
         patch("subprocess.check_output") as mock_sub:

        # Browser viewing a bash tutorial
        mock_sub.return_value = '{"class": "google-chrome", "title": "Advanced Bash Scripting Guide"}'
        assert injector.is_terminal_window() is False

        # VS Code editing a kitty configuration file
        mock_sub.return_value = '{"class": "code", "title": "kitty.conf - LocalVoiceStudio"}'
        assert injector.is_terminal_window() is False


def test_synthesize_paste_keystroke_wtype():
    """Verify wtype sends Shift+Insert for terminal and Ctrl+v for GUI."""
    injector = TextInjector()
    with patch("platform.system", return_value="Linux"), \
         patch("shutil.which", side_effect=lambda cmd: "/usr/bin/wtype" if cmd == "wtype" else None), \
         patch("subprocess.run") as mock_run:

        # Terminal: Shift+Insert
        res_term = injector.synthesize_paste_keystroke(is_terminal=True)
        assert res_term is True
        args = mock_run.call_args[0][0]
        assert "shift" in args
        assert "Insert" in args

        # GUI: Ctrl+v
        res_gui = injector.synthesize_paste_keystroke(is_terminal=False)
        assert res_gui is True
        args_gui = mock_run.call_args[0][0]
        assert "ctrl" in args_gui
        assert "v" in args_gui


def test_inject_clipboard_only_mode():
    """Verify clipboard_only mode copies text and returns copied_to_clipboard without synthetic paste."""
    injector = TextInjector(insertion_mode="clipboard_only")
    with patch.object(injector, "_set_clipboard_text") as mock_set, \
         patch.object(injector, "synthesize_paste_keystroke") as mock_paste:

        res = injector.inject("Quick brown fox")
        assert res["status"] == "copied_to_clipboard"
        assert res["text"] == "Quick brown fox"
        mock_set.assert_called_with("Quick brown fox")
        mock_paste.assert_not_called()


def test_inject_auto_insert_flow():
    """Verify auto_insert snapshots clipboard, stages text, synthesizes paste, and restores with 250ms delay."""
    injector = TextInjector(insertion_mode="auto_insert", restore_clipboard=True, restore_delay_ms=250)
    with patch.object(injector, "_snapshot_clipboard", return_value="original text") as mock_snap, \
         patch.object(injector, "_set_clipboard_text") as mock_set, \
         patch.object(injector, "synthesize_paste_keystroke", return_value=True) as mock_paste, \
         patch.object(injector, "_schedule_clipboard_restore") as mock_restore:

        res = injector.inject("Transcribed speech")
        assert res["status"] == "inserted"
        assert res["text"] == "Transcribed speech"
        mock_snap.assert_called_once()
        mock_set.assert_called_with("Transcribed speech")
        mock_paste.assert_called_once()
        mock_restore.assert_called_once_with("original text", staged_text="Transcribed speech", delay_ms=250)


def test_inject_fallback_when_paste_unavailable():
    """Verify fallback to copied_to_clipboard when keystroke synthesis returns False."""
    injector = TextInjector(insertion_mode="auto_insert")
    with patch.object(injector, "_snapshot_clipboard", return_value=None), \
         patch.object(injector, "_set_clipboard_text") as mock_set, \
         patch.object(injector, "synthesize_paste_keystroke", return_value=False):

        res = injector.inject("Fallback speech")
        assert res["status"] == "copied_to_clipboard"
        mock_set.assert_called_with("Fallback speech")


def test_snapshot_clipboard_image_preservation():
    """Verify BUG-QA-004 fix: Rich MIME image variants are preserved via setImageData."""
    injector = TextInjector()

    mock_old_mime = MagicMock()
    mock_old_mime.hasImage.return_value = True
    mock_old_mime.imageData.return_value = "dummy_image_data"
    mock_old_mime.hasHtml.return_value = False
    mock_old_mime.hasUrls.return_value = False
    mock_old_mime.hasText.return_value = False
    mock_old_mime.formats.return_value = ["application/x-qt-image"]

    mock_clipboard = MagicMock()
    mock_clipboard.mimeData.return_value = mock_old_mime

    with patch.object(injector, "_get_qt_clipboard", return_value=mock_clipboard):
        snapshot = injector._snapshot_clipboard()
        assert snapshot is not None
        # Verify setImageData was called with dummy_image_data
        assert snapshot.imageData() == "dummy_image_data"


def test_schedule_clipboard_restore_collision_guard():
    """Verify DEFECT-015 fix: Clipboard restoration is aborted if user copied new content."""
    injector = TextInjector()
    mock_clipboard = MagicMock()

    # User changed clipboard to new content during dictation
    mock_clipboard.text.return_value = "User freshly copied password"

    with patch.object(injector, "_get_qt_clipboard", return_value=mock_clipboard), \
         patch("PySide6.QtCore.QTimer.singleShot") as mock_single_shot:

        mock_snapshot = MagicMock()
        injector._schedule_clipboard_restore(mock_snapshot, staged_text="Transcribed speech", delay_ms=250)

        # Trigger timer callback directly
        assert mock_single_shot.call_count == 1
        restore_cb = mock_single_shot.call_args[0][1]
        restore_cb()

        # setMimeData must NOT be called because clipboard diverged
        mock_clipboard.setMimeData.assert_not_called()


def test_schedule_clipboard_restore_success():
    """Verify DEFECT-015: When clipboard text matches staged text, snapshot is restored."""
    from PySide6.QtCore import QMimeData

    injector = TextInjector()
    mock_clipboard = MagicMock()
    mock_clipboard.text.return_value = "Transcribed speech"

    mock_snapshot = QMimeData()

    with patch.object(injector, "_get_qt_clipboard", return_value=mock_clipboard), \
         patch("PySide6.QtCore.QTimer.singleShot") as mock_single_shot:

        injector._schedule_clipboard_restore(mock_snapshot, staged_text="Transcribed speech", delay_ms=250)
        assert mock_single_shot.call_count == 1
        restore_cb = mock_single_shot.call_args[0][1]
        restore_cb()

        mock_clipboard.setMimeData.assert_called_once_with(mock_snapshot)
