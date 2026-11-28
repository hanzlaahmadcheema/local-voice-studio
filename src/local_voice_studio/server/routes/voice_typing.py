"""FastAPI route endpoints for System-Wide Voice Typing controls."""

from __future__ import annotations

import logging
import threading
from typing import Any, Dict

from fastapi import APIRouter

from local_voice_studio.voice_typing.service import get_voice_typing_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/voice-typing", tags=["Voice Typing"])


@router.post("/toggle")
def toggle_voice_typing() -> Dict[str, Any]:
    """Toggle voice typing dictation on or off."""
    service = get_voice_typing_service()
    service.toggle()
    return {
        "status": "ok",
        "action": "toggled",
        "state": service.state.value,
    }


@router.post("/start")
def start_voice_typing() -> Dict[str, Any]:
    """Start voice typing microphone listening."""
    service = get_voice_typing_service()
    service.start_listening()
    return {
        "status": "ok",
        "action": "started",
        "state": service.state.value,
    }


@router.post("/stop")
def stop_voice_typing() -> Dict[str, Any]:
    """Stop voice typing microphone listening and trigger transcription."""
    service = get_voice_typing_service()
    threading.Thread(target=service.stop_and_transcribe, daemon=True).start()
    return {
        "status": "ok",
        "action": "stopping",
        "state": service.state.value,
    }


@router.get("/status")
def get_voice_typing_status() -> Dict[str, Any]:
    """Retrieve current voice typing engine status, model, and active language."""
    service = get_voice_typing_service()
    return {
        "status": "ok",
        "state": service.state.value,
        "model": service.model_key,
        "language": service.language or "auto",
        "error": service.error_message,
    }
