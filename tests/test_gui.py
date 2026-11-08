"""Unit tests for PySide6 GUI components in headless offscreen mode."""

import os
import pytest

# Enforce offscreen Qt platform before importing Qt
os.environ["QT_QPA_PLATFORM"] = "offscreen"

from local_voice_studio.gui.main_window import AppState, MainWindow
from local_voice_studio.gui.qt import QApplication
from local_voice_studio.gui.widgets.batch_dialog import BatchQueueDialog
from local_voice_studio.gui.widgets.transcript_editor import TranscriptEditorWidget
from local_voice_studio.gui.widgets.vu_meter import AudioVUMeter
from local_voice_studio.models.base import TranscriptionResult, TranscriptionSegment, WordTiming


@pytest.fixture(scope="session")
def qapp():
    """Ensure single persistent QApplication instance exists."""
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def test_vu_meter_ballistics(qapp):
    meter = AudioVUMeter()
    meter.set_level(0.85, -5.0, 0.95)
    assert meter._target_level == 0.85
    assert meter._dbfs == -5.0
    assert meter._peak_level == 0.95

    # Simulate animation ticks
    for _ in range(5):
        meter._on_animation_tick()
    assert meter._rms_level > 0.0

    meter.reset()
    assert meter._rms_level == 0.0


def test_transcript_editor_rtl_and_timestamps(qapp):
    editor = TranscriptEditorWidget()

    res_ur = TranscriptionResult(
        text="یہ ایک ٹیسٹ ہے۔",
        segments=[
            TranscriptionSegment(
                id=1,
                start=0.0,
                end=1.2,
                text="یہ ایک ٹیسٹ ہے۔",
                words=[WordTiming("یہ", 0.0, 0.4)],
            )
        ],
        language="ur",
        duration=1.2,
        processing_time=0.1,
        real_time_factor=0.08,
        model_name="whisper-large-v3-turbo",
        device="cpu",
    )

    editor.set_transcription_result(res_ur)
    assert editor.rtl_checkbox.isChecked()
    assert "یہ ایک ٹیسٹ ہے۔" in editor.get_current_text()

    # Toggle timestamps off
    editor.ts_checkbox.setChecked(False)
    assert "-->" not in editor.get_current_text()


def test_main_window_state_machine(qapp):
    win = MainWindow()
    assert win._app_state == AppState.IDLE_EMPTY
    assert win.record_btn.isEnabled()
    assert not win.pause_btn.isEnabled()

    win._apply_state(AppState.RECORDING_ACTIVE)
    assert win.pause_btn.isEnabled()
    assert win.stop_btn.isEnabled()

    win._apply_state(AppState.AUDIO_REVIEW_READY)
    assert win.transcribe_btn.isEnabled()

    win._apply_state(AppState.TRANSCRIPT_VIEW_EDIT)
    assert win.save_wav_btn.isEnabled()
    assert win.exp_txt_btn.isEnabled()


def test_batch_dialog_creation(qapp):
    dialog = BatchQueueDialog()
    assert dialog.windowTitle().startswith("Batch")
    assert dialog.table.columnCount() == 3


def test_main_window_offline_toggle(qapp):
    win = MainWindow()
    # Should default to False so first-time users can download models
    assert not win.offline_toggle.isChecked()
    assert "Online Download Allowed" in win.airgap_badge.text()

    win.offline_toggle.setChecked(True)
    assert win.offline_toggle.isChecked()
    assert "100% Offline" in win.airgap_badge.text()

