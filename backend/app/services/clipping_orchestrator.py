"""
Unified One-Click AI Clipping Orchestration Service.

Coordinates the complete local pipeline sequentially after a single user action:
1. Audio extraction (FFmpeg)
2. Speech-to-text transcription (Faster-Whisper CPU INT8)
3. AI moment detection, scoring, boundary optimization & selection (Phase 4)
4. Batch vertical 9:16 (720x1280) clip extraction + SRT subtitle generation & burn-in (Phase 5)
"""

from concurrent.futures import Future, ThreadPoolExecutor
import json
import logging
from pathlib import Path
import re
import threading
import time
from typing import Any, Dict, List, Optional, Set
import uuid

from app.core.config import settings
from app.db.database import (
    append_render_job_items,
    cancel_queued_render_job,
    create_clipping_job,
    create_render_job,
    get_clipping_job,
    get_render_job,
    get_transcript_with_segments,
    get_video_by_id,
    list_render_job_items,
    requeue_failed_render_job_items,
    save_transcript,
    update_clipping_job,
    update_render_job_state,
    update_video_status,
)
from app.services.audio_service import extract_audio_from_video
from app.services.batch_rendering_service import get_rendering_worker
from app.services.moment_detection.incremental_detector import IncrementalMomentCoordinator
from app.services.moment_detection_pipeline import detect_moments_for_video
from app.services.storage import StorageError, build_video_key, get_storage_backend
from app.services.subtitle_burning_service import SubtitleStylePreset
from app.services.subtitle_service import (
    SubtitleFormat,
    register_live_transcript_segments,
    unregister_live_transcript_segments,
)
from app.services.workers import WorkerConfigurationError, get_worker_dispatcher
from app.services.transcript_formatter import format_and_validate_transcript
from app.services.transcription.audio_chunker import (
    compute_chunk_windows,
    get_audio_duration_seconds,
)
from app.services.transcription.chunked_transcriber import (
    ChunkProgressSnapshot,
    TranscriptionCancelledError,
    transcribe_audio_chunked,
)
from app.services.transcription.model_manager import get_whisper_model_manager
from app.services.transcription.transcript_merger import ChunkTranscriptionOutput
from app.services.transcription_service import transcribe_audio_file
from app.services.vertical_conversion_service import VerticalConversionMode

logger = logging.getLogger(__name__)

ALLOWED_CLIP_COUNTS = {10, 30, 50, 100}


class ClippingError(Exception):
    """Base error for unified clipping orchestration."""
    pass


class ClippingValidationError(ClippingError):
    """Raised when clipping job inputs are invalid."""
    pass


class ClippingNotFoundError(ClippingError):
    """Raised when a video or clipping job is not found."""
    pass


class ClippingConflictError(ClippingError):
    """Raised when retrying or modifying a clipping job in an invalid state."""
    pass


class ClippingWorkerUnavailableError(ClippingError):
    """Raised when the bounded clipping worker is not running."""
    pass


class ClippingQueueFullError(ClippingError):
    """Raised when the clipping queue is at capacity."""
    pass


def _sanitize_error(message: str) -> str:
    cleaned = re.sub(r"[A-Za-z]:\\[^\s\"'<>|]+", "<path>", str(message))
    cleaned = re.sub(r"/(?:[\w.-]+/)+[\w.-]+", "<path>", cleaned)
    return cleaned[:300].strip() or "Processing failed."


class ClippingWorker:
    """Bounded single-worker executor protecting 16 GB RAM / CPU systems."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._executor: Optional[ThreadPoolExecutor] = None
        self._shutting_down = False
        self._pending_job_ids: Set[str] = set()
        self._futures: Set[Future] = set()
        self._cancel_events: Dict[str, threading.Event] = {}

    def get_cancel_event(self, job_id: str) -> threading.Event:
        with self._lock:
            ev = self._cancel_events.get(job_id)
            if ev is None:
                ev = threading.Event()
                self._cancel_events[job_id] = ev
            return ev

    def request_cancel(self, job_id: str) -> None:
        with self._lock:
            ev = self._cancel_events.get(job_id)
            if ev is None:
                ev = threading.Event()
                self._cancel_events[job_id] = ev
            ev.set()

    def clear_cancel(self, job_id: str) -> None:
        with self._lock:
            ev = self._cancel_events.get(job_id)
            if ev is not None:
                ev.clear()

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
            self._executor = ThreadPoolExecutor(
                max_workers=1,
                thread_name_prefix="clippora-unified",
            )
            logger.info("ClippingWorker started (concurrency=1).")

    def shutdown(self, wait: bool = True) -> None:
        with self._lock:
            self._shutting_down = True
            executor = self._executor
            self._executor = None

        if executor is not None:
            with self._lock:
                for ev in self._cancel_events.values():
                    ev.set()
            executor.shutdown(wait=wait, cancel_futures=True)
            with self._lock:
                self._pending_job_ids.clear()
                self._futures.clear()
                self._cancel_events.clear()
            logger.info("ClippingWorker shut down cleanly.")

    def submit_job(self, job_id: str) -> Future:
        with self._lock:
            if self._executor is None or self._shutting_down:
                raise ClippingWorkerUnavailableError("Clipping worker is not running.")
            if len(self._pending_job_ids) >= settings.rendering_max_queued_jobs:
                raise ClippingQueueFullError("Clipping queue is currently full.")
            self._pending_job_ids.add(job_id)
            try:
                future = self._executor.submit(self._execute_clipping_job, job_id)
            except Exception as exc:
                self._pending_job_ids.discard(job_id)
                raise ClippingWorkerUnavailableError(f"Failed to submit job: {exc}") from exc
            self._futures.add(future)
            future.add_done_callback(lambda f: self._on_done(job_id, f))
            return future

    def _on_done(self, job_id: str, future: Future) -> None:
        with self._lock:
            self._pending_job_ids.discard(job_id)
            self._futures.discard(future)
            self._cancel_events.pop(job_id, None)

    def _execute_clipping_job(self, job_id: str) -> None:
        settings.init_storage()
        job = get_clipping_job(job_id)
        if not job or job["status"] == "cancelled":
            return
        cancel_event = self.get_cancel_event(job_id)
        if cancel_event.is_set() or self._shutting_down:
            update_clipping_job(
                job_id,
                status="cancelled",
                current_stage="cancelled",
                status_message="Clipping job cancelled.",
                set_completed=True,
            )
            return

        video_id = job["video_id"]
        requested_count = int(job["requested_clip_count"])
        video = get_video_by_id(video_id)
        if not video:
            update_clipping_job(
                job_id,
                status="failed",
                current_stage="failed",
                error_message="Source video record was not found.",
                set_completed=True,
            )
            return

        stored_name = Path(video["stored_filename"]).name
        try:
            video_path = get_storage_backend().get_local_path(
                build_video_key(stored_name),
                must_exist=True,
            )
        except StorageError:
            update_clipping_job(
                job_id,
                status="failed",
                current_stage="failed",
                error_message="Source video file is missing from storage.",
                set_completed=True,
            )
            return

        temp_audio_path = settings.audio_dir / f"clipping_{job_id}_{uuid.uuid4().hex}.wav"
        chunk0_audio_path = settings.audio_dir / f"clipping_{job_id}_chunk0_{uuid.uuid4().hex}.wav"
        extracted_audio: Optional[Path] = None
        extracted_chunk0: Optional[Path] = None
        priority_render_threads: List[threading.Thread] = []

        def _register_chunk_live_segments(chunk_out: ChunkTranscriptionOutput) -> None:
            segs = [
                {
                    "start_time": round(chunk_out.chunk_start + float(s.start), 4),
                    "end_time": round(chunk_out.chunk_start + float(s.end), 4),
                    "text": s.text,
                }
                for s in chunk_out.result.segments
            ]
            if segs:
                register_live_transcript_segments(video_id, segs)

        try:
            job_t0 = time.perf_counter()
            update_video_status(video_id, "PROCESSING")
            update_clipping_job(
                job_id,
                status="processing",
                current_stage="extracting_audio",
                progress_percentage=10.0,
                clear_error_message=True,
                clear_status_message=True,
                set_started=True,
            )

            # Reuse existing transcript if already completed, otherwise transcribe
            existing_transcript = get_transcript_with_segments(video_id)
            incremental_selection = None
            incremental_coordinator: Optional[IncrementalMomentCoordinator] = None
            render_job_id = job.get("render_job_id")
            render_cfg = {
                "video_id": video_id,
                "requested_output_count": requested_count,
                "conversion_mode": VerticalConversionMode.FIT.value,
                "subtitles_enabled": True,
                "subtitle_format": SubtitleFormat.SRT.value,
                "subtitle_preset": SubtitleStylePreset.CLASSIC.value,
                "custom_subtitle_style": None,
                "output_width": 720,
                "output_height": 1280,
                "single_pass": True,
            }

            if not existing_transcript:
                chunk_dur = settings.transcription_chunk_duration_seconds
                chunk_overlap = settings.transcription_chunk_overlap_seconds
                known_video_dur = float(video.get("duration_seconds") or 0.0)
                early_lock = threading.Lock()
                priority_dispatched = 0
                priority_target = min(3, requested_count)
                priority_render_lock = threading.Lock()

                def _dispatch_priority_batch(cands_to_render: List[Any]) -> None:
                    nonlocal render_job_id, priority_dispatched
                    if not cands_to_render:
                        return
                    with early_lock:
                        existing_cids = (
                            {it["candidate_id"] for it in list_render_job_items(render_job_id)}
                            if render_job_id and get_render_job(render_job_id)
                            else set()
                        )
                        filtered = [c for c in cands_to_render if c.candidate_id not in existing_cids]
                        if not filtered:
                            return
                        base_idx = len(existing_cids)
                        items_payload = [
                            {
                                "id": str(uuid.uuid4()),
                                "candidate_id": c.candidate_id,
                                "item_index": base_idx + idx,
                                "start_time": c.start_time,
                                "end_time": c.end_time,
                            }
                            for idx, c in enumerate(filtered)
                        ]
                        if not render_job_id or not get_render_job(render_job_id):
                            render_job_id = str(uuid.uuid4())
                            create_render_job(
                                job_id=render_job_id,
                                video_id=video_id,
                                items=items_payload,
                                request_config_json=json.dumps(render_cfg),
                            )
                        else:
                            append_render_job_items(render_job_id, video_id, items_payload)
                        priority_dispatched += len(filtered)
                        active_rjob_id = render_job_id
                        update_clipping_job(
                            job_id,
                            render_job_id=active_rjob_id,
                            current_stage="rendering_priority" if priority_dispatched <= priority_target else "creating_clips",
                            status_message=f"Rendering first {min(priority_target, priority_dispatched)} priority clips...",
                        )

                    def _run_priority_render() -> None:
                        with priority_render_lock:
                            if cancel_event.is_set() or self._shutting_down:
                                return
                            get_rendering_worker().render_pending_items_incremental(
                                active_rjob_id,
                                priority=True,
                            )

                    t_pr = threading.Thread(
                        target=_run_priority_render,
                        name=f"clippora-priority-render-{job_id[:8]}",
                        daemon=True,
                    )
                    t_pr.start()
                    priority_render_threads.append(t_pr)

                priority_chunk0_out: Optional[ChunkTranscriptionOutput] = None
                if known_video_dur > chunk_dur + chunk_overlap:
                    # Phase 9.2: Extract and transcribe Chunk 0 (0-303s) immediately
                    t_c0_ext = time.perf_counter()
                    update_clipping_job(
                        job_id,
                        current_stage="transcribing_priority",
                        progress_percentage=12.0,
                        status_message="Processing priority segment (0-5 min)...",
                    )
                    ok0, extracted_chunk0, err0 = extract_audio_from_video(
                        video_path=video_path,
                        output_path=chunk0_audio_path,
                        overwrite=True,
                        start_time=0.0,
                        duration_seconds=chunk_dur + chunk_overlap,
                    )
                    if not ok0 or extracted_chunk0 is None:
                        err_lower = (err0 or "").lower()
                        if "no audio stream" in err_lower:
                            raise ClippingError("Video contains no audio stream to transcribe.")
                        raise ClippingError("Failed to extract priority audio segment.")
                    logger.info(
                        "Clipping stage=chunk0_extract job_id=%s video_id=%s duration=%.3fs",
                        job_id,
                        video_id,
                        time.perf_counter() - t_c0_ext,
                    )

                    t_c0_tr = time.perf_counter()
                    get_whisper_model_manager().get_model()
                    res0 = transcribe_audio_file(
                        audio_path=extracted_chunk0,
                        language=None,
                        raise_on_empty=False,
                    )
                    c0_end = round(min(known_video_dur, chunk_dur + chunk_overlap), 4)
                    priority_chunk0_out = ChunkTranscriptionOutput(
                        chunk_index=0,
                        chunk_start=0.0,
                        chunk_end=c0_end,
                        result=res0,
                    )
                    _register_chunk_live_segments(priority_chunk0_out)
                    logger.info(
                        "Clipping stage=chunk0_transcribe job_id=%s video_id=%s duration=%.3fs",
                        job_id,
                        video_id,
                        time.perf_counter() - t_c0_tr,
                    )

                    planned_windows = compute_chunk_windows(known_video_dur, chunk_dur, chunk_overlap)
                    incremental_coordinator = IncrementalMomentCoordinator(
                        video_id=video_id,
                        total_chunks=len(planned_windows),
                        requested_count=requested_count,
                        video_duration=known_video_dur,
                    )
                    t_c0_det = time.perf_counter()
                    inc_snap0 = incremental_coordinator.process_chunk(priority_chunk0_out)
                    ready0 = incremental_coordinator.pop_ready_candidates_for_render(
                        max_new=priority_target
                    )
                    logger.info(
                        "Clipping stage=chunk0_detect job_id=%s video_id=%s ready=%d duration=%.3fs",
                        job_id,
                        video_id,
                        len(ready0),
                        time.perf_counter() - t_c0_det,
                    )
                    if ready0:
                        _dispatch_priority_batch(ready0)
                    update_clipping_job(
                        job_id,
                        progress_percentage=22.0,
                        incremental_progress_json=json.dumps(inc_snap0.to_dict()),
                    )

                if cancel_event.is_set() or self._shutting_down:
                    raise TranscriptionCancelledError("Clipping job cancelled.")

                t_aud0 = time.perf_counter()
                ok, extracted_audio, extract_err = extract_audio_from_video(
                    video_path=video_path,
                    output_path=temp_audio_path,
                    overwrite=True,
                )
                if not ok or extracted_audio is None:
                    err_lower = (extract_err or "").lower()
                    if "no audio stream" in err_lower:
                        raise ClippingError("Video contains no audio stream to transcribe.")
                    raise ClippingError("Failed to extract audio from the video file.")
                logger.info(
                    "Clipping stage=extracting_audio job_id=%s video_id=%s duration=%.3fs",
                    job_id,
                    video_id,
                    time.perf_counter() - t_aud0,
                )

                update_clipping_job(
                    job_id,
                    current_stage="transcribing",
                    progress_percentage=25.0 if priority_chunk0_out else 15.0,
                )
                t_tr0 = time.perf_counter()

                audio_dur = get_audio_duration_seconds(extracted_audio)
                if audio_dur > chunk_dur:
                    def _on_chunks_planned(total_chunks: int) -> None:
                        nonlocal incremental_coordinator
                        if incremental_coordinator is None:
                            incremental_coordinator = IncrementalMomentCoordinator(
                                video_id=video_id,
                                total_chunks=total_chunks,
                                requested_count=requested_count,
                                video_duration=float(video.get("duration_seconds") or audio_dur),
                            )

                    def _on_chunk_completed(chunk_out: ChunkTranscriptionOutput) -> None:
                        coord = incremental_coordinator
                        if coord is None:
                            return
                        _register_chunk_live_segments(chunk_out)
                        inc_snap = coord.process_chunk(chunk_out)
                        needed_priority = max(0, priority_target - priority_dispatched)
                        if needed_priority > 0:
                            ready_cands = coord.pop_ready_candidates_for_render(
                                max_new=needed_priority
                            )
                            if ready_cands:
                                _dispatch_priority_batch(ready_cands)
                        update_clipping_job(
                            job_id,
                            incremental_progress_json=json.dumps(
                                coord.get_progress_snapshot().to_dict()
                            ),
                        )

                    def _on_chunk_progress(snap: ChunkProgressSnapshot) -> None:
                        pct = 15.0 + (snap.percentage / 100.0) * 30.0
                        update_clipping_job(
                            job_id,
                            progress_percentage=round(pct, 1),
                            chunk_progress_json=json.dumps(snap.to_dict()),
                        )

                    raw_result, final_snap = transcribe_audio_chunked(
                        audio_path=extracted_audio,
                        job_id=job_id,
                        language=None,
                        cancel_event=cancel_event,
                        progress_callback=_on_chunk_progress,
                        on_chunks_planned=_on_chunks_planned,
                        on_chunk_completed=_on_chunk_completed,
                        priority_chunk_0_output=priority_chunk0_out,
                    )
                    update_clipping_job(
                        job_id,
                        progress_percentage=45.0,
                        chunk_progress_json=json.dumps(final_snap.to_dict()),
                    )
                else:
                    def _on_transcribe_progress(done_sec: float, total_sec: float) -> None:
                        if total_sec > 0.0:
                            pct = 15.0 + min(1.0, done_sec / total_sec) * 30.0
                            update_clipping_job(job_id, progress_percentage=round(pct, 1))

                    raw_result = transcribe_audio_file(
                        audio_path=extracted_audio,
                        language=None,
                        progress_callback=_on_transcribe_progress,
                    )
                formatted = format_and_validate_transcript(raw_result)
                save_transcript(
                    video_id=video_id,
                    formatted_transcript=formatted,
                    status="COMPLETED",
                )
                unregister_live_transcript_segments(video_id)
                logger.info(
                    "Clipping stage=transcribing job_id=%s video_id=%s model=%s beam=%d threads=%d duration=%.3fs",
                    job_id,
                    video_id,
                    settings.whisper_model_size,
                    settings.whisper_beam_size,
                    settings.whisper_cpu_threads,
                    time.perf_counter() - t_tr0,
                )

            if cancel_event.is_set() or self._shutting_down:
                raise TranscriptionCancelledError("Clipping job cancelled.")

            # Stage 3: AI Moment Detection & Candidate Selection
            update_clipping_job(
                job_id,
                current_stage="detecting_moments",
                progress_percentage=45.0,
            )
            t_mom0 = time.perf_counter()
            if incremental_coordinator is not None:
                selection = incremental_coordinator.finalize()
                update_clipping_job(
                    job_id,
                    incremental_progress_json=json.dumps(
                        incremental_coordinator.get_progress_snapshot().to_dict()
                    ),
                )
            else:
                selection = detect_moments_for_video(
                    video_id=video_id,
                    requested_count=requested_count,
                )
            selected_clips = selection.selected_candidates
            found_count = len(selected_clips)
            logger.info(
                "Clipping stage=detecting_moments job_id=%s video_id=%s requested=%d found=%d duration=%.3fs",
                job_id,
                video_id,
                requested_count,
                found_count,
                time.perf_counter() - t_mom0,
            )

            if found_count == 0:
                update_video_status(video_id, "FAILED")
                update_clipping_job(
                    job_id,
                    found_clip_count=0,
                    status="failed",
                    current_stage="failed",
                    progress_percentage=100.0,
                    status_message="No suitable spoken moments were found in this video.",
                    error_message="No suitable spoken moments were found in this video.",
                    set_completed=True,
                )
                return

            count_note: Optional[str] = None
            if found_count < requested_count:
                count_note = (
                    f"Only {found_count} suitable moments were found out of "
                    f"{requested_count} requested."
                )

            # Wait for any active priority render threads before appending remaining clips
            for t_pr in priority_render_threads:
                t_pr.join(timeout=300.0)

            # Stage 4: Create or append deduplicated remaining clips to batch render job
            existing_render_cids = (
                {it["candidate_id"] for it in list_render_job_items(render_job_id)}
                if render_job_id and get_render_job(render_job_id)
                else set()
            )
            remaining_clips = [c for c in selected_clips if c.candidate_id not in existing_render_cids]
            base_render_idx = len(existing_render_cids)
            render_items_payload = [
                {
                    "id": str(uuid.uuid4()),
                    "candidate_id": cand.candidate_id,
                    "item_index": base_render_idx + idx,
                    "start_time": cand.start_time,
                    "end_time": cand.end_time,
                }
                for idx, cand in enumerate(remaining_clips)
            ]
            if not render_job_id or not get_render_job(render_job_id):
                render_job_id = str(uuid.uuid4())
                create_render_job(
                    job_id=render_job_id,
                    video_id=video_id,
                    items=render_items_payload,
                    request_config_json=json.dumps(render_cfg),
                )
            elif render_items_payload:
                append_render_job_items(render_job_id, video_id, render_items_payload)

            update_clipping_job(
                job_id,
                render_job_id=render_job_id,
                found_clip_count=found_count,
                current_stage="creating_clips",
                progress_percentage=55.0,
                status_message=count_note,
            )

            if cancel_event.is_set() or self._shutting_down:
                raise TranscriptionCancelledError("Clipping job cancelled.")

            t_ren0 = time.perf_counter()
            logger.info(
                "Clipping stage=creating_clips_priority job_id=%s video_id=%s total=%d priority_batch=%d",
                job_id,
                video_id,
                found_count,
                min(3, found_count),
            )
            get_rendering_worker()._execute_batch_job(render_job_id)
            if incremental_coordinator is not None:
                for it in list_render_job_items(render_job_id):
                    if it["status"] == "completed":
                        incremental_coordinator.mark_candidate_rendered(it["candidate_id"])
                update_clipping_job(
                    job_id,
                    incremental_progress_json=json.dumps(
                        incremental_coordinator.get_progress_snapshot().to_dict()
                    ),
                )
            logger.info(
                "Clipping stage=rendering job_id=%s video_id=%s preset=%s duration=%.3fs total_job_duration=%.3fs",
                job_id,
                video_id,
                settings.rendering_preset,
                time.perf_counter() - t_ren0,
                time.perf_counter() - job_t0,
            )

            final_render = get_render_job(render_job_id)
            if not final_render:
                raise ClippingError("Rendering job record disappeared unexpectedly.")

            r_status = final_render["status"]
            if r_status == "completed":
                update_video_status(video_id, "READY")
                update_clipping_job(
                    job_id,
                    status="completed",
                    current_stage="completed",
                    progress_percentage=100.0,
                    status_message=count_note,
                    set_completed=True,
                )
            elif r_status == "partially_completed":
                update_video_status(video_id, "READY")
                update_clipping_job(
                    job_id,
                    status="partially_completed",
                    current_stage="partially_completed",
                    progress_percentage=100.0,
                    status_message=count_note
                    or f"{final_render['completed_clips']} clips completed, {final_render['failed_clips']} failed.",
                    error_message=final_render.get("error_summary"),
                    set_completed=True,
                )
            else:
                update_video_status(video_id, "FAILED")
                update_clipping_job(
                    job_id,
                    status="failed",
                    current_stage="failed",
                    progress_percentage=100.0,
                    error_message=final_render.get("error_summary")
                    or "Clip rendering failed.",
                    set_completed=True,
                )

        except TranscriptionCancelledError:
            logger.info("Unified clipping job %s cancelled cleanly.", job_id)
            if render_job_id:
                cancel_queued_render_job(render_job_id)
                update_render_job_state(render_job_id, status="cancelled", current_stage="cancelled", set_completed=True)
            update_clipping_job(
                job_id,
                status="cancelled",
                current_stage="cancelled",
                status_message="Clipping job cancelled.",
                set_completed=True,
            )
        except Exception as exc:
            safe_msg = _sanitize_error(str(exc))
            logger.exception("Unified clipping job %s failed: %s", job_id, safe_msg)
            update_video_status(video_id, "FAILED")
            update_clipping_job(
                job_id,
                status="failed",
                current_stage="failed",
                error_message=safe_msg,
                set_completed=True,
            )
        finally:
            unregister_live_transcript_segments(video_id)
            if temp_audio_path.exists():
                temp_audio_path.unlink(missing_ok=True)
            if extracted_audio and extracted_audio.exists():
                extracted_audio.unlink(missing_ok=True)
            if chunk0_audio_path.exists():
                chunk0_audio_path.unlink(missing_ok=True)
            if extracted_chunk0 and extracted_chunk0.exists():
                extracted_chunk0.unlink(missing_ok=True)


_clipping_worker = ClippingWorker()


def get_clipping_worker() -> ClippingWorker:
    return _clipping_worker


def submit_clipping_job_for_video(video_id: str, requested_clip_count: int) -> Dict[str, Any]:
    if requested_clip_count not in ALLOWED_CLIP_COUNTS:
        raise ClippingValidationError(
            f"requested_clip_count must be one of {sorted(ALLOWED_CLIP_COUNTS)}."
        )
    try:
        dispatcher = get_worker_dispatcher()
    except WorkerConfigurationError as exc:
        raise ClippingWorkerUnavailableError(str(exc)) from exc
    if not dispatcher.is_running("clipping"):
        raise ClippingWorkerUnavailableError("Clipping worker is not running.")

    job_id = str(uuid.uuid4())
    try:
        job_row, created_new = create_clipping_job(
            job_id=job_id,
            video_id=video_id,
            requested_clip_count=requested_clip_count,
        )
    except LookupError as exc:
        raise ClippingNotFoundError(str(exc)) from exc

    if created_new:
        try:
            dispatcher.dispatch_clipping_job(job_row["id"])
        except (ClippingWorkerUnavailableError, ClippingQueueFullError) as exc:
            update_clipping_job(
                job_row["id"],
                status="failed",
                current_stage="failed",
                error_message=str(exc),
                set_completed=True,
            )
            raise
    return job_row


def cancel_clipping_job(job_id: str) -> Dict[str, Any]:
    """Cancel a queued or active unified clipping job at a safe processing boundary."""
    job = get_clipping_job(job_id)
    if not job:
        raise ClippingNotFoundError(f"Clipping job '{job_id}' not found.")
    if job["status"] not in ("queued", "processing"):
        raise ClippingConflictError(
            f"Clipping job '{job_id}' cannot be cancelled in status '{job['status']}'."
        )

    get_worker_dispatcher().cancel_job("clipping", job_id)
    render_job_id = job.get("render_job_id")
    if render_job_id:
        cancel_queued_render_job(render_job_id)
        update_render_job_state(render_job_id, status="cancelled", current_stage="cancelled", set_completed=True)

    updated = update_clipping_job(
        job_id,
        status="cancelled",
        current_stage="cancelled",
        status_message="Clipping job cancelled.",
        set_completed=True,
    )
    if not updated:
        raise ClippingNotFoundError(f"Clipping job '{job_id}' not found.")
    return updated


def retry_clipping_job(job_id: str) -> Dict[str, Any]:
    job = get_clipping_job(job_id)
    if not job:
        raise ClippingNotFoundError(f"Clipping job '{job_id}' not found.")
    if job["status"] not in ("failed", "partially_completed", "cancelled"):
        raise ClippingConflictError(
            f"Clipping job '{job_id}' cannot be retried in status '{job['status']}'."
        )

    try:
        dispatcher = get_worker_dispatcher()
    except WorkerConfigurationError as exc:
        raise ClippingWorkerUnavailableError(str(exc)) from exc
    if not dispatcher.is_running("clipping"):
        raise ClippingWorkerUnavailableError("Clipping worker is not running.")

    render_job_id = job.get("render_job_id")
    if render_job_id:
        requeue_failed_render_job_items(render_job_id)

    updated = update_clipping_job(
        job_id,
        status="queued",
        current_stage="queued",
        progress_percentage=0.0,
        clear_error_message=True,
        clear_completed=True,
    )
    if not updated:
        raise ClippingNotFoundError(f"Clipping job '{job_id}' not found.")
    get_clipping_worker().clear_cancel(job_id)
    dispatcher.dispatch_clipping_job(job_id)
    return updated


def build_clipping_job_status_payload(job: Dict[str, Any]) -> Dict[str, Any]:
    """Assemble live status + generated clips for a unified clipping job."""
    video = get_video_by_id(job["video_id"])
    source_filename = video["original_filename"] if video else "video.mp4"
    thumbnail_url = (
        f"/api/videos/{job['video_id']}/thumbnail"
        if video and video.get("thumbnail_status") == "COMPLETED"
        else None
    )

    stage = job["current_stage"]
    progress = float(job["progress_percentage"])
    clips_out: List[Dict[str, Any]] = []
    completed_clip_count = 0
    failed_clip_count = 0
    remaining_clip_count = 0

    render_job_id = job.get("render_job_id")
    if render_job_id:
        render_job = get_render_job(render_job_id)
        if render_job and job["status"] == "processing":
            r_stage = render_job.get("current_stage") or ""
            if r_stage in ("generating_subtitles", "burning_subtitles"):
                stage = "adding_subtitles"
            elif r_stage in ("extracting_clip", "converting_vertical"):
                stage = "creating_clips"
            r_pct = float(render_job.get("progress_percentage") or 0.0)
            progress = round(min(98.0, 50.0 + r_pct * 0.48), 2)

        for item in list_render_job_items(render_job_id):
            is_ready = (
                item["status"] == "completed"
                and bool(item.get("final_output_filename"))
                and bool(item.get("burned_clip_id"))
            )
            if item["status"] == "completed":
                completed_clip_count += 1
            elif item["status"] == "failed":
                failed_clip_count += 1
            elif item["status"] in ("queued", "processing"):
                remaining_clip_count += 1

            clips_out.append(
                {
                    "item_id": item["id"],
                    "clip_id": item.get("extracted_clip_id"),
                    "burned_clip_id": item.get("burned_clip_id"),
                    "candidate_id": item["candidate_id"],
                    "item_index": item["item_index"],
                    "start_time": item["start_time"],
                    "end_time": item["end_time"],
                    "duration_seconds": item.get("final_duration_seconds")
                    or round(float(item["end_time"]) - float(item["start_time"]), 2),
                    "file_size": item.get("final_file_size"),
                    "output_filename": item.get("final_output_filename"),
                    "source_filename": source_filename,
                    "subtitles_burned": bool(item.get("burned_clip_id")),
                    "status": item["status"],
                    "error_message": item.get("error_message"),
                    "stream_url": f"/api/clips/{item['id']}/stream" if is_ready else None,
                    "download_url": f"/api/clips/{item['id']}/download" if is_ready else None,
                    "thumbnail_url": f"/api/clips/{item['id']}/thumbnail" if is_ready else thumbnail_url,
                }
            )

    found_total = job.get("found_clip_count") or len(clips_out)
    priority_target = min(3, found_total) if found_total > 0 else 0
    priority_clips_ready = priority_target > 0 and completed_clip_count >= priority_target
    is_background_processing = (
        job["status"] == "processing" and priority_clips_ready and remaining_clip_count > 0
    )

    status_message = job.get("status_message")
    if is_background_processing and not status_message:
        status_message = (
            f"First {priority_target} clips ready — "
            f"{remaining_clip_count} remaining clip{'s' if remaining_clip_count != 1 else ''} processing in background."
        )

    transcription_progress = None
    raw_cp = job.get("chunk_progress_json")
    if raw_cp:
        try:
            transcription_progress = json.loads(raw_cp)
        except Exception:
            transcription_progress = None

    incremental_detection = None
    raw_inc = job.get("incremental_progress_json")
    if raw_inc:
        try:
            incremental_detection = json.loads(raw_inc)
        except Exception:
            incremental_detection = None

    return {
        "job_id": job["id"],
        "video_id": job["video_id"],
        "render_job_id": render_job_id,
        "status": job["status"],
        "current_stage": stage,
        "progress_percentage": progress,
        "requested_clip_count": job["requested_clip_count"],
        "found_clip_count": job.get("found_clip_count"),
        "completed_clip_count": completed_clip_count,
        "failed_clip_count": failed_clip_count,
        "remaining_clip_count": remaining_clip_count,
        "priority_clips_ready": priority_clips_ready,
        "is_background_processing": is_background_processing,
        "transcription_progress": transcription_progress,
        "incremental_detection": incremental_detection,
        "status_message": status_message,
        "error_message": job.get("error_message"),
        "created_at": str(job["created_at"]),
        "started_at": str(job["started_at"]) if job.get("started_at") is not None else None,
        "completed_at": str(job["completed_at"]) if job.get("completed_at") is not None else None,
        "updated_at": str(job["updated_at"]),
        "clips": clips_out,
    }
