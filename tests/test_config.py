"""Unit tests for Pydantic SettingsManager, validation, persistence, and LVS_* env overrides."""

import json

import pytest
from pydantic import ValidationError

from local_voice_studio.config.manager import AppConfig, SettingsManager


def test_app_config_defaults():
    cfg = AppConfig()
    assert cfg.default_model == "whisper-large-v3-turbo"
    assert cfg.language == "auto"
    assert cfg.device == "auto"
    assert cfg.compute_type == "auto"
    assert cfg.offline is False
    assert cfg.threads == 4
    assert cfg.vad_filter is True
    assert cfg.word_timestamps is True
    assert cfg.sample_rate == 16000
    assert cfg.channels == 1
    assert cfg.server_host == "127.0.0.1"
    assert cfg.server_port == 8000
    assert "http://localhost:8000" in cfg.cors_origins
    assert cfg.theme == "dark"


def test_app_config_validation():
    # Invalid device
    with pytest.raises(ValidationError):
        AppConfig(device="tpu")

    # Invalid compute_type
    with pytest.raises(ValidationError):
        AppConfig(compute_type="complex128")

    # Invalid port
    with pytest.raises(ValidationError):
        AppConfig(server_port=70000)

    # Invalid audio_backend
    with pytest.raises(ValidationError):
        AppConfig(audio_backend="invalid_driver")

    # Invalid theme
    with pytest.raises(ValidationError):
        AppConfig(theme="solarized")


def test_settings_manager_file_persistence(tmp_path):
    cfg_file = tmp_path / "subdir" / "config.json"
    sm = SettingsManager(config_path=cfg_file)

    assert not cfg_file.exists()

    sm.update_config({
        "theme": "light",
        "default_model": "whisper-small",
        "threads": 8,
    })

    assert cfg_file.is_file()
    saved_data = json.loads(cfg_file.read_text(encoding="utf-8"))
    assert saved_data["theme"] == "light"
    assert saved_data["default_model"] == "whisper-small"
    assert saved_data["threads"] == 8

    # Reload from disk in a fresh instance
    sm2 = SettingsManager(config_path=cfg_file)
    assert sm2.config.theme == "light"
    assert sm2.config.default_model == "whisper-small"
    assert sm2.config.threads == 8

    # Reset
    sm2.reset_config()
    assert sm2.config.theme == "dark"
    assert sm2.config.default_model == "whisper-large-v3-turbo"
    reset_data = json.loads(cfg_file.read_text(encoding="utf-8"))
    assert reset_data["theme"] == "dark"


def test_settings_manager_env_overrides(tmp_path, monkeypatch):
    cfg_file = tmp_path / "config.json"
    cfg_file.write_text(json.dumps({"default_model": "whisper-base", "threads": 2}))

    # Set LVS_ environment variable overrides
    monkeypatch.setenv("LVS_DEFAULT_MODEL", "whisper-large-v3-turbo")
    monkeypatch.setenv("LVS_OFFLINE", "true")
    monkeypatch.setenv("LVS_SERVER_PORT", "9090")
    monkeypatch.setenv("LVS_THREADS", "12")

    sm = SettingsManager(config_path=cfg_file)
    cfg = sm.config

    assert cfg.default_model == "whisper-large-v3-turbo"
    assert cfg.offline is True
    assert cfg.server_port == 9090
    assert cfg.threads == 12
