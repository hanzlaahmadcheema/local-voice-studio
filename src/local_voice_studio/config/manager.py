"""Unified configuration system with Pydantic validation, file persistence, and environment variable overrides.

Supports reading/writing ~/.config/local_voice_studio/config.json with LVS_* env var overrides,
sensible defaults, validation, and reset capabilities.
"""

from __future__ import annotations

import json
import logging
import os
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

from pydantic import BaseModel, Field, field_validator

logger = logging.getLogger(__name__)

DEFAULT_CONFIG_DIR = Path.home() / ".config" / "local_voice_studio"
DEFAULT_CONFIG_PATH = DEFAULT_CONFIG_DIR / "config.json"

DEFAULT_STORAGE_DIR = Path.home() / ".local" / "share" / "local_voice_studio"
DEFAULT_RECORDINGS_DIR = Path.home() / "Music" / "Recordings" / "LocalVoiceStudio"
DEFAULT_MODELS_DIR = Path.home() / ".cache" / "local_voice_studio" / "models"


class AppConfig(BaseModel):
    """Application configuration schema with validation and sensible defaults."""

    # Model & Inference
    default_model: str = Field(default="whisper-large-v3-turbo", description="Default model key for transcription")
    language: Optional[str] = Field(default="auto", description="Default transcription language (auto or ISO code)")
    device: str = Field(default="auto", description="Compute device: auto, cpu, cuda")
    compute_type: str = Field(default="auto", description="Compute quantization: auto, int8, float16, float32")
    offline: bool = Field(default=False, description="Enforce strict offline mode (local_files_only=True)")
    threads: int = Field(default=4, ge=1, le=128, description="CPU thread allocation for inference")
    vad_filter: bool = Field(default=True, description="Enable Silero VAD silence suppression")
    word_timestamps: bool = Field(default=True, description="Extract word-level timestamp alignments")

    # Audio Recording
    sample_rate: int = Field(default=16000, description="Audio capture sampling rate in Hz")
    channels: int = Field(default=1, ge=1, le=2, description="Audio channels (1=mono, 2=stereo)")
    audio_device: Optional[Union[int, str]] = Field(default=None, description="Preferred audio input device ID or name")
    audio_backend: str = Field(default="auto", description="Audio capture backend: auto, sounddevice, ffmpeg, arecord, virtual")

    # Directories & Storage
    storage_dir: str = Field(default=str(DEFAULT_STORAGE_DIR), description="Directory for persistent database & cache")
    recordings_dir: str = Field(default=str(DEFAULT_RECORDINGS_DIR), description="Directory for audio recording outputs")
    models_dir: str = Field(default=str(DEFAULT_MODELS_DIR), description="Directory for downloaded model weights")

    # Server & Network
    server_host: str = Field(default="127.0.0.1", description="Localhost server binding address")
    server_port: int = Field(default=8000, ge=1, le=65535, description="Local server HTTP/WebSocket port")
    cors_origins: List[str] = Field(
        default_factory=lambda: [
            "http://localhost:8000",
            "http://127.0.0.1:8000",
            "http://localhost:3000",
            "http://127.0.0.1:3000",
        ],
        description="Allowed CORS origin domains strictly restricted to localhost",
    )

    # UI Preferences
    theme: str = Field(default="dark", description="UI theme: dark, light")

    # Voice Typing Preferences
    voice_typing_hotkey: str = Field(default="Ctrl+Alt+Space", description="Global keyboard shortcut for voice typing toggle")
    voice_typing_vad_enabled: bool = Field(default=True, description="Enable adaptive energy VAD silence detection for voice typing")
    voice_typing_vad_timeout: float = Field(default=1.2, ge=0.5, le=5.0, description="VAD silence timeout in seconds before auto-stopping")
    voice_typing_sound_feedback: bool = Field(default=True, description="Enable audio chime tones for voice typing events")
    voice_typing_insertion_mode: str = Field(default="auto_insert", description="Text injection mode: auto_insert or clipboard_only")
    voice_typing_restore_clipboard: bool = Field(default=True, description="Preserve and restore pre-existing clipboard contents after insertion")
    voice_typing_restore_delay_ms: int = Field(default=250, ge=50, le=2000, description="Clipboard restoration delay in milliseconds")

    @field_validator("voice_typing_insertion_mode")
    @classmethod
    def validate_insertion_mode(cls, v: str) -> str:
        clean = v.lower()
        if clean not in ("auto_insert", "clipboard_only"):
            raise ValueError(f"Invalid voice_typing_insertion_mode '{v}'. Must be 'auto_insert' or 'clipboard_only'")
        return clean

    @field_validator("device")
    @classmethod
    def validate_device(cls, v: str) -> str:
        clean = v.lower()
        if clean not in ("auto", "cpu", "cuda"):
            raise ValueError(f"Invalid device '{v}'. Must be one of: auto, cpu, cuda")
        return clean

    @field_validator("compute_type")
    @classmethod
    def validate_compute_type(cls, v: str) -> str:
        clean = v.lower()
        if clean not in ("auto", "int8", "float16", "float32"):
            raise ValueError(f"Invalid compute_type '{v}'. Must be one of: auto, int8, float16, float32")
        return clean

    @field_validator("audio_backend")
    @classmethod
    def validate_audio_backend(cls, v: str) -> str:
        clean = v.lower()
        if clean not in ("auto", "sounddevice", "ffmpeg", "arecord", "virtual"):
            raise ValueError(f"Invalid audio_backend '{v}'. Must be one of: auto, sounddevice, ffmpeg, arecord, virtual")
        return clean

    @field_validator("cors_origins")
    @classmethod
    def validate_cors_origins(cls, v: List[str]) -> List[str]:
        # AUD-012: Enforce that cors_origins only accepts valid localhost/127.0.0.1 or explicit loopback URLs
        from urllib.parse import urlparse

        allowed_hosts = {"localhost", "127.0.0.1", "::1", "0.0.0.0"}
        cleaned: List[str] = []
        for origin in v:
            clean_origin = origin.strip().rstrip("/")
            if not clean_origin:
                continue
            if clean_origin == "*":
                raise ValueError("CORS wildcard '*' is not permitted for security reasons.")
            parsed = urlparse(clean_origin)
            host = parsed.hostname or clean_origin
            if host not in allowed_hosts:
                raise ValueError(
                    f"Invalid CORS origin '{origin}'. Origins must target localhost, 127.0.0.1, or ::1 loopback."
                )
            cleaned.append(clean_origin)
        if not cleaned:
            return ["http://127.0.0.1:8000", "http://localhost:8000"]
        return cleaned

    @field_validator("theme")
    @classmethod
    def validate_theme(cls, v: str) -> str:
        clean = v.lower()
        if clean not in ("dark", "light"):
            raise ValueError(f"Invalid theme '{v}'. Must be one of: dark, light")
        return clean

    @field_validator("server_host")
    @classmethod
    def validate_server_host(cls, v: str) -> str:
        # AUD-009: Emit prominent warning if server_host is configured as 0.0.0.0
        clean = v.strip().lower()
        if clean == "0.0.0.0":
            logger.warning(
                "SECURITY WARNING: Binding server to 0.0.0.0 exposes audio controls, transcription, "
                "and history to all network interfaces without authentication!"
            )
        elif clean not in ("127.0.0.1", "localhost"):
            logger.warning("Binding server to non-standard address: %s", v)
        return v


StudioConfig = AppConfig


class SettingsManager:
    """Thread-safe manager for reading, validating, updating, and saving application configuration."""

    def __init__(
        self,
        config_path: Optional[Union[str, Path]] = None,
        auto_save: bool = True,
    ):
        self.config_path = Path(config_path) if config_path else DEFAULT_CONFIG_PATH
        self.auto_save = auto_save
        self._lock = threading.RLock()
        self._config: AppConfig = self.load_config()

    @property
    def config(self) -> AppConfig:
        """Return the current configuration snapshot."""
        with self._lock:
            return self._config

    def get_config(self) -> AppConfig:
        """Return the current configuration object."""
        with self._lock:
            return self._config

    def _get_env_overrides(self) -> Dict[str, Any]:
        """Parse environment variables matching LVS_* prefix."""
        overrides: Dict[str, Any] = {}
        type_hints = AppConfig.model_fields

        for env_key, env_val in os.environ.items():
            if not env_key.startswith("LVS_"):
                continue
            field_name = env_key[4:].lower()
            if field_name not in type_hints:
                continue

            field_info = type_hints[field_name]
            annotation = field_info.annotation

            try:
                # Handle boolean
                if annotation is bool or (hasattr(annotation, "__origin__") and bool in getattr(annotation, "__args__", ())):
                    overrides[field_name] = env_val.lower() in ("true", "1", "yes", "on")
                # Handle int
                elif annotation is int or (hasattr(annotation, "__origin__") and int in getattr(annotation, "__args__", ())):
                    overrides[field_name] = int(env_val)
                # Handle float
                elif annotation is float or (hasattr(annotation, "__origin__") and float in getattr(annotation, "__args__", ())):
                    overrides[field_name] = float(env_val)
                # Handle list
                elif getattr(annotation, "__origin__", None) is list or getattr(annotation, "__origin__", None) is List:
                    overrides[field_name] = [item.strip() for item in env_val.split(",") if item.strip()]
                else:
                    overrides[field_name] = env_val
            except Exception as e:
                logger.warning("Failed to parse env var override %s=%s: %s", env_key, env_val, e)

        return overrides

    def load_config(self) -> AppConfig:
        """Load configuration from disk with fallback to defaults and environment overrides."""
        with self._lock:
            data: Dict[str, Any] = {}

            # Read from file if exists
            if self.config_path.is_file():
                try:
                    raw_content = self.config_path.read_text(encoding="utf-8")
                    data = json.loads(raw_content)
                except Exception as e:
                    logger.warning("Could not read configuration from %s (%s). Using defaults.", self.config_path, e)

            # Apply environment variable overrides
            env_overrides = self._get_env_overrides()
            data.update(env_overrides)

            try:
                self._config = AppConfig(**data)
            except Exception as val_err:
                logger.error("Configuration validation error: %s. Reverting invalid fields to defaults.", val_err)
                self._config = AppConfig()

            return self._config

    def save_config(self, config: Optional[AppConfig] = None) -> Path:
        """Save active configuration to disk."""
        with self._lock:
            cfg = config or self._config
            self.config_path.parent.mkdir(parents=True, exist_ok=True)
            content = cfg.model_dump_json(indent=2)
            self.config_path.write_text(content + "\n", encoding="utf-8")
            return self.config_path

    def update_config(self, updates: Union[Dict[str, Any], AppConfig]) -> AppConfig:
        """Apply partial or full updates to current configuration, validate, and save."""
        with self._lock:
            current_dict = self._config.model_dump()
            if isinstance(updates, AppConfig):
                new_dict = updates.model_dump()
            elif isinstance(updates, dict):
                new_dict = current_dict.copy()
                for k, v in updates.items():
                    if k in current_dict and v is not None:
                        new_dict[k] = v
            else:
                raise TypeError(f"Expected dict or AppConfig, got {type(updates).__name__}")

            validated = AppConfig(**new_dict)
            self._config = validated

            if self.auto_save:
                self.save_config()

            return self._config

    def reset_config(self) -> AppConfig:
        """Reset configuration to initial defaults and save."""
        with self._lock:
            self._config = AppConfig()
            if self.auto_save:
                self.save_config()
            return self._config


_global_settings_manager: Optional[SettingsManager] = None
_manager_lock = threading.Lock()


def get_settings_manager(config_path: Optional[Union[str, Path]] = None) -> SettingsManager:
    """Retrieve or initialize the global SettingsManager instance."""
    global _global_settings_manager
    with _manager_lock:
        if _global_settings_manager is None or (config_path is not None and _global_settings_manager.config_path != Path(config_path)):
            _global_settings_manager = SettingsManager(config_path=config_path)
        return _global_settings_manager
