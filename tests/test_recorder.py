"""Unit tests for thread-safe AudioRecorder and audio level metering."""

import time
import numpy as np
import pytest

from local_voice_studio.core.recorder import (
    AudioLevelInfo,
    AudioRecorder,
    AudioRecorderError,
    RecorderState,
)


def test_audio_level_calculation_silence():
    silence = np.zeros(1024, dtype=np.float32)
    level = AudioRecorder.calculate_audio_level(silence)
    assert level.rms == 0.0
    assert level.peak == 0.0
    assert level.dbfs == -100.0
    assert level.normalized == 0.0


def test_audio_level_calculation_full_scale():
    sine = np.sin(np.linspace(0, 2 * np.pi * 10, 1024)).astype(np.float32)
    level = AudioRecorder.calculate_audio_level(sine)
    assert level.peak > 0.9
    assert level.rms > 0.5
    assert level.dbfs > -10.0
    assert level.normalized > 0.7


def test_recorder_initial_state():
    recorder = AudioRecorder(sample_rate=16000, channels=1, backend_preference="virtual")
    assert recorder.state == RecorderState.IDLE
    assert not recorder.is_recording
    assert not recorder.is_paused
    assert recorder.get_elapsed_time() == 0.0


def test_recorder_invalid_transitions():
    recorder = AudioRecorder(backend_preference="virtual")
    with pytest.raises(AudioRecorderError):
        recorder.pause()

    with pytest.raises(AudioRecorderError):
        recorder.resume()

    with pytest.raises(AudioRecorderError):
        recorder.stop()


def test_recorder_recording_cycle_with_virtual_backend():
    levels = []

    def level_cb(info: AudioLevelInfo):
        levels.append(info)

    states = []

    def state_cb(state: RecorderState):
        states.append(state)

    recorder = AudioRecorder(
        sample_rate=16000,
        channels=1,
        chunk_size=512,
        backend_preference="virtual",
        on_level_callback=level_cb,
        on_state_change=state_cb,
    )

    # Start
    recorder.start()
    assert recorder.state == RecorderState.RECORDING
    assert recorder.is_recording
    time.sleep(0.15)

    # Pause
    recorder.pause()
    assert recorder.state == RecorderState.PAUSED
    assert recorder.is_paused
    paused_duration = recorder.get_elapsed_time()
    time.sleep(0.1)
    # Elapsed duration must not increase while paused
    assert abs(recorder.get_elapsed_time() - paused_duration) < 0.05

    # Resume
    recorder.resume()
    assert recorder.state == RecorderState.RECORDING
    time.sleep(0.15)

    # Stop
    audio = recorder.stop()
    assert recorder.state == RecorderState.STOPPED
    assert isinstance(audio, np.ndarray)
    assert len(audio) > 0
    assert audio.ndim == 1  # mono

    meta = recorder.get_metadata()
    assert meta.sample_rate == 16000
    assert meta.channels == 1
    assert meta.duration_seconds > 0.2
    assert meta.total_frames == len(audio)
    assert len(levels) > 0
    assert RecorderState.RECORDING in states
    assert RecorderState.PAUSED in states
    assert RecorderState.STOPPED in states


def test_recorder_reset():
    recorder = AudioRecorder(backend_preference="virtual")
    recorder.start()
    time.sleep(0.1)
    audio = recorder.stop()
    assert len(audio) > 0

    recorder.reset()
    assert recorder.state == RecorderState.IDLE
    assert len(recorder.get_audio_data()) == 0
    assert recorder.get_elapsed_time() == 0.0
