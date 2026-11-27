"""Unit tests for ModelRegistry, model metadata catalog, and mock engine execution."""

from unittest.mock import MagicMock

from local_voice_studio.models.base import (
    ModelRegistry,
    TranscriptionResult,
)
from local_voice_studio.models.mock_engine import MockTranscriptionEngine
from local_voice_studio.models.whisper_engine import FasterWhisperEngine


def test_model_catalog_metadata():
    turbo_meta = ModelRegistry.get_metadata("whisper-large-v3-turbo")
    assert turbo_meta is not None
    assert turbo_meta.name == "Whisper Large-v3 Turbo"
    assert "ur" in turbo_meta.languages
    assert "en" in turbo_meta.languages
    assert turbo_meta.license == "MIT"
    assert turbo_meta.parameters == "809M"

    parakeet_meta = ModelRegistry.get_metadata("parakeet-ctc-0.6b")
    assert parakeet_meta is not None
    assert parakeet_meta.family == "FastConformer"
    assert "en" in parakeet_meta.languages
    assert "ur" not in parakeet_meta.languages  # Parakeet is English only
    assert parakeet_meta.license == "CC-BY-4.0"


def test_registry_list_models():
    models = ModelRegistry.list_models()
    assert len(models) >= 5
    keys = [m.key for m in models]
    assert "whisper-large-v3-turbo" in keys
    assert "whisper-small" in keys
    assert "parakeet-ctc-0.6b" in keys
    assert "mock-engine" in keys


def test_mock_engine_transcribe_english(tmp_path):
    engine = MockTranscriptionEngine()
    engine.load(model_key="mock-engine", device="cpu")
    assert engine.is_loaded

    progress_events = []

    def on_progress(pct: float, msg: str):
        progress_events.append((pct, msg))

    dummy_audio = tmp_path / "dummy.wav"
    dummy_audio.touch()

    result = engine.transcribe(
        audio_path=dummy_audio,
        language="en",
        progress_callback=on_progress,
    )

    assert isinstance(result, TranscriptionResult)
    assert result.language == "en"
    assert "Local Voice Studio" in result.text
    assert len(result.segments) >= 1
    assert result.segments[0].words[0].word != ""
    assert len(progress_events) >= 3

    engine.unload()
    assert not engine.is_loaded


def test_mock_engine_transcribe_urdu(tmp_path):
    engine = MockTranscriptionEngine()
    dummy_audio = tmp_path / "dummy.wav"
    dummy_audio.touch()

    result = engine.transcribe(audio_path=dummy_audio, language="ur")
    assert result.language == "ur"
    assert "لوکل وائس اسٹوڈیو" in result.text
    assert len(result.segments) == 2


def test_model_registry_create_mock_engine():
    engine = ModelRegistry.create_engine("mock-engine")
    assert isinstance(engine, MockTranscriptionEngine)


def test_mock_engine_urdu_no_translation(tmp_path):
    """Ensure Urdu transcription preserves Urdu script and does not auto-translate to English."""
    engine = MockTranscriptionEngine()
    dummy_audio = tmp_path / "dummy_urdu.wav"
    dummy_audio.touch()

    result = engine.transcribe(
        audio_path=dummy_audio,
        language="ur",
        beam_size=1,
    )
    assert result.language == "ur"
    assert "لوکل وائس اسٹوڈیو" in result.text
    # Ensure no English fallback or auto-translation text
    assert "Local Voice Studio" not in result.text


def test_mock_engine_hindustani_resolution_to_urdu(tmp_path):
    """Ensure Hindustani ambiguity resolves to Urdu when Urdu prompt is present or hi is detected."""
    engine = MockTranscriptionEngine()
    dummy_audio = tmp_path / "dummy_hindustani.wav"
    dummy_audio.touch()

    result = engine.transcribe(
        audio_path=dummy_audio,
        language="hi",
        initial_prompt="یہ ایک اردو گفتگو ہے جس میں اردو زبان بولی گئی ہے۔",
        beam_size=1,
    )
    assert result.language == "ur"
    assert "لوکل وائس اسٹوڈیو" in result.text


def test_mock_engine_fast_beam_execution(tmp_path):
    """Ensure beam_size=1 executes cleanly and produces complete transcription."""
    engine = MockTranscriptionEngine()
    dummy_audio = tmp_path / "dummy_fast.wav"
    dummy_audio.touch()

    result = engine.transcribe(
        audio_path=dummy_audio,
        language="en",
        beam_size=1,
    )
    assert result.language == "en"
    assert result.text != ""
    assert len(result.segments) >= 1


def test_faster_whisper_urdu_prompt_and_fast_beam(tmp_path):
    """Verify FasterWhisperEngine injects Urdu initial_prompt and enforces fast beam parameters."""
    engine = FasterWhisperEngine()
    mock_model = MagicMock()

    mock_seg = MagicMock()
    mock_seg.id = 0
    mock_seg.start = 0.0
    mock_seg.end = 2.0
    mock_seg.text = "یہ اردو ہے"
    mock_seg.words = []

    mock_info = MagicMock()
    mock_info.language = "ur"
    mock_info.language_probability = 0.95
    mock_info.duration = 2.0
    mock_info.all_language_probs = [("ur", 0.95), ("hi", 0.04)]

    mock_model.transcribe.return_value = ([mock_seg], mock_info)
    engine._model = mock_model
    engine.is_loaded = True

    dummy_audio = tmp_path / "urdu.wav"
    dummy_audio.touch()

    res = engine.transcribe(audio_path=dummy_audio, language="ur", beam_size=1)
    assert res.language == "ur"
    assert "یہ اردو ہے" in res.text

    args, kwargs = mock_model.transcribe.call_args
    assert kwargs.get("language") == "ur"
    assert kwargs.get("beam_size") == 1
    assert kwargs.get("condition_on_previous_text") is False
    assert kwargs.get("task") == "transcribe"
    assert "اردو" in (kwargs.get("initial_prompt") or "")


def test_faster_whisper_hindustani_ambiguity_resolution(tmp_path):
    """Verify FasterWhisperEngine resolves Hindi detection with Urdu probability to Urdu."""
    engine = FasterWhisperEngine()
    mock_model = MagicMock()

    mock_model.detect_language.return_value = (
        "hi",
        0.52,
        [("hi", 0.52), ("ur", 0.38), ("en", 0.05)],
    )

    mock_seg = MagicMock()
    mock_seg.id = 0
    mock_seg.start = 0.0
    mock_seg.end = 1.5
    mock_seg.text = "یہ اردو کا جملہ ہے"
    mock_seg.words = []

    mock_info = MagicMock()
    mock_info.language = "hi"
    mock_info.language_probability = 0.52
    mock_info.duration = 1.5
    mock_info.all_language_probs = [("hi", 0.52), ("ur", 0.38)]

    mock_model.transcribe.return_value = ([mock_seg], mock_info)
    engine._model = mock_model
    engine.is_loaded = True

    import numpy as np

    audio_arr = np.zeros(16000, dtype=np.float32)

    res = engine.transcribe(audio_path=audio_arr, language=None, beam_size=1)
    assert res.language == "ur"

    args, kwargs = mock_model.transcribe.call_args
    assert kwargs.get("language") == "ur"
    assert "اردو" in (kwargs.get("initial_prompt") or "")

