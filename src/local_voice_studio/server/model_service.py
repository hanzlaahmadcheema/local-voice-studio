"""Model lifecycle and in-memory cache service for Local Voice Studio server."""

from __future__ import annotations

import gc
import logging
import os
import threading
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from local_voice_studio.config.manager import get_settings_manager
from local_voice_studio.models.base import (
    MODEL_CATALOG,
    BaseTranscriptionEngine,
    ModelRegistry,
)
from local_voice_studio.models.mock_engine import MockTranscriptionEngine
from local_voice_studio.models.parakeet_engine import ParakeetEngine
from local_voice_studio.models.whisper_engine import FasterWhisperEngine

logger = logging.getLogger(__name__)

# Register core engines into ModelRegistry if not already registered
ModelRegistry.register_engine("whisper", FasterWhisperEngine)
ModelRegistry.register_engine("parakeet", ParakeetEngine)
ModelRegistry.register_engine("mock-engine", MockTranscriptionEngine)


class ModelService:
    """Manages model memory residency, loading/unloading, and local download status."""

    def __init__(self):
        self._lock = threading.RLock()
        self._current_engine: Optional[BaseTranscriptionEngine] = None
        self._current_model_key: Optional[str] = None

    @property
    def current_model_key(self) -> Optional[str]:
        with self._lock:
            return self._current_model_key

    @property
    def is_loaded(self) -> bool:
        with self._lock:
            return self._current_engine is not None and self._current_engine.is_loaded

    def get_loaded_engine(self) -> Optional[BaseTranscriptionEngine]:
        with self._lock:
            return self._current_engine

    def is_downloaded(self, model_key: str) -> bool:
        """Check if model files exist locally in cache."""
        clean_key = model_key.lower()
        meta = MODEL_CATALOG.get(clean_key)
        if not meta or clean_key == "mock-engine":
            return True

        models_dir = Path(os.path.expanduser(get_settings_manager().config.models_dir))
        if not models_dir.exists():
            return False

        # Check Hugging Face hub / local cache directories
        repo_id = meta.hf_repo_id or clean_key
        # Check standard cache name formats
        dir_name = "models--" + repo_id.replace("/", "--")
        expected_dir = models_dir / dir_name
        if expected_dir.is_dir():
            snapshots = expected_dir / "snapshots"
            if snapshots.is_dir() and any(snapshots.iterdir()):
                return True

        # Check direct folder
        direct_folder = models_dir / clean_key
        if direct_folder.is_dir() and any(direct_folder.iterdir()):
            return True

        return False

    def load_model(
        self,
        model_key: str,
        device: Optional[str] = None,
        compute_type: Optional[str] = None,
        offline: Optional[bool] = None,
    ) -> BaseTranscriptionEngine:
        """Load requested model into memory, releasing any previously loaded engine."""
        with self._lock:
            config = get_settings_manager().config
            dev = device or config.device
            comp = compute_type or config.compute_type
            off = offline if offline is not None else config.offline

            clean_key = model_key.lower()

            # If already loaded with the same key, return existing engine
            if self._current_engine is not None and self._current_model_key == clean_key and self._current_engine.is_loaded:
                return self._current_engine

            # Unload existing engine if present
            self.unload_model()

            logger.info("Instantiating engine for model key '%s'...", clean_key)
            engine = ModelRegistry.create_engine(clean_key)
            engine.load(
                model_key=clean_key,
                device=dev,
                compute_type=comp,
                local_files_only=off,
            )

            self._current_engine = engine
            self._current_model_key = clean_key
            return engine

    def unload_model(self) -> None:
        """Unload active engine from memory and run garbage collection."""
        with self._lock:
            if self._current_engine is not None:
                try:
                    self._current_engine.unload()
                except Exception as e:
                    logger.warning("Error unloading engine: %s", e)
                finally:
                    self._current_engine = None
                    self._current_model_key = None
                    gc.collect()

    def download_model(
        self,
        model_key: str,
        progress_callback: Optional[Callable[[float, str], None]] = None,
    ) -> bool:
        """Download model weights if not already present."""
        clean_key = model_key.lower()
        meta = MODEL_CATALOG.get(clean_key)
        if not meta:
            raise KeyError(f"Unknown model key: {model_key}")

        if clean_key == "mock-engine":
            if progress_callback:
                progress_callback(100.0, "Mock engine ready")
            return True

        models_dir = os.path.expanduser(get_settings_manager().config.models_dir)
        os.makedirs(models_dir, exist_ok=True)

        if progress_callback:
            progress_callback(10.0, f"Initializing download for {meta.name}...")

        from huggingface_hub import snapshot_download

        repo_id = meta.hf_repo_id or clean_key
        logger.info("Downloading model repo '%s' to %s", repo_id, models_dir)

        if progress_callback:
            progress_callback(40.0, f"Fetching model snapshot from {repo_id}...")

        snapshot_download(
            repo_id=repo_id,
            revision=meta.revision,
            local_dir_use_symlinks=False,
            cache_dir=models_dir,
            resume_download=True,
        )

        if progress_callback:
            progress_callback(100.0, f"Model {meta.name} download complete")

        return True

    def get_catalog_with_status(self) -> List[Dict[str, Any]]:
        """Return catalog metadata augmented with download and in-memory load status."""
        catalog = ModelRegistry.list_models()
        result: List[Dict[str, Any]] = []

        with self._lock:
            current_key = self._current_model_key
            is_active_loaded = self.is_loaded

            for m in catalog:
                downloaded = self.is_downloaded(m.key)
                loaded = (is_active_loaded and current_key == m.key)
                result.append(
                    {
                        "key": m.key,
                        "name": m.name,
                        "family": m.family,
                        "parameters": m.parameters,
                        "size_mb": m.size_mb,
                        "languages": m.languages,
                        "recommended_device": m.recommended_device,
                        "description": m.description,
                        "license": m.license,
                        "hf_repo_id": m.hf_repo_id,
                        "downloaded": downloaded,
                        "loaded": loaded,
                    }
                )

        return result


_global_model_service: Optional[ModelService] = None
_service_lock = threading.Lock()


def get_model_service() -> ModelService:
    """Retrieve or initialize the global ModelService instance."""
    global _global_model_service
    with _service_lock:
        if _global_model_service is None:
            _global_model_service = ModelService()
        return _global_model_service
