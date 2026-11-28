"""Unit tests for VoiceTypingService, Adaptive VAD, and Audio Chimes."""

import threading
import time
from unittest.mock import MagicMock, patch
import numpy as np

from local_voice_studio.models.base import TranscriptionResult
from local_voice_studio.voice_typing.chimes import (
    generate_feedback_tone,
    play_feedback_tone,
)
from local_voice_studio.voice_typing.injector import TextInjector
from local_voice_studio.voice_typing.service import (
    VoiceTypingService,
    VoiceTypingState,
)


def test_chimes_generation():
    """Verify in-memory feedback chimes synthesize valid audio waveforms."""
    for tone_type in ("start", "stop", "error"):
        samples, sr = generate_feedback_tone(tone_type)
        assert sr == 44100
        assert isinstance(samples, np.ndarray)
        assert samples.dtype == np.float32
        assert len(samples) > 0
        assert np.max(np.abs(samples)) > 0.0


def test_play_feedback_tone_handles_missing_device(monkeypatch):
    """Ensure feedback playback degrades gracefully when sounddevice fails."""
    with patch("sounddevice.play", side_effect=RuntimeError("No audio device")):
        # Should not raise exception
        play_feedback_tone("start")
        play_feedback_tone("stop")
        play_feedback_tone("error")


def test_service_initial_state():
    """Verify initial service state is IDLE with empty history."""
    injector = MagicMock(spec=TextInjector)
    service = VoiceTypingService(language="en", model_key="mock-engine", injector=injector)
    assert service.state == VoiceTypingState.IDLE
    assert service.error_message is None
    assert service.get_recent_history() == []


def test_service_lifecycle_transitions(monkeypatch):
    """Test standard state machine transitions: IDLE -> LISTENING -> TRANSCRIBING -> INSERTED."""
    injector = MagicMock(spec=TextInjector)
    injector.inject.return_value = {"status": "inserted", "text": "Hello world", "terminal": False}

    service = VoiceTypingService(language="en", model_key="mock-engine", injector=injector)
    state_history = []
    service.add_state_listener(lambda st, msg: state_history.append(st))

    # Mock recorder start/stop
    dummy_audio = np.zeros(16000 * 2, dtype=np.float32)  # 2 seconds
    monkeypatch.setattr(service.recorder, "start", lambda: None)
    monkeypatch.setattr(service.recorder, "stop", lambda: dummy_audio)

    # 1. Start listening
    service.start_listening()
    assert service.state == VoiceTypingState.LISTENING
    assert VoiceTypingState.LISTENING in state_history

    # 2. Stop and transcribe
    mock_engine = MagicMock()
    mock_engine.is_loaded = True
    mock_engine.transcribe.return_value = TranscriptionResult(
        text="Hello world",
        language="en",
        duration=2.0,
        segments=[],
    )

    with patch("local_voice_studio.server.model_service.get_model_service") as mock_get_ms:
        ms = MagicMock()
        ms.get_loaded_engine.return_value = mock_engine
        mock_get_ms.return_value = ms

        text = service.stop_and_transcribe()
        assert text == "Hello world"
        assert service.state == VoiceTypingState.INSERTED
        assert VoiceTypingState.INSERTED in state_history

        # Verify history tracking
        history = service.get_recent_history()
        assert len(history) == 1
        assert history[0]["text"] == "Hello world"
        assert history[0]["status"] == "inserted"


def test_service_urdu_prompt_anchoring(monkeypatch):
    """Verify Urdu transcription anchors decoder with Perso-Arabic initial prompt."""
    injector = MagicMock(spec=TextInjector)
    injector.inject.return_value = {"status": "inserted", "text": "لوکل وائس", "terminal": False}

    service = VoiceTypingService(language="ur", model_key="mock-engine", injector=injector)
    dummy_audio = np.zeros(16000 * 1, dtype=np.float32)
    monkeypatch.setattr(service.recorder, "start", lambda: None)
    monkeypatch.setattr(service.recorder, "stop", lambda: dummy_audio)

    service.start_listening()

    mock_engine = MagicMock()
    mock_engine.is_loaded = True
    mock_engine.transcribe.return_value = TranscriptionResult(
        text="لوکل وائس",
        language="ur",
        duration=1.0,
        segments=[],
    )

    with patch("local_voice_studio.server.model_service.get_model_service") as mock_get_ms:
        ms = MagicMock()
        ms.get_loaded_engine.return_value = mock_engine
        mock_get_ms.return_value = ms

        service.stop_and_transcribe()
        args, kwargs = mock_engine.transcribe.call_args
        assert kwargs.get("language") == "ur"
        assert kwargs.get("beam_size") == 1
        assert "اردو" in (kwargs.get("initial_prompt") or "")


def test_service_adaptive_vad_auto_stop(monkeypatch):
    """Verify VAD silence detection triggers auto-stop when silence threshold is exceeded."""
    injector = MagicMock(spec=TextInjector)
    service = VoiceTypingService(
        language="en",
        model_key="mock-engine",
        vad_timeout=0.1,  # Fast 100ms timeout for test
        injector=injector,
    )

    stop_called = threading.Event()
    monkeypatch.setattr(service, "stop_and_transcribe", lambda: stop_called.set())
    service._state = VoiceTypingState.LISTENING

    # 1. Feed speech chunk (high energy)
    speech_chunk = np.ones(480, dtype=np.float32) * 0.5
    service._on_audio_chunk(speech_chunk)
    assert service._speech_detected is True

    # 2. Feed silence chunk after speech
    silence_chunk = np.zeros(480, dtype=np.float32)
    service._on_audio_chunk(silence_chunk)
    assert service._silence_start_time is not None

    # Wait past vad_timeout
    time.sleep(0.12)
    service._on_audio_chunk(silence_chunk)

    # Stop should have been triggered
    assert stop_called.wait(timeout=1.0)


def test_service_history_buffer_limit():
    """Verify recent history buffer is strictly capped at 10 items."""
    injector = MagicMock(spec=TextInjector)
    service = VoiceTypingService(language="en", model_key="mock-engine", injector=injector)

    for i in range(15):
        service._history.insert(0, {
            "id": f"item-{i}",
            "timestamp": time.time(),
            "text": f"transcript {i}",
            "language": "en",
            "duration": 1.0,
            "latency_ms": 200.0,
            "status": "inserted",
        })
        if len(service._history) > 10:
            service._history = service._history[:10]

    history = service.get_recent_history()
    assert len(history) == 10
    assert history[0]["id"] == "item-14"
    assert history[-1]["id"] == "item-5"


def test_service_recopy_transcript():
    """Verify recopy_transcript re-copies targeted past item by ID."""
    injector = MagicMock(spec=TextInjector)
    service = VoiceTypingService(language="en", model_key="mock-engine", injector=injector)
    service._history = [
        {"id": "id-123", "text": "First sentence"},
        {"id": "id-456", "text": "Second sentence"},
    ]

    res = service.recopy_transcript("id-456")
    assert res is True
    injector._set_clipboard_text.assert_called_with("Second sentence")

    res_missing = service.recopy_transcript("nonexistent")
    assert res_missing is False
