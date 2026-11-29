import json
import logging
import re
import threading
import uuid
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path
from typing import Dict, Optional, Set

from app.core.config import settings
from app.db.database import (
    get_transcription_job,
    save_transcript,
    update_transcription_job_stage,
)
from app.services.audio_service import extract_audio_from_video
from app.services.transcript_formatter import (
    TranscriptValidationError,
    format_and_validate_transcript,
)
from app.services.transcription.audio_chunker import get_audio_duration_seconds
from app.services.transcription.chunked_transcriber import (
    ChunkProgressSnapshot,
    TranscriptionCancelledError,
    transcribe_audio_chunked,
)
from app.services.transcription_service import (
    AudioValidationError,
    ModelInitializationError,
    TranscriptionExecutionError,
    UnsupportedLanguageError,
    transcribe_audio_file,
)

logger = logging.getLogger(__name__)


class WorkerError(Exception):
    """Base exception for local transcription worker errors."""


class WorkerUnavailableError(WorkerError):
    """Raised when the worker executor is not running or is shutting down."""


class QueueFullError(WorkerError):
    """Raised when the bounded local transcription queue is at capacity."""


class WorkerSubmissionError(WorkerError):
    """Raised when submitting a job to the ThreadPoolExecutor fails."""


def _sanitize_worker_error(message: str) -> str:
    """Strip filesystem paths and truncate error messages before DB persistence."""
    cleaned = re.sub(r"[A-Za-z]:\\[^\s\"'<>|]+", "<path>", message)
    cleaned = re.sub(r"/(?:[\w.-]+/)+[\w.-]+", "<path>", cleaned)
    return cleaned[:300]


class TranscriptionWorker:
    """
    Bounded in-process background worker for local CPU INT8 Faster-Whisper jobs.

    Note: This is an in-process ThreadPoolExecutor queue suitable for local MVP
    execution; queued/running in-memory futures are not durable across unexpected
    process crashes.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._executor: Optional[ThreadPoolExecutor] = None
        self._shutting_down = False
        self._pending_job_ids: Set[str] = set()
        self._futures: Set[Future] = set()
        self._cancel_events: Dict[str, threading.Event] = {}

    @property
    def is_running(self) -> bool:
        with self._lock:
            return self._executor is not None and not self._shutting_down

    @property
    def pending_count(self) -> int:
        with self._lock:
            return len(self._pending_job_ids)

    def start(self) -> None:
        """Initialize the bounded ThreadPoolExecutor without loading Whisper weights."""
        with self._lock:
            if self._executor is not None and not self._shutting_down:
                return
            self._shutting_down = False
            self._pending_job_ids.clear()
            self._futures.clear()
            self._executor = ThreadPoolExecutor(
                max_workers=settings.transcription_worker_concurrency,
                thread_name_prefix="clippora-transcribe",
            )
            logger.info(
                "TranscriptionWorker started (concurrency=%d, max_queued=%d).",
                settings.transcription_worker_concurrency,
                settings.transcription_max_queued_jobs,
            )

    def shutdown(self, wait: bool = True) -> None:
        """Gracefully shut down the executor, cancelling unstarted futures."""
        with self._lock:
            self._shutting_down = True
            executor = self._executor
            self._executor = None

        if executor is not None:
            executor.shutdown(wait=wait, cancel_futures=True)
            with self._lock:
                self._pending_job_ids.clear()
                self._futures.clear()
            logger.info("TranscriptionWorker shut down cleanly.")

    def submit_job(
        self,
        job_id: str,
        video_id: str,
        video_path: Path,
        language: Optional[str] = None,
    ) -> Future:
        """Submit a queued transcription job to the bounded worker pool."""
        with self._lock:
            if self._executor is None or self._shutting_down:
                raise WorkerUnavailableError("Transcription worker is not available.")

            if len(self._pending_job_ids) >= settings.transcription_max_queued_jobs:
                raise QueueFullError(
                    "Transcription queue is currently full. Please try again later."
                )

            self._pending_job_ids.add(job_id)
            try:
                future = self._executor.submit(
                    self._execute_job,
                    job_id,
                    video_id,
                    video_path,
                    language,
                )
            except Exception as exc:
                self._pending_job_ids.discard(job_id)
                raise WorkerSubmissionError(
                    "Failed to enqueue transcription job."
                ) from exc

            self._futures.add(future)
            future.add_done_callback(self._on_future_done)
            return future

    def _on_future_done(self, future: Future) -> None:
        with self._lock:
            self._futures.discard(future)

    def _execute_job(
        self,
        job_id: str,
        video_id: str,
        video_path: Path,
        language: Optional[str],
    ) -> None:
        """Run the end-to-end transcription pipeline for a single job."""
        settings.init_storage()
        temp_audio_path = settings.audio_dir / f"job_{job_id}_{uuid.uuid4().hex}.wav"
        extracted_path: Optional[Path] = None

        try:
            # Skip if cancelled while queued or worker is shutting down
            current_job = get_transcription_job(job_id)
            if current_job is None or current_job["status"] == "cancelled" or self._shutting_down:
                logger.info("Skipping cancelled or aborted queued job %s.", job_id)
                return

            # Stage 1: Extracting audio
            update_transcription_job_stage(
                job_id,
                status="processing",
                progress=10,
                current_stage="extracting_audio",
                set_started=True,
            )

            ok, extracted_path, extract_err = extract_audio_from_video(
                video_path=video_path,
                output_path=temp_audio_path,
                overwrite=True,
            )
            if not ok or extracted_path is None:
                err_lower = (extract_err or "").lower()
                if "no audio stream" in err_lower:
                    raise AudioValidationError("Video contains no audio stream to transcribe.")
                if "not found" in err_lower and "ffmpeg" in err_lower:
                    raise WorkerError("Audio extraction tool is unavailable on the server.")
                raise AudioValidationError("Failed to extract audio from the video file.")

            # Stage 2: Transcribing (chunked parallel for long audio, single-pass for short)
            cancel_evt = threading.Event()
            with self._lock:
                self._cancel_events[job_id] = cancel_evt

            update_transcription_job_stage(
                job_id,
                status="processing",
                progress=40,
                current_stage="transcribing",
            )

            audio_dur = get_audio_duration_seconds(extracted_path)
            if audio_dur > settings.transcription_chunk_duration_seconds:
                def _on_chunk_progress(snap: ChunkProgressSnapshot) -> None:
                    job_pct = 40 + int((snap.percentage / 100.0) * 45)
                    update_transcription_job_stage(
                        job_id,
                        status="processing",
                        progress=min(84, job_pct),
                        current_stage="transcribing",
                        chunk_progress_json=json.dumps(snap.to_dict()),
                    )

                raw_result, final_snap = transcribe_audio_chunked(
                    audio_path=extracted_path,
                    job_id=job_id,
                    language=language,
                    cancel_event=cancel_evt,
                    progress_callback=_on_chunk_progress,
                )
                update_transcription_job_stage(
                    job_id,
                    status="processing",
                    progress=85,
                    current_stage="saving_transcript",
                    chunk_progress_json=json.dumps(final_snap.to_dict()),
                )
            else:
                raw_result = transcribe_audio_file(
                    audio_path=extracted_path,
                    language=language,
                )

            # Stage 3: Formatting & saving transcript
            update_transcription_job_stage(
                job_id,
                status="processing",
                progress=85,
                current_stage="saving_transcript",
            )

            formatted = format_and_validate_transcript(raw_result)
            saved_row = save_transcript(
                video_id=video_id,
                formatted_transcript=formatted,
                status="COMPLETED",
            )

            # Stage 4: Completed
            update_transcription_job_stage(
                job_id,
                status="completed",
                progress=100,
                current_stage="completed",
                transcript_id=saved_row["id"],
                set_completed=True,
            )

        except TranscriptionCancelledError:
            logger.info("Transcription job %s cancelled.", job_id)
            update_transcription_job_stage(
                job_id,
                status="cancelled",
                progress=0,
                current_stage="cancelled",
                set_completed=True,
            )
        except (
            UnsupportedLanguageError,
            AudioValidationError,
            ModelInitializationError,
            TranscriptionExecutionError,
            TranscriptValidationError,
            WorkerError,
            LookupError,
        ) as exc:
            safe_msg = _sanitize_worker_error(str(exc)) or "Transcription job failed."
            logger.warning("Transcription job %s failed: %s", job_id, safe_msg)
            update_transcription_job_stage(
                job_id,
                status="failed",
                progress=0,
                current_stage="failed",
                error_message=safe_msg,
                set_completed=True,
            )
        except Exception:
            logger.exception("Unexpected failure in transcription job %s", job_id)
            update_transcription_job_stage(
                job_id,
                status="failed",
                progress=0,
                current_stage="failed",
                error_message="Unexpected error during transcription processing.",
                set_completed=True,
            )
        finally:
            temp_audio_path.unlink(missing_ok=True)
            if extracted_path is not None and extracted_path != temp_audio_path:
                extracted_path.unlink(missing_ok=True)
            with self._lock:
                self._pending_job_ids.discard(job_id)
                self._cancel_events.pop(job_id, None)


_worker_instance = TranscriptionWorker()


def get_transcription_worker() -> TranscriptionWorker:
    """Return the application-wide TranscriptionWorker instance."""
    return _worker_instance
