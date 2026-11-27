"""Unified configuration management API router."""

from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, HTTPException

from local_voice_studio.config.manager import AppConfig, get_settings_manager

router = APIRouter(prefix="/config", tags=["Configuration"])


@router.get("", response_model=AppConfig)
def get_config() -> AppConfig:
    """Retrieve current persistent application configuration."""
    return get_settings_manager().get_config()


@router.put("", response_model=AppConfig)
def update_config(updates: Dict[str, Any]) -> AppConfig:
    """Update configuration settings, validate, and persist to ~/.config/local_voice_studio/config.json."""
    manager = get_settings_manager()
    try:
        updated = manager.update_config(updates)
        return updated
    except ValueError as val_err:
        raise HTTPException(status_code=422, detail=str(val_err)) from val_err
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Configuration update error: {e}") from e


@router.patch("", response_model=AppConfig)
def patch_config(updates: Dict[str, Any]) -> AppConfig:
    """Partially update configuration settings."""
    return update_config(updates)


@router.post("/reset", response_model=AppConfig)
def reset_config() -> AppConfig:
    """Reset configuration to initial defaults and persist."""
    return get_settings_manager().reset_config()
