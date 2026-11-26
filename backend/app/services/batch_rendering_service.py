"""
Batch Rendering & Export Management Service for Clippora (Phase 5, Task 5.7).

Orchestrates bounded local background rendering of selected MomentCandidates
through the Phase 5 pipeline (extract -> vertical/smart_crop -> subtitles -> burn),
with honest progress tracking, queued cancellation, failed-item retry, and
streaming ZIP export with manifest generation.
"""

import json
import logging
import math
import re
import threading
import uuid
import zipfile
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from pydantic import BaseModel, Field, model_validator

from app.core.config import settings
from app.db.database import (
    cancel_queued_render_job,
    count_active_render_jobs,
    create_render_job,
    find_active_matching_render_job,
    get_render_job,
    get_video_by_id,
    list_render_job_items,
    requeue_failed_render_job_items,
    update_render_job_item,
    update_render_job_state,
)
from app.services.clip_extraction_service import extract_clip
from app.services.subtitle_burning_service import (
    SubtitleStyleConfig,
    SubtitleStylePreset,
    burn_subtitles_into_clip,
    resolve_subtitle_style,
)
from app.services.subtitle_service import SubtitleFormat, generate_subtitles_for_clip
from app.services.vertical_conversion_service import (
    VerticalConversionMode,
    convert_clip_to_vertical,
    resolve_conversion_mode,
    validate_vertical_dimensions,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------

class BatchRenderError(Exception):
    """Base exception for batch rendering and export management."""
    pass


class BatchValidationError(BatchRenderError):
    """Raised when batch request parameters, video, or candidates are invalid."""
    pass


class BatchVideoNotFoundError(BatchRenderError):
    """Raised when the source video does not exist."""
    pass


class BatchJobNotFoundError(BatchRenderError):
    """Raised when a batch render job ID does not exist."""
    pass


class RenderWorkerUnavailableError(BatchRenderError):
    """Raised when the local rendering worker is not running."""
    pass


class RenderQueueFullError(BatchRenderError):
    """Raised when the bounded local rendering queue is at capacity."""
    pass


class BatchConflictError(BatchRenderError):
    """Raised when a state transition (cancel/retry) conflicts with current job state."""
    pass


class ExportUnavailableError(BatchRenderError):
    """Raised when no completed clips are available to export."""
    pass


# ---------------------------------------------------------------------------
# Request & Manifest Models
# ---------------------------------------------------------------------------

class BatchCandidateInput(BaseModel):
    """Selected candidate interval to render."""

    candidate_id: str = Field(..., min_length=1)
    start_time: float = Field(..., ge=0.0)
    end_time: float = Field(..., gt=0.0)
    video_id: Optional[str] = None

    @model_validator(mode="after")
    def _validate_interval(self) -> "BatchCandidateInput":
        if not self.candidate_id.strip():
            raise ValueError("candidate_id cannot be blank.")
        if not (math.isfinite(self.start_time) and math.isfinite(self.end_time)):
            raise ValueError("Candidate timestamps must be finite.")
        if self.end_time <= self.start_time:
            raise ValueError("Candidate end_time must be greater than start_time.")
        return self


class BatchRenderRequest(BaseModel):
    """Validated request to render a batch of selected candidates."""

    video_id: str = Field(..., min_length=1)
    candidates: List[BatchCandidateInput] = Field(..., min_length=1)
    requested_output_count: Optional[int] = Field(default=None, ge=1)
    conversion_mode: VerticalConversionMode = VerticalConversionMode.FIT
    subtitles_enabled: bool = True
    subtitle_format: SubtitleFormat = SubtitleFormat.SRT
    subtitle_preset: SubtitleStylePreset = SubtitleStylePreset.CLASSIC
    custom_subtitle_style: Optional[SubtitleStyleConfig] = None
    output_width: int = Field(default=720, gt=0)
    output_height: int = Field(default=1280, gt=0)


class BatchExportResult(BaseModel):
    """Result metadata for a prepared batch ZIP export."""

    job_id: str
    video_id: str
    archive_filename: str
    archive_size: int
    exported_clip_count: int
    manifest: Dict[str, Any]


def _sanitize_error(message: str) -> str:
    cleaned = re.sub(r"[A-Za-z]:\\[^\s\"'<>|]+", "<path>", str(message))
    cleaned = re.sub(r"/(?:[\w.-]+/)+[\w.-]+", "<path>", cleaned)
    return cleaned[:300].strip()


# ---------------------------------------------------------------------------
# Bounded Local Rendering Worker
# ---------------------------------------------------------------------------

class RenderingWorker:
    """
    Bounded in-process ThreadPoolExecutor worker for local batch rendering.
    Defaults to concurrency=1 to protect 16GB RAM / i5 CPU systems.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._executor: Optional[ThreadPoolExecutor] = None
        self._shutting_down = False
        self._pending_job_ids: Set[str] = set()
        self._futures: Set[Future] = set()

    @property
    def is_running(self) -> bool:
        with self._lock:
            return self._executor is not None and not self._shutting_down

    @property
    def pending_count(self) -> int:
        with self._lock:
            return len(self._pending_job_ids)

    def start(self) -> None:
        """Initialize the bounded ThreadPoolExecutor."""
        with self._lock:
            if self._executor is not None and not self._shutting_down:
                return
            self._shutting_down = False
            self._pending_job_ids.clear()
            self._futures.clear()
            self._executor = ThreadPoolExecutor(
                max_workers=settings.rendering_worker_concurrency,
                thread_name_prefix="clippora-render",
            )
            logger.info(
                "RenderingWorker started (concurrency=%d, max_queued=%d).",
                settings.rendering_worker_concurrency,
                settings.rendering_max_queued_jobs,
            )

    def shutdown(self, wait: bool = True) -> None:
        """Gracefully shut down the executor, cancelling unstarted queued futures."""
        with self._lock:
            self._shutting_down = True
            executor = self._executor
            self._executor = None

        if executor is not None:
            executor.shutdown(wait=wait, cancel_futures=True)
            with self._lock:
                self._pending_job_ids.clear()
                self._futures.clear()
            logger.info("RenderingWorker shut down cleanly.")

    def submit_batch_job(self, job_id: str) -> Future:
        """Submit a queued batch render job to the bounded worker pool."""
        with self._lock:
            if self._executor is None or self._shutting_down:
                raise RenderWorkerUnavailableError("Batch rendering worker is not running.")
            if len(self._pending_job_ids) >= settings.rendering_max_queued_jobs:
                raise RenderQueueFullError(
                    f"Batch rendering queue is full (max {settings.rendering_max_queued_jobs})."
                )
            self._pending_job_ids.add(job_id)
            try:
                future = self._executor.submit(self._execute_batch_job, job_id)
            except Exception as exc:
                self._pending_job_ids.discard(job_id)
                raise RenderWorkerUnavailableError(f"Failed to submit batch job: {exc}") from exc

            self._futures.add(future)
            future.add_done_callback(lambda f: self._on_done(job_id, f))
            return future

    def _on_done(self, job_id: str, future: Future) -> None:
        with self._lock:
            self._pending_job_ids.discard(job_id)
            self._futures.discard(future)

    def _execute_batch_job(self, job_id: str) -> None:
        """Execute each non-completed item in the batch sequentially."""
        job = get_render_job(job_id)
        if not job or job["status"] == "cancelled":
            logger.info("Skipping render job %s (missing or cancelled).", job_id)
            return

        cfg = json.loads(job["request_config"])
        video_id = job["video_id"]
        total_clips = int(job["total_clips"])

        update_render_job_state(
            job_id,
            status="processing",
            current_stage="processing",
            set_started=True,
        )

        items = list_render_job_items(job_id)
        completed_count = sum(1 for it in items if it["status"] == "completed")
        failed_count = 0
        errors: List[str] = []

        for item in items:
            if item["status"] == "completed":
                continue

            # Check if job was cancelled before starting next clip
            latest_job = get_render_job(job_id)
            if not latest_job or latest_job["status"] == "cancelled":
                return

            item_id = item["id"]
            cand_id = item["candidate_id"]
            start_t = float(item["start_time"])
            end_t = float(item["end_time"])

            try:
                # 1. Extract clip
                update_render_job_item(item_id, status="processing", current_stage="extracting_clip")
                update_render_job_state(job_id, current_stage="extracting_clip")
                extract_res = extract_clip(
                    video_id=video_id,
                    candidate_id=cand_id,
                    start_time=start_t,
                    end_time=end_t,
                )
                update_render_job_item(item_id, extracted_clip_id=extract_res.clip_id)

                # 2. Vertical conversion + cropping
                update_render_job_item(item_id, current_stage="converting_vertical")
                update_render_job_state(job_id, current_stage="converting_vertical")
                vert_res = convert_clip_to_vertical(
                    clip_id=extract_res.clip_id,
                    mode=cfg["conversion_mode"],
                    width=cfg["output_width"],
                    height=cfg["output_height"],
                )
                update_render_job_item(item_id, variant_id=vert_res.variant_id)

                final_filename = vert_res.output_filename
                final_size = vert_res.file_size
                final_duration = vert_res.duration_seconds

                # 3 & 4. Optional subtitles generation & burning
                if cfg.get("subtitles_enabled", True):
                    update_render_job_item(item_id, current_stage="generating_subtitles")
                    update_render_job_state(job_id, current_stage="generating_subtitles")
                    sub_res = generate_subtitles_for_clip(
                        clip_id=extract_res.clip_id,
                        subtitle_format=cfg.get("subtitle_format", "srt"),
                    )
                    update_render_job_item(item_id, subtitle_id=sub_res.subtitle_id)

                    update_render_job_item(item_id, current_stage="burning_subtitles")
                    update_render_job_state(job_id, current_stage="burning_subtitles")
                    burn_res = burn_subtitles_into_clip(
                        clip_id=extract_res.clip_id,
                        preset=cfg.get("subtitle_preset", "classic"),
                        custom_style=cfg.get("custom_subtitle_style"),
                        variant_id=vert_res.variant_id,
                        subtitle_id=sub_res.subtitle_id,
                    )
                    update_render_job_item(item_id, burned_clip_id=burn_res.burned_id)
                    final_filename = burn_res.output_filename
                    final_size = burn_res.file_size
                    final_duration = burn_res.duration_seconds

                update_render_job_item(
                    item_id,
                    status="completed",
                    current_stage="completed",
                    final_output_filename=final_filename,
                    final_file_size=final_size,
                    final_duration_seconds=final_duration,
                    error_message=None,
                )
                completed_count += 1
            except Exception as exc:
                sanitized = _sanitize_error(str(exc))
                logger.warning("Batch item %s (candidate=%s) failed: %s", item_id, cand_id, sanitized)
                update_render_job_item(
                    item_id,
                    status="failed",
                    current_stage="failed",
                    error_message=sanitized,
                )
                failed_count += 1
                errors.append(f"{cand_id}: {sanitized}")

            processed = completed_count + failed_count
            pct = round((processed / max(1, total_clips)) * 100.0, 2)
            update_render_job_state(
                job_id,
                completed_clips=completed_count,
                failed_clips=failed_count,
                progress_percentage=pct,
            )

        if failed_count == 0 and completed_count == total_clips:
            final_status = "completed"
        elif completed_count > 0:
            final_status = "partially_completed"
        else:
            final_status = "failed"

        error_summary = "; ".join(errors)[:500] if errors else None
        update_render_job_state(
            job_id,
            status=final_status,
            completed_clips=completed_count,
            failed_clips=failed_count,
            progress_percentage=100.0,
            current_stage=final_status,
            error_summary=error_summary,
            set_completed=True,
        )
        logger.info(
            "Batch render job %s finished: status=%s completed=%d failed=%d",
            job_id,
            final_status,
            completed_count,
            failed_count,
        )


_rendering_worker = RenderingWorker()


def get_rendering_worker() -> RenderingWorker:
    """Return the singleton local batch rendering worker."""
    return _rendering_worker


# ---------------------------------------------------------------------------
# Batch Job Management & Export Operations
# ---------------------------------------------------------------------------

def create_and_queue_batch_render(request: BatchRenderRequest) -> Dict[str, Any]:
    """Validate a batch render request, persist job & items, and queue for execution."""
    video = get_video_by_id(request.video_id)
    if not video:
        raise BatchVideoNotFoundError(f"Video '{request.video_id}' not found.")

    source_path = (settings.videos_dir / video["stored_filename"]).resolve()
    if not source_path.is_relative_to(settings.videos_dir.resolve()) or not source_path.is_file():
        raise BatchVideoNotFoundError(f"Source video file for '{request.video_id}' is missing.")

    if not request.candidates:
        raise BatchValidationError("At least one selected candidate is required.")

    seen_ids: Set[str] = set()
    video_duration = video.get("duration_seconds")
    for cand in request.candidates:
        if cand.video_id is not None and cand.video_id != request.video_id:
            raise BatchValidationError(
                f"Candidate '{cand.candidate_id}' belongs to video '{cand.video_id}', not '{request.video_id}'."
            )
        if cand.candidate_id in seen_ids:
            raise BatchValidationError(f"Duplicate candidate_id '{cand.candidate_id}' in batch request.")
        if video_duration is not None and video_duration > 0 and cand.end_time > float(video_duration) + 1e-3:
            raise BatchValidationError(
                f"Candidate '{cand.candidate_id}' end_time ({cand.end_time}s) exceeds video duration ({video_duration}s)."
            )
        seen_ids.add(cand.candidate_id)

    selected = list(request.candidates)
    if request.requested_output_count is not None:
        if request.requested_output_count > len(selected):
            raise BatchValidationError(
                f"requested_output_count ({request.requested_output_count}) exceeds "
                f"provided selected candidates ({len(selected)})."
            )
        selected = selected[: request.requested_output_count]

    validate_vertical_dimensions(request.output_width, request.output_height)
    resolve_conversion_mode(request.conversion_mode)
    if request.subtitles_enabled:
        resolve_subtitle_style(request.subtitle_preset, request.custom_subtitle_style)

    config_json = json.dumps({
        "conversion_mode": request.conversion_mode.value,
        "subtitles_enabled": request.subtitles_enabled,
        "subtitle_format": request.subtitle_format.value,
        "subtitle_preset": request.subtitle_preset.value,
        "custom_subtitle_style": (
            request.custom_subtitle_style.model_dump(mode="json")
            if request.custom_subtitle_style is not None
            else None
        ),
        "output_width": request.output_width,
        "output_height": request.output_height,
    })

    candidate_intervals = [
        (c.candidate_id, float(c.start_time), float(c.end_time))
        for c in selected
    ]
    existing_active = find_active_matching_render_job(
        request.video_id, config_json, candidate_intervals
    )
    if existing_active is not None:
        logger.info(
            "Returning existing active render job %s for duplicate batch request on video %s.",
            existing_active["id"],
            request.video_id,
        )
        return existing_active

    worker = get_rendering_worker()
    if not worker.is_running:
        raise RenderWorkerUnavailableError("Batch rendering worker is not running.")
    if count_active_render_jobs() >= settings.rendering_max_queued_jobs:
        raise RenderQueueFullError(
            f"Maximum active batch render jobs ({settings.rendering_max_queued_jobs}) reached."
        )

    job_id = str(uuid.uuid4())
    items_payload = [
        {
            "id": str(uuid.uuid4()),
            "candidate_id": c.candidate_id,
            "start_time": c.start_time,
            "end_time": c.end_time,
        }
        for c in selected
    ]

    job_row = create_render_job(job_id, request.video_id, items_payload, config_json)
    try:
        worker.submit_batch_job(job_id)
    except Exception:
        cancel_queued_render_job(job_id)
        raise

    return job_row


def cancel_batch_render_job(job_id: str) -> Dict[str, Any]:
    """Cancel a queued batch render job. Raises BatchConflictError if already running/finished."""
    job = get_render_job(job_id)
    if not job:
        raise BatchJobNotFoundError(f"Batch render job '{job_id}' not found.")

    if job["status"] != "queued":
        raise BatchConflictError(
            f"Batch render job '{job_id}' cannot be cancelled in status '{job['status']}'."
        )

    cancelled = cancel_queued_render_job(job_id)
    if not cancelled:
        raise BatchConflictError(
            f"Batch render job '{job_id}' transitioned out of 'queued' before cancellation."
        )
    return cancelled


def retry_failed_batch_items(job_id: str) -> Dict[str, Any]:
    """Re-queue only failed items in a failed or partially_completed batch job."""
    job = get_render_job(job_id)
    if not job:
        raise BatchJobNotFoundError(f"Batch render job '{job_id}' not found.")

    if job["status"] not in ("failed", "partially_completed"):
        raise BatchConflictError(
            f"Batch render job '{job_id}' cannot be retried in status '{job['status']}'."
        )

    worker = get_rendering_worker()
    if not worker.is_running:
        raise RenderWorkerUnavailableError("Batch rendering worker is not running.")
    if count_active_render_jobs() >= settings.rendering_max_queued_jobs:
        raise RenderQueueFullError("Batch rendering queue is at capacity.")

    updated_job = requeue_failed_render_job_items(job_id)
    if not updated_job:
        raise BatchConflictError(f"Batch render job '{job_id}' has no failed items to retry.")

    worker.submit_batch_job(job_id)
    return updated_job


def prepare_batch_export_zip(job_id: str) -> BatchExportResult:
    """
    Stream completed clips from a batch render job into a unique ZIP archive
    with a manifest.json inside `settings.exports_dir`.
    """
    job = get_render_job(job_id)
    if not job:
        raise BatchJobNotFoundError(f"Batch render job '{job_id}' not found.")

    items = list_render_job_items(job_id)
    completed_items = [it for it in items if it["status"] == "completed" and it.get("final_output_filename")]
    if not completed_items:
        raise ExportUnavailableError(
            f"Batch render job '{job_id}' has no completed clips available for export."
        )

    rendered_dir_resolved = settings.rendered_dir.resolve()
    exports_dir_resolved = settings.exports_dir.resolve()
    exports_dir_resolved.mkdir(parents=True, exist_ok=True)

    archive_filename = f"clippora_batch_{job_id[:8]}_{uuid.uuid4().hex[:12]}.zip"
    archive_path = (exports_dir_resolved / archive_filename).resolve()
    temp_zip_path = (exports_dir_resolved / f".tmp_{uuid.uuid4().hex}_{archive_filename}").resolve()

    if not archive_path.is_relative_to(exports_dir_resolved):
        raise BatchRenderError("Archive path escapes managed exports directory.")

    manifest_clips: List[Dict[str, Any]] = []
    files_to_pack: List[tuple[Path, str]] = []

    for idx, it in enumerate(completed_items, start=1):
        fname = it["final_output_filename"]
        if fname.startswith(".tmp_") or "/" in fname or "\\" in fname:
            continue
        clip_path = (rendered_dir_resolved / fname).resolve()
        if not clip_path.is_relative_to(rendered_dir_resolved) or not clip_path.is_file():
            raise ExportUnavailableError(
                f"Completed clip file '{fname}' is missing from rendered storage."
            )

        arcname = f"clip_{idx:02d}_{fname}"
        files_to_pack.append((clip_path, arcname))
        manifest_clips.append({
            "clip_id": it.get("extracted_clip_id"),
            "candidate_id": it["candidate_id"],
            "filename": arcname,
            "file_size": it.get("final_file_size") or clip_path.stat().st_size,
            "duration_seconds": it.get("final_duration_seconds"),
            "start_time": it["start_time"],
            "end_time": it["end_time"],
            "status": it["status"],
        })

    manifest = {
        "job_id": job_id,
        "video_id": job["video_id"],
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "total_exported": len(manifest_clips),
        "clips": manifest_clips,
    }

    try:
        with zipfile.ZipFile(temp_zip_path, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("manifest.json", json.dumps(manifest, indent=2))
            for src_file, arcname in files_to_pack:
                zf.write(src_file, arcname=arcname)
        temp_zip_path.replace(archive_path)
    except Exception as exc:
        temp_zip_path.unlink(missing_ok=True)
        archive_path.unlink(missing_ok=True)
        raise BatchRenderError(f"Failed to build export ZIP archive: {type(exc).__name__}") from exc

    archive_size = archive_path.stat().st_size
    update_render_job_state(
        job_id,
        export_zip_filename=archive_filename,
        export_zip_size=archive_size,
    )

    return BatchExportResult(
        job_id=job_id,
        video_id=job["video_id"],
        archive_filename=archive_filename,
        archive_size=archive_size,
        exported_clip_count=len(manifest_clips),
        manifest=manifest,
    )
