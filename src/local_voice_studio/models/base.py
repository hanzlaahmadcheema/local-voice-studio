"""Base transcription engine abstractions, standardized data models, and model registry.

Follows the plugin/adapter pattern specified in ARCHITECTURE.md and recommendations in MODEL_RESEARCH.md.
"""

from __future__ import annotations

import abc
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Type, Union


@dataclass
class WordTiming:
    """Individual word-level timestamp alignment and confidence."""
    word: str
    start: float
    end: float
    probability: float = 1.0

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class TranscriptionSegment:
    """A continuous transcribed segment with speech boundaries."""
    id: int
    start: float
    end: float
    text: str
    words: List[WordTiming] = field(default_factory=list)
    avg_logprob: float = 0.0
    no_speech_prob: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        res = asdict(self)
        res["words"] = [w.to_dict() if hasattr(w, "to_dict") else w for w in self.words]
        return res


@dataclass
class TranscriptionResult:
    """Standardized result returned across all transcription engines."""
    text: str
    segments: List[TranscriptionSegment] = field(default_factory=list)
    language: str = "en"
    duration: float = 0.0
    processing_time: float = 0.0
    real_time_factor: float = 0.0
    model_name: str = "unknown"
    device: str = "cpu"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "text": self.text,
            "segments": [s.to_dict() for s in self.segments],
            "language": self.language,
            "duration": round(self.duration, 3),
            "processing_time": round(self.processing_time, 3),
            "real_time_factor": round(self.real_time_factor, 3),
            "model_name": self.model_name,
            "device": self.device,
        }


@dataclass
class ModelMetadata:
    """Catalog metadata describing a speech model's attributes, resource footprint, and licensing."""
    key: str
    name: str
    family: str
    parameters: str
    size_mb: int
    languages: List[str]
    recommended_device: str
    description: str
    license: str
    hf_repo_id: Optional[str] = None
    revision: Optional[str] = None


class BaseTranscriptionEngine(abc.ABC):
    """Abstract base adapter for local speech-to-text engines."""

    def __init__(self):
        self.current_model_key: Optional[str] = None
        self.device: str = "cpu"
        self.compute_type: str = "int8"
        self.is_loaded: bool = False

    @abc.abstractmethod
    def load(
        self,
        model_key: str,
        device: str = "auto",
        compute_type: str = "auto",
        local_files_only: bool = False,
    ) -> None:
        """Load model weights into host RAM or GPU VRAM.

        Args:
            model_key: Identifier of model to load.
            device: 'auto', 'cpu', or 'cuda'.
            compute_type: 'auto', 'int8', 'float16', or 'float32'.
            local_files_only: When True, enforce offline mode without querying remote repositories (AUD-003).
        """
        raise NotImplementedError

    @abc.abstractmethod
    def transcribe(
        self,
        audio_path: Union[str, Path, Any],
        language: Optional[str] = None,
        task: str = "transcribe",
        progress_callback: Optional[Callable[[float, str], None]] = None,
        beam_size: int = 5,
        without_timestamps: bool = False,
        vad_filter: bool = True,
        word_timestamps: bool = True,
    ) -> TranscriptionResult:
        """Transcribe an audio file or in-memory audio array and return a standardized TranscriptionResult."""
        raise NotImplementedError

    @abc.abstractmethod
    def unload(self) -> None:
        """Release allocated model weights and free hardware memory."""
        raise NotImplementedError

    @abc.abstractmethod
    def is_available(self) -> bool:
        """Verify if the necessary runtime dependencies (e.g. faster-whisper, onnxruntime) exist."""
        raise NotImplementedError


# Standard Model Catalog as defined in MODEL_RESEARCH.md and PRODUCT_SPEC.md
MODEL_CATALOG: Dict[str, ModelMetadata] = {
    "whisper-large-v3-turbo": ModelMetadata(
        key="whisper-large-v3-turbo",
        name="Whisper Large-v3 Turbo",
        family="Whisper",
        parameters="809M",
        size_mb=1600,
        languages=["ur", "en", "multilingual"],
        recommended_device="CPU (INT8) or CUDA (FP16)",
        description="Flagship multilingual model with state-of-the-art Urdu & English transcription and 4x-8x faster decoder.",
        license="MIT",
        hf_repo_id="deepdml/faster-whisper-large-v3-turbo-ct2",
        revision="4df90f75321148c3a29a9e2351b7ddf8f5b115a8",
    ),
    "whisper-small": ModelMetadata(
        key="whisper-small",
        name="Whisper Small",
        family="Whisper",
        parameters="244M",
        size_mb=500,
        languages=["ur", "en", "multilingual"],
        recommended_device="CPU (INT8)",
        description="Balanced multilingual model optimized for low-resource environments and laptops.",
        license="MIT",
        hf_repo_id="Systran/faster-whisper-small",
        revision="536b0662742c02347bc0e980a01041f333bce120",
    ),
    "whisper-base": ModelMetadata(
        key="whisper-base",
        name="Whisper Base",
        family="Whisper",
        parameters="74M",
        size_mb=150,
        languages=["en", "multilingual"],
        recommended_device="CPU (INT8)",
        description="Lightweight multilingual model for rapid preview and testing.",
        license="MIT",
        hf_repo_id="Systran/faster-whisper-base",
        revision="e66e60b450529e843b09228e93240a2fe7e63b15",
    ),
    "whisper-tiny": ModelMetadata(
        key="whisper-tiny",
        name="Whisper Tiny",
        family="Whisper",
        parameters="39M",
        size_mb=75,
        languages=["en", "multilingual"],
        recommended_device="CPU (INT8)",
        description="Ultra-lightweight model with minimal memory footprint (<150MB RAM).",
        license="MIT",
        hf_repo_id="Systran/faster-whisper-tiny",
        revision="d90ca5fe260221311c53c58e660288d3deb8d356",
    ),
    "parakeet-ctc-0.6b": ModelMetadata(
        key="parakeet-ctc-0.6b",
        name="Parakeet Unified EN 0.6B",
        family="FastConformer",
        parameters="600M",
        size_mb=880,
        languages=["en"],
        recommended_device="CPU (AVX2) or CUDA",
        description="High-throughput, zero-hallucination English-only ASR engine based on FastConformer CTC.",
        license="CC-BY-4.0",
        hf_repo_id="nvidia/parakeet-ctc-0.6b",
    ),
    "mock-engine": ModelMetadata(
        key="mock-engine",
        name="Mock Transcription Engine",
        family="Test",
        parameters="0M",
        size_mb=0,
        languages=["en", "ur", "multilingual"],
        recommended_device="Any",
        description="Deterministic mock engine for automated CI/CD unit testing and offline development.",
        license="MIT",
        hf_repo_id=None,
    ),
}


class ModelRegistry:
    """Registry managing available model architectures, metadata, and engine factories."""

    _engines: Dict[str, Type[BaseTranscriptionEngine]] = {}

    @classmethod
    def register_engine(cls, model_family_or_key: str, engine_cls: Type[BaseTranscriptionEngine]) -> None:
        """Register a transcription engine class for a family or specific key."""
        cls._engines[model_family_or_key.lower()] = engine_cls

    @classmethod
    def get_engine_class(cls, model_key: str) -> Optional[Type[BaseTranscriptionEngine]]:
        """Look up engine class by model key or model family."""
        clean_key = model_key.lower()
        if clean_key in cls._engines:
            return cls._engines[clean_key]

        meta = MODEL_CATALOG.get(clean_key)
        if meta and meta.family.lower() in cls._engines:
            return cls._engines[meta.family.lower()]

        # Check generic fallbacks
        if "whisper" in clean_key and "whisper" in cls._engines:
            return cls._engines["whisper"]
        if "parakeet" in clean_key and "parakeet" in cls._engines:
            return cls._engines["parakeet"]

        return cls._engines.get("mock-engine")

    @classmethod
    def create_engine(cls, model_key: str) -> BaseTranscriptionEngine:
        """Instantiate an engine capable of handling the specified model."""
        engine_cls = cls.get_engine_class(model_key)
        if engine_cls is None:
            raise KeyError(f"No transcription engine registered for model key: {model_key}")
        return engine_cls()

    @classmethod
    def list_models(cls) -> List[ModelMetadata]:
        """Return a list of all models in the official catalog."""
        return list(MODEL_CATALOG.values())

    @classmethod
    def get_metadata(cls, model_key: str) -> Optional[ModelMetadata]:
        """Retrieve metadata for a specific model key."""
        return MODEL_CATALOG.get(model_key.lower())
