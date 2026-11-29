from concurrent.futures import Future, ThreadPoolExecutor
import logging
from pathlib import Path
import re
import threading
from typing import Dict, Optional, Set

from app.core.config import settings
from app.db.database import (
    get_clipping_job_for_video,
    finish_youtube_ingestion_cancellation,
    get_youtube_ingestion_job,
    list_pending_youtube_ingestion_jobs,
    request_youtube_ingestion_cancellation,
    update_youtube_ingestion_job,
)
from app.services.youtube_ingestion_service import (
    cleanup_youtube_ingestion,
    perform_youtube_ingestion,
)
from app.services.youtube_service import DownloadCancelledError
from app.services.workers.base import WorkerQueueFullError, WorkerUnavailableError

logger = logging.getLogger(__name__)


def _safe_error(message: str) -> str:
    cleaned = re.sub(r"[A-Za-z]:\\[^\s\"'<>|]+", "<path>", str(message))
    cleaned = re.sub(r"/(?:[\w.-]+/)+[\w.-]+", "<path>", cleaned)
    return cleaned[:500].strip() or "YouTube ingestion failed."


class YouTubeIngestionWorker:
    """Bounded local worker for persistent YouTube download jobs."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._executor: Optional[ThreadPoolExecutor] = None
        self._shutting_down = False
        self._pending_job_ids: Set[str] = set()
        self._futures: Dict[str, Future] = {}
        self._cancel_events: Dict[str, threading.Event] = {}

    @property
    def is_running(self) -> bool:
        with self._lock:
            return self._executor is not None and not self._shutting_down

    def start(self) -> None:
        with self._lock:
            if self._executor is not None and not self._shutting_down:
                return
            self._shutting_down = False
            self._pending_job_ids.clear()
            self._futures.clear()
            self._cancel_events.clear()
            self._executor = ThreadPoolExecutor(
                max_workers=1,
                thread_name_prefix="clippora-youtube-ingestion",
            )
        logger.info("YouTubeIngestionWorker started (concurrency=1).")

    def shutdown(self, wait: bool = True) -> None:
        with self._lock:
            self._shutting_down = True
            executor = self._executor
            self._executor = None
            for event in self._cancel_events.values():
                event.set()
        if executor is not None:
            executor.shutdown(wait=wait, cancel_futures=True)
        with self._lock:
            self._pending_job_ids.clear()
            self._futures.clear()
            self._cancel_events.clear()
        logger.info("YouTubeIngestionWorker shut down.")

    def submit_job(self, job_id: str) -> Future:
        with self._lock:
            if self._executor is None or self._shutting_down:
                raise WorkerUnavailableError("YouTube ingestion worker is not running.")
            if job_id in self._futures:
                return self._futures[job_id]
            if len(self._pending_job_ids) >= settings.rendering_max_queued_jobs:
                raise WorkerQueueFullError("YouTube ingestion queue is currently full.")
            self._pending_job_ids.add(job_id)
            cancel_event = threading.Event()
            self._cancel_events[job_id] = cancel_event
            try:
                future = self._executor.submit(self._execute_job, job_id, cancel_event)
            except Exception:
                self._pending_job_ids.discard(job_id)
                self._cancel_events.pop(job_id, None)
                raise
            self._futures[job_id] = future
            future.add_done_callback(lambda completed: self._on_done(job_id))
            return future

    def request_cancel(self, job_id: str) -> None:
        with self._lock:
            event = self._cancel_events.get(job_id)
            if event is not None:
                event.set()
        request_youtube_ingestion_cancellation(job_id)

    def dispatch_pending_jobs(self) -> None:
        for job in list_pending_youtube_ingestion_jobs():
            try:
                self.submit_job(job["id"])
            except WorkerQueueFullError:
                return
            except WorkerUnavailableError:
                raise

    def _on_done(self, job_id: str) -> None:
        with self._lock:
            self._pending_job_ids.discard(job_id)
            self._futures.pop(job_id, None)
            self._cancel_events.pop(job_id, None)
            should_drain = not self._shutting_down
        if should_drain:
            self.dispatch_pending_jobs()

    def _execute_job(self, job_id: str, cancel_event: threading.Event) -> None:
        settings.init_storage()
        job = get_youtube_ingestion_job(job_id)
        if not job:
            logger.error("YouTube ingestion job %s disappeared before execution.", job_id)
            return
        if job["status"] == "ingested":
            self._start_clipping_if_requested(job)
            return
        if job["status"] != "queued":
            return
        if job["cancel_requested"]:
            update_youtube_ingestion_job(
                job_id,
                status="cancelled",
                status_message="Ingestion cancelled.",
                set_completed=True,
            )
            return

        update_youtube_ingestion_job(
            job_id,
            status="downloading",
            status_message="Downloading YouTube video.",
            clear_progress=True,
            clear_error=True,
        )

        def report_progress(downloaded_bytes: int, total_bytes: int) -> None:
            update_youtube_ingestion_job(
                job_id,
                downloaded_bytes=downloaded_bytes,
                total_bytes=total_bytes,
                status_message="Downloading YouTube video.",
            )

        try:
            perform_youtube_ingestion(
                canonical_url=job["canonical_url"],
                video_id=job["video_id"],
                progress_callback=report_progress,
                cancel_event=cancel_event,
            )
            current = get_youtube_ingestion_job(job_id)
            if cancel_event.is_set():
                if self._shutting_down and current and not current["cancel_requested"]:
                    update_youtube_ingestion_job(
                        job_id,
                        status="queued",
                        status_message="Download will resume after server restart.",
                        clear_progress=True,
                    )
                    return
                try:
                    cleanup_youtube_ingestion(job["video_id"])
                except Exception:
                    logger.exception("Could not clean up cancelled YouTube job %s.", job_id)
                finish_youtube_ingestion_cancellation(job_id)
                return
            updated = update_youtube_ingestion_job(
                job_id,
                status="ingested",
                status_message="Video ready.",
                clear_error=True,
                set_completed=True,
            )
            if updated:
                self._start_clipping_if_requested(updated)
        except DownloadCancelledError:
            current = get_youtube_ingestion_job(job_id)
            if self._shutting_down and current and not current["cancel_requested"]:
                update_youtube_ingestion_job(
                    job_id,
                    status="queued",
                    status_message="Download will resume after server restart.",
                    clear_progress=True,
                )
                return
            try:
                cleanup_youtube_ingestion(job["video_id"])
            except Exception:
                logger.exception("Could not clean up cancelled YouTube job %s.", job_id)
            finish_youtube_ingestion_cancellation(job_id)
        except Exception as exc:
            current = get_youtube_ingestion_job(job_id)
            if self._shutting_down and current and not current["cancel_requested"]:
                update_youtube_ingestion_job(
                    job_id,
                    status="queued",
                    status_message="Download will resume after server restart.",
                    clear_progress=True,
                )
                return
            message = _safe_error(str(exc))
            logger.exception("YouTube ingestion job %s failed: %s", job_id, message)
            try:
                cleanup_youtube_ingestion(job["video_id"])
            except Exception:
                logger.exception("Could not clean up failed YouTube job %s.", job_id)
            update_youtube_ingestion_job(
                job_id,
                status="failed",
                status_message="YouTube download failed.",
                error_message=message,
                clear_progress=True,
                set_completed=True,
            )

    def _start_clipping_if_requested(self, job: Dict[str, object]) -> None:
        requested_count = job.get("requested_clip_count")
        if not job.get("auto_start_clipping") or not requested_count:
            return
        if job.get("clipping_job_id"):
            return

        try:
            clipping_job = get_clipping_job_for_video(str(job["video_id"]))
            if clipping_job is None:
                from app.services.clipping_orchestrator import submit_clipping_job_for_video

                clipping_job = submit_clipping_job_for_video(
                    video_id=str(job["video_id"]),
                    requested_clip_count=int(requested_count),
                )
            update_youtube_ingestion_job(
                str(job["id"]),
                clipping_job_id=str(clipping_job["id"]),
                status_message="Starting clipping.",
                clear_error=True,
            )
        except Exception as exc:
            message = _safe_error(str(exc))
            logger.exception(
                "Could not start clipping for YouTube ingestion job %s: %s",
                job["id"],
                message,
            )
            update_youtube_ingestion_job(
                str(job["id"]),
                status_message="Video ready, but clipping could not start.",
                error_message=message,
            )


_youtube_ingestion_worker = YouTubeIngestionWorker()


def get_youtube_ingestion_worker() -> YouTubeIngestionWorker:
    return _youtube_ingestion_worker
