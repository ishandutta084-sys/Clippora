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
import os
import re
import shutil
import threading
import time
import uuid
import zipfile
from concurrent.futures import Future, ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from pydantic import BaseModel, Field, model_validator

from app.core.config import settings
from app.db.database import (
    cancel_queued_render_job,
    count_active_render_jobs,
    create_burned_clip_record,
    create_clip_record,
    create_render_job,
    find_active_matching_render_job,
    get_render_job,
    get_video_by_id,
    list_render_job_items,
    requeue_failed_render_job_items,
    update_burned_clip_record,
    update_clip_record,
    update_render_job_item,
    update_render_job_state,
)
from app.services.clip_extraction_service import extract_clip
from app.services.rendering_service import execute_ffmpeg_command
from app.services.subtitle_burning_service import (
    SubtitleStyleConfig,
    SubtitleStylePreset,
    build_subtitle_burn_vf,
    burn_subtitles_into_clip,
    resolve_subtitle_style,
)
from app.services.subtitle_service import SubtitleFormat, generate_subtitles_for_clip
from app.services.thumbnail_service import generate_video_thumbnail
from app.services.vertical_conversion_service import (
    VerticalConversionMode,
    build_vertical_filter_graph,
    convert_clip_to_vertical,
    resolve_conversion_mode,
    validate_vertical_dimensions,
)
from app.services.video_metadata import extract_video_metadata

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

_GLOBAL_SEMAPHORE_LOCK = threading.Lock()
_GLOBAL_SEMAPHORE_CAPACITY: int = 0
_GLOBAL_RENDER_SEMAPHORE: Optional[threading.Semaphore] = None


def resolve_clip_concurrency_and_threads() -> tuple[int, int]:
    """
    Resolve safe bounded clip concurrency and per-process FFmpeg -threads
    without oversubscribing local CPU cores.
    """
    logical_cpus = max(1, os.cpu_count() or 4)
    clip_conc = max(1, min(int(settings.rendering_clip_concurrency), logical_cpus))
    max_threads_per_worker = max(1, logical_cpus // clip_conc)
    configured_threads = int(settings.rendering_ffmpeg_threads)
    ffmpeg_threads = (
        min(configured_threads, max_threads_per_worker)
        if configured_threads > 0
        else min(4, max_threads_per_worker)
    )
    return clip_conc, ffmpeg_threads


def _get_global_render_semaphore(capacity: int) -> threading.Semaphore:
    """Return process-wide bounded semaphore capping total simultaneous FFmpeg clip renders."""
    global _GLOBAL_SEMAPHORE_CAPACITY, _GLOBAL_RENDER_SEMAPHORE
    with _GLOBAL_SEMAPHORE_LOCK:
        if _GLOBAL_RENDER_SEMAPHORE is None or _GLOBAL_SEMAPHORE_CAPACITY != capacity:
            _GLOBAL_RENDER_SEMAPHORE = threading.Semaphore(capacity)
            _GLOBAL_SEMAPHORE_CAPACITY = capacity
        return _GLOBAL_RENDER_SEMAPHORE


def _ensure_rendered_disk_space(target_dir: Path) -> None:
    """Verify sufficient free disk space before launching FFmpeg rendering."""
    min_mb = int(settings.clip_extraction_min_free_disk_mb)
    if min_mb <= 0:
        return
    target_dir.mkdir(parents=True, exist_ok=True)
    free_bytes = shutil.disk_usage(target_dir).free
    if free_bytes < min_mb * 1024 * 1024:
        raise BatchRenderError(
            f"Insufficient free disk space ({free_bytes // (1024 * 1024)} MB free, {min_mb} MB required)."
        )


def _render_item_single_pass_impl(
    worker: "RenderingWorker",
    *,
    job_id: str,
    item_id: str,
    video_id: str,
    cand_id: str,
    start_t: float,
    end_t: float,
    cfg: Dict[str, Any],
    ffmpeg_threads: int,
) -> tuple[str, int, float]:
    return worker._render_item_single_pass(
        job_id=job_id,
        item_id=item_id,
        video_id=video_id,
        cand_id=cand_id,
        start_t=start_t,
        end_t=end_t,
        cfg=cfg,
        ffmpeg_threads=ffmpeg_threads,
    )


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

    def _render_single_item(
        self,
        *,
        job_id: str,
        video_id: str,
        item: Dict[str, Any],
        cfg: Dict[str, Any],
        clip_conc: int,
        ffmpeg_threads: int,
    ) -> tuple[bool, str, Optional[str]]:
        """Render a single item under the global process-wide FFmpeg semaphore."""
        sem = _get_global_render_semaphore(clip_conc)
        item_id = item["id"]
        cand_id = item["candidate_id"]
        start_t = float(item["start_time"])
        end_t = float(item["end_time"])

        sem.acquire()
        try:
            latest_job = get_render_job(job_id)
            if self._shutting_down or not latest_job or latest_job["status"] == "cancelled":
                return False, item_id, "cancelled"

            _ensure_rendered_disk_space(settings.rendered_dir)

            can_single_pass = (
                bool(cfg.get("single_pass", False))
                and cfg.get("conversion_mode")
                in (VerticalConversionMode.FIT.value, VerticalConversionMode.CENTER_CROP.value)
                and cfg.get("subtitles_enabled", True)
            )
            if can_single_pass:
                final_filename, final_size, final_duration = self._render_item_single_pass(
                    job_id=job_id,
                    item_id=item_id,
                    video_id=video_id,
                    cand_id=cand_id,
                    start_t=start_t,
                    end_t=end_t,
                    cfg=cfg,
                    ffmpeg_threads=ffmpeg_threads,
                )
            else:
                update_render_job_item(item_id, status="processing", current_stage="extracting_clip")
                update_render_job_state(job_id, current_stage="extracting_clip")
                extract_res = extract_clip(
                    video_id=video_id,
                    candidate_id=cand_id,
                    start_time=start_t,
                    end_time=end_t,
                )
                update_render_job_item(item_id, extracted_clip_id=extract_res.clip_id)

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

            # Generate per-clip JPEG thumbnail without invalidating a successful clip on failure
            try:
                rendered_clip_path = (
                    settings.rendered_dir.resolve() / Path(final_filename).name
                ).resolve()
                clip_thumb_path = (
                    settings.thumbnails_dir.resolve() / f"clip_{item_id}.jpg"
                ).resolve()
                generate_video_thumbnail(
                    rendered_clip_path, final_duration, clip_thumb_path, timeout=10.0
                )
            except Exception as thumb_exc:
                logger.debug("Clip thumbnail generation skipped for %s: %s", item_id, thumb_exc)

            update_render_job_item(
                item_id,
                status="completed",
                current_stage="completed",
                final_output_filename=final_filename,
                final_file_size=final_size,
                final_duration_seconds=final_duration,
                error_message=None,
            )
            return True, item_id, None
        except Exception as exc:
            sanitized = _sanitize_error(str(exc))
            logger.warning("Batch item %s (candidate=%s) failed: %s", item_id, cand_id, sanitized)
            update_render_job_item(
                item_id,
                status="failed",
                current_stage="failed",
                error_message=sanitized,
            )
            return False, item_id, f"{cand_id}: {sanitized}"
        finally:
            sem.release()

    def _render_items_bounded(
        self,
        job_id: str,
        *,
        finalize_job: bool = True,
        priority: bool = False,
    ) -> None:
        """Render non-completed items in `job_id` using bounded parallel FFmpeg workers."""
        job = get_render_job(job_id)
        if not job or job["status"] == "cancelled":
            logger.info("Skipping render job %s (missing or cancelled).", job_id)
            return

        cfg = json.loads(job["request_config"])
        video_id = job["video_id"]

        update_render_job_state(
            job_id,
            status="processing",
            current_stage="processing",
            set_started=True,
        )

        items = list_render_job_items(job_id)
        pending_items = [it for it in items if it["status"] == "queued"]
        completed_count = sum(1 for it in items if it["status"] == "completed")
        failed_count = sum(1 for it in items if it["status"] == "failed")
        errors: List[str] = []
        batch_t0 = time.perf_counter()
        total_clips = int(job["total_clips"])
        priority_target = min(3, total_clips)

        clip_conc, ffmpeg_threads = resolve_clip_concurrency_and_threads()
        if priority and pending_items:
            logical_cpus = max(1, os.cpu_count() or 4)
            clip_conc = min(3, max(clip_conc, min(len(pending_items), logical_cpus)))
            ffmpeg_threads = max(1, min(4, logical_cpus // clip_conc))
        state_lock = threading.Lock()
        first_logged = completed_count >= 1
        priority_logged = completed_count >= priority_target

        if pending_items:
            max_workers = min(clip_conc, len(pending_items))
            with ThreadPoolExecutor(
                max_workers=max_workers,
                thread_name_prefix=f"clippora-clip-{job_id[:8]}",
            ) as executor:
                future_map = {
                    executor.submit(
                        self._render_single_item,
                        job_id=job_id,
                        video_id=video_id,
                        item=it,
                        cfg=cfg,
                        clip_conc=clip_conc,
                        ffmpeg_threads=ffmpeg_threads,
                    ): it
                    for it in pending_items
                }
                for fut in as_completed(future_map):
                    ok, item_id, err_str = fut.result()
                    if err_str == "cancelled":
                        for rem in future_map:
                            rem.cancel()
                        return
                    with state_lock:
                        if ok:
                            completed_count += 1
                            elapsed_render = time.perf_counter() - batch_t0
                            if not first_logged and completed_count >= 1:
                                first_logged = True
                                logger.info(
                                    "Batch render milestone=first_clip job_id=%s item_id=%s render_elapsed=%.3fs",
                                    job_id,
                                    item_id,
                                    elapsed_render,
                                )
                            if not priority_logged and completed_count >= priority_target:
                                priority_logged = True
                                logger.info(
                                    "Batch render milestone=priority_clips_ready job_id=%s count=%d render_elapsed=%.3fs",
                                    job_id,
                                    completed_count,
                                    elapsed_render,
                                )
                        else:
                            failed_count += 1
                            if err_str:
                                errors.append(err_str)

                        processed = completed_count + failed_count
                        pct = round((processed / max(1, total_clips)) * 100.0, 2)
                        update_render_job_state(
                            job_id,
                            completed_clips=completed_count,
                            failed_clips=failed_count,
                            progress_percentage=pct,
                        )

        if not finalize_job:
            return

        # Re-read final items so incremental appends and retries are counted accurately
        latest_job = get_render_job(job_id)
        if not latest_job or latest_job["status"] == "cancelled":
            return

        final_items = list_render_job_items(job_id)
        final_total = len(final_items)
        final_completed = sum(1 for it in final_items if it["status"] == "completed")
        final_failed = sum(1 for it in final_items if it["status"] == "failed")

        if final_failed == 0 and final_completed == final_total and final_total > 0:
            final_status = "completed"
        elif final_completed > 0:
            final_status = "partially_completed"
        else:
            final_status = "failed"

        error_summary = "; ".join(errors)[:500] if errors else None
        update_render_job_state(
            job_id,
            status=final_status,
            completed_clips=final_completed,
            failed_clips=final_failed,
            progress_percentage=100.0,
            current_stage=final_status,
            error_summary=error_summary,
            set_completed=True,
        )
        logger.info(
            "Batch render job %s finished: status=%s completed=%d failed=%d conc=%d threads=%d",
            job_id,
            final_status,
            final_completed,
            final_failed,
            clip_conc,
            ffmpeg_threads,
        )

    def render_pending_items_incremental(self, job_id: str, *, priority: bool = False) -> None:
        """Render currently queued items for an active incremental job without finalizing it."""
        self._render_items_bounded(job_id, finalize_job=False, priority=priority)

    def _execute_batch_job(self, job_id: str) -> None:
        """Execute all non-completed items in the batch using bounded parallel rendering."""
        self._render_items_bounded(job_id, finalize_job=True)

    def _render_item_single_pass(
        self,
        *,
        job_id: str,
        item_id: str,
        video_id: str,
        cand_id: str,
        start_t: float,
        end_t: float,
        cfg: Dict[str, Any],
        ffmpeg_threads: int = 0,
    ) -> tuple[str, int, float]:
        """
        Single-pass FFmpeg render: seeks source video, scales/pads or center-crops
        to 9:16, burns synchronized subtitles, and encodes H.264/AAC once.
        """
        video = get_video_by_id(video_id)
        if not video:
            raise BatchVideoNotFoundError(f"Source video '{video_id}' not found.")

        source_path = (settings.videos_dir.resolve() / Path(video["stored_filename"]).name).resolve()
        if not source_path.is_relative_to(settings.videos_dir.resolve()) or not source_path.is_file():
            raise BatchValidationError("Source video file is missing from storage.")

        duration = round(end_t - start_t, 3)
        clip_id = str(uuid.uuid4())
        burned_id = str(uuid.uuid4())
        output_filename = f"clip_{clip_id[:8]}_{burned_id.replace('-', '')}.mp4"
        output_path = (settings.rendered_dir.resolve() / output_filename).resolve()

        create_clip_record(
            clip_id=clip_id,
            video_id=video_id,
            candidate_id=cand_id,
            start_time=start_t,
            end_time=end_t,
            requested_duration=duration,
            status="PROCESSING",
        )
        update_render_job_item(item_id, status="processing", current_stage="generating_subtitles", extracted_clip_id=clip_id)
        update_render_job_state(job_id, current_stage="generating_subtitles")

        sub_res = generate_subtitles_for_clip(
            clip_id=clip_id,
            subtitle_format=cfg.get("subtitle_format", "srt"),
        )
        update_render_job_item(item_id, subtitle_id=sub_res.subtitle_id, current_stage="burning_subtitles")
        update_render_job_state(job_id, current_stage="burning_subtitles")

        sub_path = (settings.subtitles_dir.resolve() / Path(sub_res.stored_filename).name).resolve()
        mode = resolve_conversion_mode(cfg["conversion_mode"])
        w = int(cfg.get("output_width", settings.vertical_output_width))
        h = int(cfg.get("output_height", settings.vertical_output_height))
        vert_filter = build_vertical_filter_graph(
            mode=mode,
            width=w,
            height=h,
            pad_color=settings.vertical_fit_pad_color,
            pixel_format=settings.rendering_pixel_format,
        )

        custom_style_raw = cfg.get("custom_subtitle_style")
        custom_style_obj = SubtitleStyleConfig(**custom_style_raw) if isinstance(custom_style_raw, dict) else custom_style_raw
        style_cfg = resolve_subtitle_style(
            preset=cfg.get("subtitle_preset", "classic"),
            custom_style=custom_style_obj,
        )
        subtitle_filter = build_subtitle_burn_vf(sub_path, style_cfg, w, h)
        vf_chain = f"{vert_filter},{subtitle_filter}"

        has_audio = bool(video.get("audio_codec"))
        ffmpeg_args: List[str] = [
            "-y",
            "-ss", f"{start_t:.3f}",
            "-i", str(source_path),
            "-t", f"{duration:.3f}",
            "-vf", vf_chain,
            "-map", "0:v:0",
        ]
        if has_audio:
            ffmpeg_args.extend(["-map", "0:a:0?"])
        else:
            ffmpeg_args.append("-an")

        ffmpeg_args.extend([
            "-c:v", settings.rendering_video_codec,
            "-preset", settings.rendering_preset,
            "-crf", str(settings.rendering_crf),
            "-pix_fmt", settings.rendering_pixel_format,
            "-avoid_negative_ts", "make_zero",
            "-movflags", "+faststart",
        ])
        if ffmpeg_threads > 0:
            ffmpeg_args.extend(["-threads", str(ffmpeg_threads)])
        if has_audio:
            ffmpeg_args.extend(["-c:a", settings.rendering_audio_codec, "-af", "aresample=async=1:first_pts=0"])

        create_burned_clip_record(
            burned_id=burned_id,
            source_clip_id=clip_id,
            subtitle_id=sub_res.subtitle_id,
            video_id=video_id,
            style_preset=style_cfg.preset.value,
            style_config=json.dumps(style_cfg.model_dump()),
            source_variant_id=None,
            status="PROCESSING",
        )

        try:
            res = execute_ffmpeg_command(
                ffmpeg_args,
                output_path=output_path,
                timeout=settings.rendering_timeout_seconds,
            )
        except Exception as exc:
            update_clip_record(clip_id, status="FAILED", error_message=_sanitize_error(str(exc)))
            update_burned_clip_record(burned_id, status="FAILED", error_message=_sanitize_error(str(exc)))
            raise

        if res.returncode != 0 or not output_path.is_file():
            err_text = _sanitize_error(res.stderr or "Single-pass render failed")
            update_clip_record(clip_id, status="FAILED", error_message=err_text)
            update_burned_clip_record(burned_id, status="FAILED", error_message=err_text)
            raise BatchRenderError(err_text)

        ok_meta, meta, meta_err = extract_video_metadata(output_path, timeout=settings.ffprobe_timeout_seconds)
        if not ok_meta or not meta:
            output_path.unlink(missing_ok=True)
            raise BatchRenderError(meta_err or "Failed to validate rendered MP4.")
        if int(meta.get("width") or 0) != w or int(meta.get("height") or 0) != h:
            output_path.unlink(missing_ok=True)
            raise BatchRenderError(f"Invalid output dimensions {meta.get('width')}x{meta.get('height')}.")

        file_size = output_path.stat().st_size
        final_dur = float(meta.get("duration_seconds") or duration)
        update_clip_record(
            clip_id,
            status="COMPLETED",
            actual_duration=final_dur,
            stored_filename=output_filename,
            file_size=file_size,
        )
        update_burned_clip_record(
            burned_id,
            status="COMPLETED",
            output_filename=output_filename,
            file_size=file_size,
            duration_seconds=final_dur,
            width=w,
            height=h,
        )
        update_render_job_item(item_id, burned_clip_id=burned_id)
        return output_filename, file_size, final_dur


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
