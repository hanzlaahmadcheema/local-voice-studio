"""Model catalog, download, and memory lifecycle API router."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from local_voice_studio.models.base import MODEL_CATALOG
from local_voice_studio.server.model_service import get_model_service

router = APIRouter(prefix="/models", tags=["Models"])


class LoadModelRequest(BaseModel):
    model_key: str
    device: Optional[str] = None
    compute_type: Optional[str] = None
    offline: Optional[bool] = None


class DownloadModelRequest(BaseModel):
    model_key: str


@router.get("")
def list_models() -> List[Dict[str, Any]]:
    """List all models in catalog along with download and in-memory residency status."""
    service = get_model_service()
    return service.get_catalog_with_status()


@router.get("/{model_key}")
def get_model(model_key: str) -> Dict[str, Any]:
    """Retrieve metadata and status for a specific model key."""
    service = get_model_service()
    clean_key = model_key.lower()
    meta = MODEL_CATALOG.get(clean_key)
    if not meta:
        raise HTTPException(status_code=404, detail=f"Model '{model_key}' not found in catalog")

    downloaded = service.is_downloaded(clean_key)
    loaded = (service.is_loaded and service.current_model_key == clean_key)

    return {
        "key": meta.key,
        "name": meta.name,
        "family": meta.family,
        "parameters": meta.parameters,
        "size_mb": meta.size_mb,
        "languages": meta.languages,
        "recommended_device": meta.recommended_device,
        "description": meta.description,
        "license": meta.license,
        "hf_repo_id": meta.hf_repo_id,
        "downloaded": downloaded,
        "loaded": loaded,
    }


@router.post("/load")
def load_model(req: LoadModelRequest) -> Dict[str, Any]:
    """Load model weights into host RAM or GPU VRAM."""
    service = get_model_service()
    try:
        engine = service.load_model(
            model_key=req.model_key,
            device=req.device,
            compute_type=req.compute_type,
            offline=req.offline,
        )
        return {
            "success": True,
            "model_key": req.model_key,
            "device": engine.device,
            "compute_type": engine.compute_type,
            "is_loaded": engine.is_loaded,
        }
    except FileNotFoundError as fnf:
        raise HTTPException(status_code=404, detail=str(fnf)) from fnf
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to load model '{req.model_key}': {e}") from e


@router.post("/unload")
def unload_model() -> Dict[str, Any]:
    """Release allocated model weights and free hardware memory."""
    service = get_model_service()
    prev_key = service.current_model_key
    service.unload_model()
    return {
        "success": True,
        "unloaded_model": prev_key,
        "is_loaded": False,
    }


@router.post("/download")
def download_model(req: DownloadModelRequest) -> Dict[str, Any]:
    """Download model weights from remote repository to local cache."""
    service = get_model_service()
    try:
        service.download_model(req.model_key)
        return {
            "success": True,
            "model_key": req.model_key,
            "status": "ready",
            "message": f"Model '{req.model_key}' downloaded and cached locally.",
        }
    except KeyError as ke:
        raise HTTPException(status_code=404, detail=str(ke)) from ke
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Download failed for '{req.model_key}': {e}") from e
