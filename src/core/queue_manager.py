"""Centralized background processing queue with pause, cancel, retry, and history recording."""

import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Callable, Optional, List

from PySide6.QtCore import QObject, Signal

from src.core.logger import logger
from src.core.settings import Settings


class JobStatus(str, Enum):
    QUEUED = "Queued"
    RUNNING = "Running"
    PAUSED = "Paused"
    COMPLETED = "Completed"
    FAILED = "Failed"
    CANCELLED = "Cancelled"


@dataclass
class JobContext:
    """Passed to job worker functions so they can report progress and support pause/cancel."""
    job_id: str
    _cancel_event: threading.Event = field(default_factory=threading.Event)
    _pause_event: threading.Event = field(default_factory=threading.Event)
    _on_progress: Optional[Callable[[float, str, str], None]] = None
    _active_process: Optional[object] = None

    def __post_init__(self):
        self._pause_event.set()  # set means NOT paused

    def attach_process(self, proc):
        """Attach an FFmpegProcess (or similar object with pause/resume/cancel)."""
        self._active_process = proc

    def report(self, progress: float, speed: str = "—", eta: str = "--:--"):
        if self._on_progress:
            self._on_progress(progress, speed, eta)

    def is_cancelled(self) -> bool:
        return self._cancel_event.is_set()

    def wait_if_paused(self):
        self._pause_event.wait()
        if self._cancel_event.is_set():
            raise InterruptedError("Operation cancelled by user.")

    def check_cancelled(self):
        self.wait_if_paused()


@dataclass
class QueueJob:
    id: str
    title: str
    tool_name: str
    input_path: str
    output_path: str
    worker_fn: Callable[[JobContext], Optional[str]]
    status: JobStatus = JobStatus.QUEUED
    progress: float = 0.0
    speed: str = "—"
    eta: str = "--:--"
    error: str = ""
    details: str = ""
    created_at: str = field(default_factory=lambda: datetime.now().strftime("%H:%M:%S"))
    ctx: Optional[JobContext] = None


class ProcessingQueue(QObject):
    """Singleton processing queue running jobs in background threads."""

    job_added = Signal(str)
    job_updated = Signal(str)
    job_finished = Signal(str, bool, str)  # job_id, success, message
    queue_changed = Signal()

    _instance = None

    @classmethod
    def instance(cls) -> "ProcessingQueue":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def __init__(self):
        super().__init__()
        self._jobs: List[QueueJob] = []
        self._lock = threading.Lock()
        self._running_count = 0
        self._dispatch_lock = threading.Lock()

    def jobs(self) -> List[QueueJob]:
        with self._lock:
            return list(self._jobs)

    def get_job(self, job_id: str) -> Optional[QueueJob]:
        with self._lock:
            for j in self._jobs:
                if j.id == job_id:
                    return j
        return None

    def active_output_paths(self) -> set:
        with self._lock:
            return {
                str(Path(j.output_path).resolve())
                for j in self._jobs
                if j.output_path and j.status in (JobStatus.QUEUED, JobStatus.RUNNING, JobStatus.PAUSED)
            }

    def stats(self) -> dict:
        with self._lock:
            total = len(self._jobs)
            running = sum(1 for j in self._jobs if j.status in (JobStatus.RUNNING, JobStatus.PAUSED))
            queued = sum(1 for j in self._jobs if j.status == JobStatus.QUEUED)
            completed = sum(1 for j in self._jobs if j.status == JobStatus.COMPLETED)
            failed = sum(1 for j in self._jobs if j.status == JobStatus.FAILED)
            return {
                "total": total,
                "running": running,
                "queued": queued,
                "completed": completed,
                "failed": failed,
            }

    def enqueue(
        self,
        title: str,
        tool_name: str,
        input_path: str,
        output_path: str,
        worker_fn: Callable[[JobContext], Optional[str]],
    ) -> str:
        job_id = str(uuid.uuid4())[:8]
        job = QueueJob(
            id=job_id,
            title=title,
            tool_name=tool_name,
            input_path=str(input_path or ""),
            output_path=str(output_path or ""),
            worker_fn=worker_fn,
        )
        with self._lock:
            self._jobs.insert(0, job)
        self.job_added.emit(job_id)
        self.queue_changed.emit()
        self._schedule_next()
        return job_id

    def pause_job(self, job_id: str):
        with self._lock:
            job = next((j for j in self._jobs if j.id == job_id), None)
            if not job or job.status != JobStatus.RUNNING or not job.ctx:
                return
            ctx = job.ctx
            ctx._pause_event.clear()
            proc = ctx._active_process
            job.status = JobStatus.PAUSED
        if proc and hasattr(proc, "pause"):
            proc.pause()
        self.job_updated.emit(job_id)
        self.queue_changed.emit()

    def resume_job(self, job_id: str):
        with self._lock:
            job = next((j for j in self._jobs if j.id == job_id), None)
            if not job or job.status != JobStatus.PAUSED or not job.ctx:
                return
            ctx = job.ctx
            proc = ctx._active_process
            job.status = JobStatus.RUNNING
        if proc and hasattr(proc, "resume"):
            proc.resume()
        ctx._pause_event.set()
        self.job_updated.emit(job_id)
        self.queue_changed.emit()

    def cancel_job(self, job_id: str):
        proc = None
        emit_queued_cancel = False
        with self._lock:
            job = next((j for j in self._jobs if j.id == job_id), None)
            if not job:
                return
            if job.status == JobStatus.QUEUED:
                job.status = JobStatus.CANCELLED
                emit_queued_cancel = True
            elif job.status in (JobStatus.RUNNING, JobStatus.PAUSED) and job.ctx:
                job.ctx._cancel_event.set()
                job.ctx._pause_event.set()
                proc = job.ctx._active_process
        if emit_queued_cancel:
            self.job_updated.emit(job_id)
            self.queue_changed.emit()
        elif proc and hasattr(proc, "cancel"):
            proc.cancel()

    def retry_job(self, job_id: str):
        with self._lock:
            job = next((j for j in self._jobs if j.id == job_id), None)
            if not job or job.status not in (JobStatus.FAILED, JobStatus.CANCELLED):
                return
            job.status = JobStatus.QUEUED
            job.progress = 0.0
            job.speed = "—"
            job.eta = "--:--"
            job.error = ""
        self.job_updated.emit(job_id)
        self.queue_changed.emit()
        self._schedule_next()

    def clear_finished(self):
        with self._lock:
            self._jobs = [
                j for j in self._jobs
                if j.status in (JobStatus.QUEUED, JobStatus.RUNNING, JobStatus.PAUSED)
            ]
        self.queue_changed.emit()

    def _schedule_next(self):
        with self._dispatch_lock:
            parallel = Settings().get_bool("queue_parallel", False)
            max_workers = 2 if parallel else 1
            while self._running_count < max_workers:
                next_job = None
                with self._lock:
                    # Pick oldest queued job (list is newest-first)
                    for j in reversed(self._jobs):
                        if j.status == JobStatus.QUEUED:
                            next_job = j
                            j.status = JobStatus.RUNNING
                            break
                if not next_job:
                    break
                self._running_count += 1
                t = threading.Thread(target=self._run_job, args=(next_job,), daemon=True)
                t.start()

    def _run_job(self, job: QueueJob):
        ctx = JobContext(job_id=job.id)

        def _on_progress(pct: float, speed: str, eta: str):
            with self._lock:
                job.progress = max(0.0, min(100.0, pct))
                job.speed = speed
                job.eta = eta
            self.job_updated.emit(job.id)

        ctx._on_progress = _on_progress
        with self._lock:
            job.ctx = ctx
        self.job_updated.emit(job.id)
        self.queue_changed.emit()

        success = False
        msg = ""
        try:
            res_msg = job.worker_fn(ctx)
            with self._lock:
                if ctx.is_cancelled():
                    job.status = JobStatus.CANCELLED
                    msg = "Cancelled by user"
                else:
                    job.status = JobStatus.COMPLETED
                    job.progress = 100.0
                    job.eta = "00:00"
                    job.details = res_msg or "Done"
                    msg = job.details
                    success = True
        except InterruptedError:
            with self._lock:
                job.status = JobStatus.CANCELLED
                msg = "Cancelled by user"
        except Exception as exc:
            logger.exception("Job %s (%s) failed", job.id, job.title)
            with self._lock:
                job.status = JobStatus.FAILED
                job.error = str(exc)
                msg = str(exc)
        finally:
            try:
                Settings().add_history(
                    tool=job.tool_name,
                    input_path=job.input_path,
                    output_path=job.output_path,
                    status=job.status.value,
                    details=msg[:500],
                )
            except Exception as h_exc:
                logger.warning("Could not write history: %s", h_exc)

            with self._dispatch_lock:
                self._running_count = max(0, self._running_count - 1)

            self.job_updated.emit(job.id)
            self.job_finished.emit(job.id, success, msg)
            self.queue_changed.emit()
            self._schedule_next()
