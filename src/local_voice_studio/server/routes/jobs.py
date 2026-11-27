"""Asynchronous transcription job management and status query API router."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Query

from local_voice_studio.server.job_queue import JobStatus, get_job_queue

router = APIRouter(prefix="/jobs", tags=["Jobs"])


@router.get("")
def list_jobs(
    limit: int = Query(50, ge=1, le=500),
    status: Optional[str] = Query(None, description="Filter by status: queued, processing, completed, failed, cancelled"),
) -> List[Dict[str, Any]]:
    """List transcription jobs in descending order of submission."""
    queue = get_job_queue()
    jobs = queue.list_jobs(limit=limit, status=status)
    return [j.to_dict() for j in jobs]


@router.get("/{job_id}")
def get_job(job_id: str) -> Dict[str, Any]:
    """Retrieve full status, progress, and result for a specific transcription job."""
    queue = get_job_queue()
    job = queue.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found")
    return job.to_dict()


@router.post("/{job_id}/cancel")
def cancel_job(job_id: str) -> Dict[str, Any]:
    """Cancel a queued or currently executing transcription job."""
    queue = get_job_queue()
    success = queue.cancel_job(job_id)
    if not success:
        job = queue.get_job(job_id)
        if not job:
            raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found")
        raise HTTPException(status_code=400, detail=f"Job '{job_id}' cannot be cancelled (status: {job.status.value})")

    return {
        "success": True,
        "job_id": job_id,
        "status": JobStatus.CANCELLED.value,
        "message": "Job cancelled successfully",
    }


@router.delete("")
def clear_finished_jobs() -> Dict[str, Any]:
    """Clear completed, failed, or cancelled jobs from memory."""
    queue = get_job_queue()
    cleared = queue.clear_finished_jobs()
    return {
        "success": True,
        "cleared_count": cleared,
    }
