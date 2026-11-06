"""Transcription model registry and adapter interfaces."""

from local_voice_studio.models.base import (
    MODEL_CATALOG,
    BaseTranscriptionEngine,
    ModelMetadata,
    ModelRegistry,
    TranscriptionResult,
    TranscriptionSegment,
    WordTiming,
)
from local_voice_studio.models.mock_engine import MockTranscriptionEngine
from local_voice_studio.models.parakeet_engine import ParakeetEngine
from local_voice_studio.models.whisper_engine import FasterWhisperEngine

# Register built-in engines
ModelRegistry.register_engine("mock-engine", MockTranscriptionEngine)
ModelRegistry.register_engine("test", MockTranscriptionEngine)
ModelRegistry.register_engine("whisper", FasterWhisperEngine)
ModelRegistry.register_engine("parakeet", ParakeetEngine)

# Register specific catalog keys
for key in ("whisper-large-v3-turbo", "whisper-small", "whisper-base", "whisper-tiny"):
    ModelRegistry.register_engine(key, FasterWhisperEngine)

ModelRegistry.register_engine("parakeet-ctc-0.6b", ParakeetEngine)

__all__ = [
    "BaseTranscriptionEngine",
    "FasterWhisperEngine",
    "ParakeetEngine",
    "MockTranscriptionEngine",
    "ModelMetadata",
    "ModelRegistry",
    "MODEL_CATALOG",
    "TranscriptionResult",
    "TranscriptionSegment",
    "WordTiming",
]
