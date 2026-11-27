"""Transcription history repository query, full-text search, and export API router."""

from __future__ import annotations

from typing import Any, Dict, Optional

from fastapi import APIRouter, HTTPException, Query, Response

from local_voice_studio.storage.history import get_history_repository

router = APIRouter(prefix="/history", tags=["History"])


@router.get("")
def list_history(
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    model: Optional[str] = Query(None),
    language: Optional[str] = Query(None),
) -> Dict[str, Any]:
    """List historical transcription records with pagination and filters."""
    repo = get_history_repository()
    total = repo.count_records(model=model, language=language)
    records = repo.list_records(limit=limit, offset=offset, model=model, language=language)
    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "records": [r.to_dict() for r in records],
    }


@router.get("/search")
def search_history(
    q: str = Query(..., min_length=1, description="Keywords to search in transcripts or filenames"),
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
) -> Dict[str, Any]:
    """Full-text search past transcriptions using SQLite FTS5."""
    repo = get_history_repository()
    records = repo.search_records(query=q, limit=limit, offset=offset)
    return {
        "query": q,
        "count": len(records),
        "records": [r.to_dict() for r in records],
    }


@router.get("/{record_id}")
def get_history_record(record_id: str) -> Dict[str, Any]:
    """Retrieve full transcription details for a specific history record."""
    repo = get_history_repository()
    rec = repo.get_record(record_id)
    if not rec:
        raise HTTPException(status_code=404, detail=f"History record '{record_id}' not found")
    return rec.to_dict()


@router.get("/{record_id}/export")
def export_history_record(
    record_id: str,
    format: str = Query("json", description="Target format: txt, srt, vtt, json"),
) -> Response:
    """Export a historical transcript formatted as TXT, SRT, WebVTT, or JSON."""
    repo = get_history_repository()
    fmt = format.lower().lstrip(".")

    try:
        content = repo.export_record(record_id, format=fmt)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"History record '{record_id}' not found")
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve)) from ve

    media_types = {
        "txt": "text/plain; charset=utf-8",
        "srt": "text/plain; charset=utf-8",
        "vtt": "text/vtt; charset=utf-8",
        "json": "application/json; charset=utf-8",
    }
    media_type = media_types.get(fmt, "text/plain; charset=utf-8")

    rec = repo.get_record(record_id)
    stem = rec.audio_filename if rec else f"transcript_{record_id}"

    return Response(
        content=content,
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{stem}.{fmt}"',
        },
    )


@router.delete("/{record_id}")
def delete_history_record(record_id: str) -> Dict[str, Any]:
    """Delete a transcription record from history."""
    repo = get_history_repository()
    success = repo.delete_record(record_id)
    if not success:
        raise HTTPException(status_code=404, detail=f"History record '{record_id}' not found")
    return {
        "success": True,
        "deleted_id": record_id,
        "message": "Record deleted successfully",
    }


@router.delete("")
def clear_history() -> Dict[str, Any]:
    """Delete all transcription history records."""
    repo = get_history_repository()
    count = repo.clear_history()
    return {
        "success": True,
        "deleted_count": count,
        "message": "History cleared successfully",
    }
