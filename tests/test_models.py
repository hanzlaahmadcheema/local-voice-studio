"""Unit tests for ModelRegistry, model metadata catalog, and mock engine execution."""


from local_voice_studio.models.base import (
    ModelRegistry,
    TranscriptionResult,
)
from local_voice_studio.models.mock_engine import MockTranscriptionEngine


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
