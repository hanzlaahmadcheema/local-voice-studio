"""Server-side audio recording control API router."""

from __future__ import annotations

from typing import Any, Dict, Optional, Union
from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from local_voice_studio.config.manager import get_settings_manager
from local_voice_studio.core.recorder import AudioRecorderError
from local_voice_studio.server.record_service import get_record_service

router = APIRouter(prefix="/record", tags=["Recording"])


class StartRecordRequest(BaseModel):
    device: Optional[Union[int, str]] = None
    sample_rate: Optional[int] = None
    channels: Optional[int] = None
    backend: Optional[str] = None
    model: Optional[str] = None


class SetLiveModelRequest(BaseModel):
    model: str


class StopRecordRequest(BaseModel):
    output_path: Optional[str] = None
    format: str = "wav"


@router.get("/status")
def get_record_status() -> Dict[str, Any]:
    """Get current recorder state (idle, recording, paused, stopped), duration, and VU levels."""
    service = get_record_service()
    return service.get_status()


@router.get("/model")
def get_live_model() -> Dict[str, Any]:
    """Get the active model key configured for live streaming transcription."""
    service = get_record_service()
    return {"model": service.live_transcriber.active_model_key}


@router.post("/model")
def set_live_model(req: SetLiveModelRequest) -> Dict[str, Any]:
    """Set the active model key used for live streaming transcription."""
    service = get_record_service()
    service.live_transcriber.set_model(req.model)
    return {"success": True, "model": service.live_transcriber.active_model_key}


@router.post("/start")
def start_recording(req: Optional[StartRecordRequest] = None) -> Dict[str, Any]:
    """Start audio recording using system audio capture backend."""
    service = get_record_service()
    try:
        device = req.device if req else None
        sample_rate = req.sample_rate if req else None
        channels = req.channels if req else None
        backend = req.backend if req else None
        model = req.model if req else None

        return service.start_recording(
            device=device,
            sample_rate=sample_rate,
            channels=channels,
            backend=backend,
            model=model,
        )
    except AudioRecorderError as are:
        raise HTTPException(status_code=400, detail=str(are)) from are
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to start recording: {e}") from e


@router.post("/pause")
def pause_recording() -> Dict[str, Any]:
    """Pause an active recording session."""
    service = get_record_service()
    try:
        return service.pause_recording()
    except AudioRecorderError as are:
        raise HTTPException(status_code=400, detail=str(are)) from are


@router.post("/resume")
def resume_recording() -> Dict[str, Any]:
    """Resume a paused recording session."""
    service = get_record_service()
    try:
        return service.resume_recording()
    except AudioRecorderError as are:
        raise HTTPException(status_code=400, detail=str(are)) from are


@router.post("/stop")
def stop_recording(req: Optional[StopRecordRequest] = None) -> Dict[str, Any]:
    """Stop active recording session and save audio file to disk."""
    service = get_record_service()
    try:
        output_path = req.output_path if req else None
        fmt = req.format if req else "wav"

        # AUD-008: Sanitize and strictly enforce containment of output_path within config.recordings_dir
        if output_path is not None:
            config = get_settings_manager().config
            recordings_dir = Path(config.recordings_dir).resolve()
            candidate = Path(output_path)
            resolved = candidate.resolve() if candidate.is_absolute() else (recordings_dir / candidate).resolve()
            if not resolved.is_relative_to(recordings_dir):
                raise HTTPException(
                    status_code=400,
                    detail=f"Security violation: output_path must reside within recordings_dir ({recordings_dir})",
                )
            output_path = str(resolved)

        return service.stop_recording(output_path=output_path, format=fmt)
    except HTTPException:
        raise
    except AudioRecorderError as are:
        raise HTTPException(status_code=400, detail=str(are)) from are
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to stop recording: {e}") from e
