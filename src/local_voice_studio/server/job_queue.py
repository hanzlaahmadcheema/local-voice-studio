"""Thread-safe asynchronous transcription job queue with progress callbacks and state tracking."""

from __future__ import annotations

import datetime
import enum
import logging
import queue
import threading
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Union

from local_voice_studio.config.manager import get_settings_manager
from local_voice_studio.models.base import TranscriptionResult
from local_voice_studio.server.model_service import get_model_service
from local_voice_studio.storage.history import get_history_repository

logger = logging.getLogger(__name__)


class JobStatus(str, enum.Enum):
    """Lifecycle states of a background transcription job."""
    QUEUED = "queued"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass
class TranscriptionJob:
    """Represents a discrete transcription task in the job queue."""
    id: str
    audio_path: str
    audio_filename: str
    model_name: str
    language: Optional[str] = None
    task: str = "transcribe"
    status: JobStatus = JobStatus.QUEUED
    progress: float = 0.0
    progress_message: str = "Job queued"
    created_at: str = field(default_factory=lambda: datetime.datetime.now(datetime.timezone.utc).isoformat())
    started_at: Optional[str] = None
    completed_at: Optional[str] = None
    result: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    history_id: Optional[str] = None
    save_to_history: bool = True

    def to_dict(self) -> Dict[str, Any]:
        """Convert job state to dictionary."""
        d = asdict(self)
        d["status"] = self.status.value
        return d


class JobQueue:
    """Thread-safe queue manager executing transcription jobs asynchronously."""

    def __init__(self, max_concurrent: int = 1):
        self._jobs: Dict[str, TranscriptionJob] = {}
        self._lock = threading.RLock()
        self._work_queue: queue.Queue[str] = queue.Queue()
        self._listeners: List[Callable[[TranscriptionJob], None]] = []
        self._running = False
        self._worker_threads: List[threading.Thread] = []
        self._max_concurrent = max(1, max_concurrent)
        self.start()

    def add_listener(self, listener: Callable[[TranscriptionJob], None]) -> None:
        """Register a callback invoked whenever any job progress or status updates."""
        with self._lock:
            if listener not in self._listeners:
                self._listeners.append(listener)

    def remove_listener(self, listener: Callable[[TranscriptionJob], None]) -> None:
        """Unregister an event listener."""
        with self._lock:
            if listener in self._listeners:
                self._listeners.remove(listener)

    def _notify(self, job: TranscriptionJob) -> None:
        """Notify all listeners of job change."""
        with self._lock:
            listeners = list(self._listeners)
        for listener in listeners:
            try:
                listener(job)
            except Exception as e:
                logger.debug("Error in job listener notification: %s", e)

    def start(self) -> None:
        """Start worker threads."""
        with self._lock:
            if self._running:
                return
            self._running = True
            for i in range(self._max_concurrent):
                t = threading.Thread(
                    target=self._worker_loop,
                    name=f"JobQueueWorker-{i}",
                    daemon=True,
                )
                t.start()
                self._worker_threads.append(t)

    def stop(self) -> None:
        """Stop worker threads."""
        with self._lock:
            self._running = False
            # Put poison pills into queue
            for _ in self._worker_threads:
                self._work_queue.put("__STOP__")
            self._worker_threads.clear()

    def submit_job(
        self,
        audio_path: Union[str, Path],
        model_name: Optional[str] = None,
        language: Optional[str] = None,
        task: str = "transcribe",
        save_to_history: bool = True,
    ) -> TranscriptionJob:
        """Create and enqueue a new transcription job."""
        path = Path(audio_path).resolve()
        config = get_settings_manager().config
        chosen_model = (model_name or config.default_model).lower()
        chosen_lang = language if language is not None else config.language

        job_id = str(uuid.uuid4())
        job = TranscriptionJob(
            id=job_id,
            audio_path=str(path),
            audio_filename=path.name,
            model_name=chosen_model,
            language=chosen_lang,
            task=task,
            status=JobStatus.QUEUED,
            progress=0.0,
            progress_message="Job queued",
            save_to_history=save_to_history,
        )

        with self._lock:
            self._jobs[job_id] = job
            self._work_queue.put(job_id)

        self._notify(job)
        return job

    def get_job(self, job_id: str) -> Optional[TranscriptionJob]:
        """Fetch job by ID."""
        with self._lock:
            return self._jobs.get(job_id)

    def list_jobs(
        self,
        limit: int = 50,
        status: Optional[Union[JobStatus, str]] = None,
    ) -> List[TranscriptionJob]:
        """List jobs sorted by creation time descending."""
        with self._lock:
            jobs = list(self._jobs.values())

        if status:
            target_status = status.value if isinstance(status, JobStatus) else str(status).lower()
            jobs = [j for j in jobs if j.status.value == target_status]

        # Sort reverse chronological
        jobs.sort(key=lambda j: j.created_at, reverse=True)
        return jobs[:max(1, limit)]

    def cancel_job(self, job_id: str) -> bool:
        """Cancel a queued or processing job."""
        with self._lock:
            job = self._jobs.get(job_id)
            if not job:
                return False

            if job.status in (JobStatus.COMPLETED, JobStatus.FAILED, JobStatus.CANCELLED):
                return False

            job.status = JobStatus.CANCELLED
            job.progress_message = "Job cancelled by user"
            job.completed_at = datetime.datetime.now(datetime.timezone.utc).isoformat()

        self._notify(job)
        return True

    def clear_finished_jobs(self) -> int:
        """Clear completed, failed, or cancelled jobs from memory."""
        with self._lock:
            to_remove = [
                jid for jid, j in self._jobs.items()
                if j.status in (JobStatus.COMPLETED, JobStatus.FAILED, JobStatus.CANCELLED)
            ]
            for jid in to_remove:
                del self._jobs[jid]
            return len(to_remove)

    def _worker_loop(self) -> None:
        """Background worker thread routine pulling jobs from queue."""
        while self._running:
            try:
                job_id = self._work_queue.get(timeout=1.0)
            except queue.Empty:
                continue

            if job_id == "__STOP__" or not self._running:
                break

            with self._lock:
                job = self._jobs.get(job_id)

            if not job or job.status == JobStatus.CANCELLED:
                self._work_queue.task_done()
                continue

            # Process job
            self._execute_job(job)
            self._work_queue.task_done()

    def _execute_job(self, job: TranscriptionJob) -> None:
        """Execute model inference for a single job with progress reporting."""
        with self._lock:
            job.status = JobStatus.PROCESSING
            job.started_at = datetime.datetime.now(datetime.timezone.utc).isoformat()
            job.progress = 5.0
            job.progress_message = f"Loading model {job.model_name}..."

        self._notify(job)

        def _progress_cb(pct: float, msg: str) -> None:
            with self._lock:
                if job.status == JobStatus.CANCELLED:
                    return
                job.progress = round(float(pct), 1)
                job.progress_message = str(msg)
            self._notify(job)

        try:
            model_service = get_model_service()
            engine = model_service.load_model(job.model_name)

            with self._lock:
                if job.status == JobStatus.CANCELLED:
                    return
                job.progress = 20.0
                job.progress_message = f"Transcribing {job.audio_filename}..."
            self._notify(job)

            # Perform transcription
            result: TranscriptionResult = engine.transcribe(
                audio_path=job.audio_path,
                language=job.language,
                task=job.task,
                progress_callback=_progress_cb,
            )

            with self._lock:
                if job.status == JobStatus.CANCELLED:
                    return

                res_dict = result.to_dict()
                job.result = res_dict
                job.progress = 100.0
                job.progress_message = "Transcription completed"
                job.status = JobStatus.COMPLETED
                job.completed_at = datetime.datetime.now(datetime.timezone.utc).isoformat()

            # Save to SQLite history if requested
            if job.save_to_history:
                try:
                    history_repo = get_history_repository()
                    rec = history_repo.add_record(
                        audio_path=job.audio_path,
                        duration=result.duration,
                        model_name=job.model_name,
                        language=result.language,
                        text=result.text,
                        segments=[s.to_dict() for s in result.segments],
                        processing_time=result.processing_time,
                        real_time_factor=result.real_time_factor,
                        metadata={"job_id": job.id, "device": result.device},
                    )
                    job.history_id = rec.id
                except Exception as hist_err:
                    logger.warning("Failed to save job %s to history: %s", job.id, hist_err)

            self._notify(job)

        except Exception as e:
            logger.error("Job %s execution failed: %s", job.id, e, exc_info=True)
            with self._lock:
                if job.status != JobStatus.CANCELLED:
                    job.status = JobStatus.FAILED
                    job.error = str(e)
                    job.progress_message = f"Failed: {e}"
                    job.completed_at = datetime.datetime.now(datetime.timezone.utc).isoformat()
            self._notify(job)


_global_job_queue: Optional[JobQueue] = None
_queue_lock = threading.Lock()


def get_job_queue() -> JobQueue:
    """Retrieve or initialize the global JobQueue instance."""
    global _global_job_queue
    with _queue_lock:
        if _global_job_queue is None:
            _global_job_queue = JobQueue()
        return _global_job_queue
