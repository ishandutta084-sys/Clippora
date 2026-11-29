"""
Local in-process WorkerDispatcher implementation.

Delegates directly to Clippora's existing bounded ThreadPoolExecutor singletons:
- ``ClippingWorker`` (`clipping_orchestrator.py`)
- ``TranscriptionWorker`` (`transcription_worker.py`)
- ``RenderingWorker`` (`batch_rendering_service.py`)

This preserves all existing job lifecycles, progress tracking, retry logic,
and cancellation behavior without duplicating execution logic.
"""

from pathlib import Path
from typing import Any, Dict, Optional

from app.db.database import (
    get_clipping_job,
    get_render_job,
    get_transcription_job,
    get_youtube_ingestion_job,
)
from app.services.workers.base import (
    WorkerDispatchError,
    WorkerDispatchResult,
    WorkerDispatcher,
)


class LocalWorkerDispatcher(WorkerDispatcher):
    """Dispatches jobs to the existing bounded local ThreadPoolExecutor workers."""

    worker_mode = "local"

    def start(self) -> None:
        from app.services.batch_rendering_service import get_rendering_worker
        from app.services.clipping_orchestrator import get_clipping_worker
        from app.services.transcription_worker import get_transcription_worker
        from app.services.youtube_ingestion_worker import get_youtube_ingestion_worker

        get_transcription_worker().start()
        get_rendering_worker().start()
        get_clipping_worker().start()
        get_youtube_ingestion_worker().start()

    def shutdown(self, wait: bool = True) -> None:
        from app.services.batch_rendering_service import get_rendering_worker
        from app.services.clipping_orchestrator import get_clipping_worker
        from app.services.transcription_worker import get_transcription_worker
        from app.services.youtube_ingestion_worker import get_youtube_ingestion_worker

        get_youtube_ingestion_worker().shutdown(wait=wait)
        get_clipping_worker().shutdown(wait=wait)
        get_rendering_worker().shutdown(wait=wait)
        get_transcription_worker().shutdown(wait=wait)

    def is_running(self, task_kind: Optional[str] = None) -> bool:
        from app.services.batch_rendering_service import get_rendering_worker
        from app.services.clipping_orchestrator import get_clipping_worker
        from app.services.transcription_worker import get_transcription_worker
        from app.services.youtube_ingestion_worker import get_youtube_ingestion_worker

        if task_kind == "clipping":
            return get_clipping_worker().is_running
        if task_kind == "transcription":
            return get_transcription_worker().is_running
        if task_kind == "rendering":
            return get_rendering_worker().is_running
        if task_kind == "youtube_ingestion":
            return get_youtube_ingestion_worker().is_running
        if task_kind is None:
            return (
                get_clipping_worker().is_running
                and get_transcription_worker().is_running
                and get_rendering_worker().is_running
                and get_youtube_ingestion_worker().is_running
            )
        raise WorkerDispatchError(f"Unknown worker task_kind: '{task_kind}'.")

    def dispatch_clipping_job(self, job_id: str) -> WorkerDispatchResult:
        from app.services.clipping_orchestrator import get_clipping_worker

        future = get_clipping_worker().submit_job(job_id)
        return WorkerDispatchResult(
            job_id=job_id,
            task_kind="clipping",
            worker_mode=self.worker_mode,
            accepted=True,
            status="queued",
            future=future,
        )

    def dispatch_transcription_job(
        self,
        job_id: str,
        video_id: str,
        video_path: Path,
        language: Optional[str] = None,
    ) -> WorkerDispatchResult:
        from app.services.transcription_worker import get_transcription_worker

        future = get_transcription_worker().submit_job(
            job_id=job_id,
            video_id=video_id,
            video_path=video_path,
            language=language,
        )
        return WorkerDispatchResult(
            job_id=job_id,
            task_kind="transcription",
            worker_mode=self.worker_mode,
            accepted=True,
            status="queued",
            future=future,
        )

    def dispatch_rendering_job(self, job_id: str) -> WorkerDispatchResult:
        from app.services.batch_rendering_service import get_rendering_worker

        future = get_rendering_worker().submit_batch_job(job_id)
        return WorkerDispatchResult(
            job_id=job_id,
            task_kind="rendering",
            worker_mode=self.worker_mode,
            accepted=True,
            status="queued",
            future=future,
        )

    def dispatch_youtube_ingestion_job(self, job_id: str) -> WorkerDispatchResult:
        from app.services.youtube_ingestion_worker import get_youtube_ingestion_worker

        future = get_youtube_ingestion_worker().submit_job(job_id)
        return WorkerDispatchResult(
            job_id=job_id,
            task_kind="youtube_ingestion",
            worker_mode=self.worker_mode,
            accepted=True,
            status="queued",
            future=future,
        )

    def dispatch_pending_youtube_ingestion_jobs(self) -> None:
        from app.services.youtube_ingestion_worker import get_youtube_ingestion_worker

        get_youtube_ingestion_worker().dispatch_pending_jobs()

    def cancel_job(self, task_kind: str, job_id: str) -> bool:
        if task_kind == "clipping":
            from app.services.clipping_orchestrator import get_clipping_worker

            get_clipping_worker().request_cancel(job_id)
            return True
        if task_kind == "transcription":
            from app.services.transcription_worker import get_transcription_worker

            get_transcription_worker().request_cancel(job_id)
            return True
        if task_kind == "rendering":
            return False
        if task_kind == "youtube_ingestion":
            from app.services.youtube_ingestion_worker import get_youtube_ingestion_worker

            get_youtube_ingestion_worker().request_cancel(job_id)
            return True
        raise WorkerDispatchError(f"Unknown worker task_kind: '{task_kind}'.")

    def get_job_status(self, task_kind: str, job_id: str) -> Optional[Dict[str, Any]]:
        if task_kind == "clipping":
            return get_clipping_job(job_id)
        if task_kind == "transcription":
            return get_transcription_job(job_id)
        if task_kind == "rendering":
            return get_render_job(job_id)
        if task_kind == "youtube_ingestion":
            return get_youtube_ingestion_job(job_id)
        raise WorkerDispatchError(f"Unknown worker task_kind: '{task_kind}'.")
