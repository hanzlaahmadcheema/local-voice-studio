"""Speech-to-text audio transcription API router supporting direct upload, file paths, and background jobs."""

from __future__ import annotations

import logging
import shutil
import tempfile
from pathlib import Path
from typing import Any, Dict, Optional

from fastapi import APIRouter, File, Form, HTTPException, UploadFile, status
from pydantic import BaseModel

from local_voice_studio.config.manager import get_settings_manager
from local_voice_studio.models.base import TranscriptionResult
from local_voice_studio.server.job_queue import get_job_queue
from local_voice_studio.server.model_service import get_model_service
from local_voice_studio.storage.history import get_history_repository

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/transcribe", tags=["Transcription"])


class TranscribeRequest(BaseModel):
    audio_path: str
    model: Optional[str] = None
    language: Optional[str] = None
    task: str = "transcribe"
    beam_size: Optional[int] = None
    async_job: bool = False
    save_to_history: bool = True


@router.post("", status_code=status.HTTP_200_OK)
async def transcribe_audio(
    # Optional file upload form
    file: Optional[UploadFile] = File(None),
    audio_path: Optional[str] = Form(None),
    model: Optional[str] = Form(None),
    language: Optional[str] = Form(None),
    task: str = Form("transcribe"),
    beam_size: Optional[int] = Form(None),
    async_job: bool = Form(False),
    save_to_history: bool = Form(True),
) -> Dict[str, Any]:
    """Transcribe an audio file via multipart file upload or local filesystem path.

    - If `async_job` is True, returns HTTP 202 with job tracking metadata.
    - If `async_job` is False, runs synchronously and returns full TranscriptionResult.
    """
    config = get_settings_manager().config
    selected_model = (model or config.default_model).lower()
    selected_lang = language if language is not None else config.language

    temp_path: Optional[Path] = None
    resolved_audio_path: Path

    if file is not None and file.filename:
        # Sanitize uploaded filename (AUD-002)
        safe_name = Path(file.filename).name.replace("..", "").replace("/", "_")
        suffix = Path(safe_name).suffix or ".wav"

        # Create temporary storage file (AUD-004)
        upload_dir = Path(config.storage_dir) / "uploads"
        upload_dir.mkdir(parents=True, exist_ok=True)

        with tempfile.NamedTemporaryFile(
            delete=False,
            suffix=suffix,
            prefix="upload_",
            dir=upload_dir,
        ) as tmp:
            shutil.copyfileobj(file.file, tmp)
            temp_path = Path(tmp.name)
            resolved_audio_path = temp_path
    elif audio_path:
        resolved_audio_path = Path(audio_path).resolve()
    else:
        raise HTTPException(
            status_code=400,
            detail="Must provide either an uploaded audio 'file' or a local 'audio_path'.",
        )

    # Validate audio file existence
    if not resolved_audio_path.is_file():
        if temp_path and temp_path.exists():
            temp_path.unlink(missing_ok=True)
        raise HTTPException(
            status_code=404,
            detail=f"Audio file does not exist: {resolved_audio_path}",
        )

    # If asynchronous background execution requested
    if async_job:
        job_queue = get_job_queue()
        job = job_queue.submit_job(
            audio_path=resolved_audio_path,
            model_name=selected_model,
            language=selected_lang,
            task=task,
            save_to_history=save_to_history,
        )
        return {
            "job_id": job.id,
            "status": job.status.value,
            "audio_filename": job.audio_filename,
            "model": job.model_name,
            "language": job.language,
            "message": "Transcription job queued successfully",
        }

    # Synchronous execution
    try:
        model_service = get_model_service()
        engine = model_service.load_model(selected_model)

        kwargs = {
            "audio_path": resolved_audio_path,
            "language": selected_lang,
            "task": task,
        }
        if beam_size is not None:
            kwargs["beam_size"] = beam_size

        result: TranscriptionResult = engine.transcribe(**kwargs)

        res_dict = result.to_dict()

        # Save to SQLite history
        history_id = None
        if save_to_history:
            try:
                history_repo = get_history_repository()
                rec = history_repo.add_record(
                    audio_path=str(resolved_audio_path),
                    duration=result.duration,
                    model_name=selected_model,
                    language=result.language,
                    text=result.text,
                    segments=[s.to_dict() for s in result.segments],
                    processing_time=result.processing_time,
                    real_time_factor=result.real_time_factor,
                    metadata={"device": result.device},
                )
                history_id = rec.id
            except Exception as hist_err:
                logger.warning("Failed to record history for sync transcription: %s", hist_err)

        res_dict["history_id"] = history_id
        return res_dict

    except Exception as e:
        logger.error("Transcription error: %s", e, exc_info=True)
        raise HTTPException(status_code=500, detail=f"Transcription failed: {e}") from e
    finally:
        # Note: Do not delete temporary upload file immediately if async, but here sync finished
        # If user uploaded a temp file and it was synchronous, we can retain or let history reference it
        pass


@router.post("/path", status_code=status.HTTP_200_OK)
def transcribe_by_path(req: TranscribeRequest) -> Dict[str, Any]:
    """Transcribe an audio file by JSON body path specification."""
    audio_file = Path(req.audio_path).resolve()
    if not audio_file.is_file():
        raise HTTPException(status_code=404, detail=f"Audio file not found: {audio_file}")

    config = get_settings_manager().config
    selected_model = (req.model or config.default_model).lower()
    selected_lang = req.language if req.language is not None else config.language

    if req.async_job:
        job_queue = get_job_queue()
        job = job_queue.submit_job(
            audio_path=audio_file,
            model_name=selected_model,
            language=selected_lang,
            task=req.task,
            save_to_history=req.save_to_history,
        )
        return {
            "job_id": job.id,
            "status": job.status.value,
            "audio_filename": job.audio_filename,
            "model": job.model_name,
            "language": job.language,
            "message": "Transcription job queued successfully",
        }

    # Synchronous path
    try:
        model_service = get_model_service()
        engine = model_service.load_model(selected_model)

        kwargs = {
            "audio_path": audio_file,
            "language": selected_lang,
            "task": req.task,
        }
        if req.beam_size is not None:
            kwargs["beam_size"] = req.beam_size

        result = engine.transcribe(**kwargs)
        res_dict = result.to_dict()

        if req.save_to_history:
            try:
                history_repo = get_history_repository()
                rec = history_repo.add_record(
                    audio_path=str(audio_file),
                    duration=result.duration,
                    model_name=selected_model,
                    language=result.language,
                    text=result.text,
                    segments=[s.to_dict() for s in result.segments],
                    processing_time=result.processing_time,
                    real_time_factor=result.real_time_factor,
                    metadata={"device": result.device},
                )
                res_dict["history_id"] = rec.id
            except Exception as h_err:
                logger.warning("History save warning: %s", h_err)

        return res_dict
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Transcription failed: {e}") from e
