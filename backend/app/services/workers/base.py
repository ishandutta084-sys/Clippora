"""
Provider-independent worker dispatch abstraction.

Phase 9.1 introduces ``WorkerDispatcher`` so Clippora can dispatch clipping,
transcription, and rendering jobs through a single boundary while keeping
all local ThreadPoolExecutor execution intact and preparing for future
Redis / remote worker queues.
"""

from abc import ABC, abstractmethod
from concurrent.futures import Future
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Optional


class WorkerDispatchError(Exception):
    """Base exception for worker dispatch failures."""


class WorkerQueueFullError(WorkerDispatchError):
    """Raised when a worker queue is at capacity."""


class WorkerUnavailableError(WorkerDispatchError):
    """Raised when the requested worker backend is not running or unavailable."""


class WorkerConfigurationError(WorkerDispatchError):
    """Raised when WORKER_MODE is invalid or unsupported."""


@dataclass(frozen=True)
class WorkerDispatchResult:
    """Normalized response returned when a job is dispatched to a worker."""

    job_id: str
    task_kind: str  # "clipping" | "transcription" | "rendering" | "youtube_ingestion"
    worker_mode: str
    accepted: bool = True
    status: str = "queued"
    future: Optional[Future] = None


class WorkerDispatcher(ABC):
    """Provider-independent interface for managing and dispatching background jobs."""

    worker_mode: str = "abstract"

    @abstractmethod
    def start(self) -> None:
        """Start underlying worker pools or queue connections."""

    @abstractmethod
    def shutdown(self, wait: bool = True) -> None:
        """Gracefully shut down underlying worker pools or queue connections."""

    @abstractmethod
    def is_running(self, task_kind: Optional[str] = None) -> bool:
        """Return whether all workers (or a specific task_kind worker) are running."""

    @abstractmethod
    def dispatch_clipping_job(self, job_id: str) -> WorkerDispatchResult:
        """Dispatch a unified clipping job."""

    @abstractmethod
    def dispatch_transcription_job(
        self,
        job_id: str,
        video_id: str,
        video_path: Path,
        language: Optional[str] = None,
    ) -> WorkerDispatchResult:
        """Dispatch a standalone transcription job."""

    @abstractmethod
    def dispatch_rendering_job(self, job_id: str) -> WorkerDispatchResult:
        """Dispatch a batch rendering job."""

    @abstractmethod
    def dispatch_youtube_ingestion_job(self, job_id: str) -> WorkerDispatchResult:
        """Dispatch a persistent YouTube ingestion job."""

    @abstractmethod
    def dispatch_pending_youtube_ingestion_jobs(self) -> None:
        """Dispatch queued YouTube ingestion jobs after worker startup."""

    @abstractmethod
    def cancel_job(self, task_kind: str, job_id: str) -> bool:
        """Request cancellation of a running or queued job."""

    @abstractmethod
    def get_job_status(self, task_kind: str, job_id: str) -> Optional[Dict[str, Any]]:
        """Retrieve persistent job status metadata for ``task_kind`` and ``job_id``."""


class RemoteWorkerDispatcherStub(WorkerDispatcher):
    """
    Prepared interface stub for future Redis + remote CPU/GPU workers.

    Phase 9.1 intentionally leaves all remote queue and RPC calls unimplemented
    (no Redis connection, no Modal/RunPod deployment).
    """

    worker_mode = "remote"

    def _not_connected(self, op: str) -> NotImplementedError:
        return NotImplementedError(
            f"Remote worker operation '{op}' is not connected in Phase 9.1; "
            "configure WORKER_MODE=local."
        )

    def start(self) -> None:
        raise self._not_connected("start")

    def shutdown(self, wait: bool = True) -> None:
        raise self._not_connected("shutdown")

    def is_running(self, task_kind: Optional[str] = None) -> bool:
        return False

    def dispatch_clipping_job(self, job_id: str) -> WorkerDispatchResult:
        raise self._not_connected("dispatch_clipping_job")

    def dispatch_transcription_job(
        self,
        job_id: str,
        video_id: str,
        video_path: Path,
        language: Optional[str] = None,
    ) -> WorkerDispatchResult:
        raise self._not_connected("dispatch_transcription_job")

    def dispatch_rendering_job(self, job_id: str) -> WorkerDispatchResult:
        raise self._not_connected("dispatch_rendering_job")

    def dispatch_youtube_ingestion_job(self, job_id: str) -> WorkerDispatchResult:
        raise self._not_connected("dispatch_youtube_ingestion_job")

    def dispatch_pending_youtube_ingestion_jobs(self) -> None:
        raise self._not_connected("dispatch_pending_youtube_ingestion_jobs")

    def cancel_job(self, task_kind: str, job_id: str) -> bool:
        raise self._not_connected("cancel_job")

    def get_job_status(self, task_kind: str, job_id: str) -> Optional[Dict[str, Any]]:
        raise self._not_connected("get_job_status")
