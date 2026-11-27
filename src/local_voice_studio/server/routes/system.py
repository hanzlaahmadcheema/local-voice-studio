"""System information, hardware stats, and audio device enumeration API router."""

from __future__ import annotations

import os
import platform
import sys
from typing import Any, Dict, List

from fastapi import APIRouter
import psutil

from local_voice_studio import __version__
from local_voice_studio.config.manager import get_settings_manager

router = APIRouter(prefix="/system", tags=["System"])


@router.get("/health")
def get_health() -> Dict[str, Any]:
    """Lightweight health check endpoint."""
    return {
        "status": "ok",
        "service": "local-voice-studio",
        "version": __version__,
    }


@router.get("")
@router.get("/")
@router.get("/info")
def get_system_info() -> Dict[str, Any]:
    """Detailed hardware, operating system, and runtime information."""
    config = get_settings_manager().config

    # Detect CUDA support
    cuda_available = False
    cuda_device_name = None
    try:
        import torch
        cuda_available = torch.cuda.is_available()
        if cuda_available:
            cuda_device_name = torch.cuda.get_device_name(0)
    except Exception:
        pass

    # Gather memory stats
    mem = psutil.virtual_memory()

    return {
        "service": "local-voice-studio",
        "version": __version__,
        "platform": platform.platform(),
        "os": platform.system(),
        "python_version": sys.version.split()[0],
        "cpu_count": os.cpu_count() or 1,
        "cpu_percent": psutil.cpu_percent(interval=None),
        "memory": {
            "total_mb": round(mem.total / (1024 * 1024), 1),
            "available_mb": round(mem.available / (1024 * 1024), 1),
            "used_mb": round(mem.used / (1024 * 1024), 1),
            "used_percent": mem.percent,
        },
        "cuda": {
            "available": cuda_available,
            "device": cuda_device_name,
        },
        "audio": {
            "backend": config.audio_backend,
            "sample_rate": config.sample_rate,
            "channels": config.channels,
        },
        "air_gapped": True,
    }


@router.get("/devices")
def get_audio_devices() -> List[Dict[str, Any]]:
    """List available audio capture devices."""
    devices: List[Dict[str, Any]] = []

    try:
        import sounddevice as sd
        raw_devices = sd.query_devices()
        default_in = sd.default.device[0] if isinstance(sd.default.device, (list, tuple)) else sd.default.device

        for idx, d in enumerate(raw_devices):
            # Only include devices that support input channels
            if d.get("max_input_channels", 0) > 0:
                devices.append({
                    "id": idx,
                    "name": d.get("name", f"Device {idx}"),
                    "max_input_channels": d.get("max_input_channels", 1),
                    "default_samplerate": int(d.get("default_samplerate", 16000)),
                    "is_default": (idx == default_in),
                })
    except Exception:
        pass

    # Fallback simulated default device if no input devices were detected or bound
    if not devices:
        devices.append({
            "id": "default",
            "name": "System Default Microphone",
            "max_input_channels": 1,
            "default_samplerate": 16000,
            "is_default": True,
        })

    return devices
