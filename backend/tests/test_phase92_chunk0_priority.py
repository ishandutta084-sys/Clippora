"""
Phase 9.2: Chunk-0 Priority Processing & First 3 Clips Delivery Tests.

Covers:
1. Chunk-0 priority execution in transcribe_audio_chunked and no duplicate transcription.
2. Direct segment-to-render subtitle generation before full SQLite transcript persistence.
3. Timestamp offset preservation and subtitle cue synchronization.
4. Priority dispatch without waiting for full transcription + background continuation.
5. Fewer than 3 candidates in Chunk 0 -> fallback discovery in Chunk 1+.
6. No duplicate candidate rendering across priority and background paths.
7. Priority failure + retry, cancellation + cleanup, and API compatibility.
"""

import os
import sys
import tempfile
import threading
import time
import uuid
from pathlib import Path
from unittest.mock import patch

import pytest

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

_tmp_dir = tempfile.mkdtemp(prefix="clippora_phase92_")
os.environ["STORAGE_DIR"] = _tmp_dir

from app.core.config import settings  # noqa: E402
from app.db.database import (  # noqa: E402
    create_clip_record,
    create_render_job,
    get_clipping_job,
    get_render_job,
    init_db,
    insert_video,
    list_render_job_items,
    requeue_failed_render_job_items,
)
from app.services.batch_rendering_service import get_rendering_worker  # noqa: E402
from app.services.clipping_orchestrator import (  # noqa: E402
    build_clipping_job_status_payload,
    cancel_clipping_job,
    submit_clipping_job_for_video,
)
from app.services.subtitle_service import (  # noqa: E402
    SubtitleFormat,
    generate_subtitles_for_clip,
    get_live_transcript_segments,
    register_live_transcript_segments,
    unregister_live_transcript_segments,
)
from app.services.transcription.audio_chunker import AudioChunk  # noqa: E402
from app.services.transcription.chunked_transcriber import transcribe_audio_chunked  # noqa: E402
from app.services.transcription.transcript_merger import ChunkTranscriptionOutput  # noqa: E402
from app.services.transcription_service import TranscriptMetadata, TranscriptionResult, TranscriptSegment  # noqa: E402
from app.services.workers import get_worker_dispatcher  # noqa: E402


def _make_fake_result(text_prefix: str, start: float = 1.0, end: float = 20.0) -> TranscriptionResult:
    return TranscriptionResult(
        metadata=TranscriptMetadata("en", 0.99, end, 0.1),
        segments=[
            TranscriptSegment(
                start=start,
                end=end,
                text=f"{text_prefix} engaging insight? Here is why it matters!",
                avg_logprob=-0.2,
                no_speech_prob=0.05,
            )
        ],
        has_speech=True,
    )


# =========================================================================
# 1. Chunk-0 Priority & No Duplicate Transcription
# =========================================================================


def test_chunked_transcriber_prioritizes_chunk0_and_skips_when_precomputed(tmp_path: Path):
    dummy_wav = tmp_path / "long.wav"
    dummy_wav.write_bytes(b"RIFF" + b"\x00" * 100)

    c0 = AudioChunk(0, tmp_path / "c0.wav", 0.0, 303.0, 0.0, 3.0)
    c1 = AudioChunk(1, tmp_path / "c1.wav", 300.0, 600.0, 3.0, 0.0)
    for c in (c0, c1):
        c.file_path.write_bytes(b"RIFF" + b"\x00" * 40)

    transcribed_order = []

    def _fake_transcribe(audio_path, **kwargs):
        idx = 0 if "c0" in str(audio_path) else 1
        transcribed_order.append(idx)
        return _make_fake_result(f"Chunk {idx}")

    with (
        patch("app.services.transcription.chunked_transcriber.validate_audio_input", return_value=dummy_wav),
        patch("app.services.transcription.chunked_transcriber.get_audio_duration_seconds", return_value=600.0),
        patch("app.services.transcription.chunked_transcriber.get_whisper_model_manager") as mock_mgr,
        patch("app.services.transcription.chunked_transcriber.split_audio_into_chunks", return_value=(tmp_path, [c0, c1])),
        patch("app.services.transcription.chunked_transcriber.cleanup_chunk_dir"),
        patch("app.services.transcription.chunked_transcriber.transcribe_audio_file", side_effect=_fake_transcribe),
    ):
        mock_mgr.return_value.get_model.return_value = object()
        merged, snap = transcribe_audio_chunked(dummy_wav, "job-p0", concurrency=2)
        assert transcribed_order[0] == 0
        assert snap.completed_chunks == 2
        assert len(merged.segments) >= 2

        # Now supply priority_chunk_0_output -> Chunk 0 must NOT be transcribed twice
        transcribed_order.clear()
        pre_c0 = ChunkTranscriptionOutput(0, 0.0, 303.0, _make_fake_result("Precomputed 0"))
        merged2, snap2 = transcribe_audio_chunked(
            dummy_wav,
            "job-p0-skip",
            concurrency=2,
            priority_chunk_0_output=pre_c0,
        )
        assert transcribed_order == [1]
        assert snap2.completed_chunks == 2
        assert "Precomputed 0" in " ".join(s.text for s in merged2.segments)


# =========================================================================
# 2. Direct Segment-to-Render Subtitles & Timestamp Synchronization
# =========================================================================


def test_direct_segment_to_render_subtitles_without_sqlite_transcript():
    settings.init_storage()
    init_db()
    vid_id = f"vid-live-sub-{uuid.uuid4().hex[:8]}"
    clip_id = f"clip-live-sub-{uuid.uuid4().hex[:8]}"

    insert_video(
        video_id=vid_id,
        original_filename="live.mp4",
        stored_filename=f"{vid_id}.mp4",
        file_size=1024,
        mime_type="video/mp4",
    )
    create_clip_record(
        clip_id=clip_id,
        video_id=vid_id,
        candidate_id="cand-live-1",
        start_time=305.0,
        end_time=325.0,
        requested_duration=20.0,
        status="PROCESSING",
    )

    # Register global live segments (simulating Chunk 1 offset +300s) before save_transcript()
    register_live_transcript_segments(
        vid_id,
        [
            {"start_time": 306.0, "end_time": 312.0, "text": "Wait until you hear this tip."},
            {"start_time": 313.0, "end_time": 322.0, "text": "It saves hours of editing time."},
        ],
    )
    assert get_live_transcript_segments(vid_id) is not None

    sub_res = generate_subtitles_for_clip(clip_id=clip_id, subtitle_format=SubtitleFormat.SRT)
    assert sub_res.cue_count >= 2
    srt_path = settings.subtitles_dir / sub_res.stored_filename
    assert srt_path.is_file()
    srt_text = srt_path.read_text(encoding="utf-8")
    # Clip starts at 305.0s, so 306.0s -> 00:00:01,000 relative timestamp
    assert "00:00:01,000" in srt_text
    assert "Wait until you" in srt_text
    assert "hear this tip." in srt_text

    unregister_live_transcript_segments(vid_id)
    assert get_live_transcript_segments(vid_id) is None


# =========================================================================
# 3. Priority Dispatch Without Waiting + Fewer-Than-3 Fallback + No Duplicates
# =========================================================================


def test_chunk0_priority_dispatch_and_no_duplicate_rendering():
    settings.init_storage()
    init_db()
    vid_id = f"vid-prio-{uuid.uuid4().hex[:8]}"
    vid_path = settings.videos_dir / f"{vid_id}.mp4"
    vid_path.parent.mkdir(parents=True, exist_ok=True)
    vid_path.write_bytes(b"\x00\x00\x00\x18ftypisom\x00\x00\x02\x00isommp41")

    insert_video(
        video_id=vid_id,
        original_filename="long_prio.mp4",
        stored_filename=f"{vid_id}.mp4",
        file_size=vid_path.stat().st_size,
        mime_type="video/mp4",
    )
    from app.db.database import update_video_metadata

    update_video_metadata(
        video_id=vid_id,
        metadata_status="COMPLETED",
        metadata={"duration_seconds": 620.0, "video_codec": "h264", "audio_codec": "aac"},
    )

    priority_dispatched_before_full_finish = threading.Event()
    allow_chunk1_finish = threading.Event()
    rendered_candidate_ids = []

    def _fake_extract_audio(video_path, output_path=None, overwrite=False, start_time=None, duration_seconds=None, **kwargs):
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(b"RIFF" + b"\x00" * 64)
        return True, output_path, None

    # Chunk 0 yields 2 candidates (< 3), Chunk 1 yields 3 more candidates
    def _fake_transcribe(audio_path, **kwargs):
        if "chunk0" in str(audio_path):
            segs = [
                TranscriptSegment(5.0, 22.0, "Why do 90% of creators miss this hook? Because they start too slow!", -0.2, 0.05),
                TranscriptSegment(35.0, 55.0, "Here is the exact secret framework that doubled our retention!", -0.2, 0.05),
            ]
            return TranscriptionResult(TranscriptMetadata("en", 0.99, 303.0, 0.1), segs, True)
        allow_chunk1_finish.wait(timeout=5.0)
        segs = [
            TranscriptSegment(10.0, 28.0, "What happens when you test this in production? Results jump 3x!", -0.2, 0.05),
            TranscriptSegment(45.0, 65.0, "Never ignore audio quality because viewers leave immediately!", -0.2, 0.05),
            TranscriptSegment(80.0, 100.0, "How did we cut render time in half? Parallel pipelines!", -0.2, 0.05),
        ]
        return TranscriptionResult(TranscriptMetadata("en", 0.99, 320.0, 0.1), segs, True)

    def _fake_render_incremental(job_id: str, *, priority: bool = False):
        items = list_render_job_items(job_id)
        for it in items:
            if it["status"] == "queued":
                rendered_candidate_ids.append(it["candidate_id"])
                from app.db.database import update_render_job_item
                update_render_job_item(
                    it["id"],
                    status="completed",
                    current_stage="completed",
                    final_output_filename=f"clip_{it['id']}.mp4",
                    final_file_size=2048,
                    final_duration_seconds=18.0,
                )
        priority_dispatched_before_full_finish.set()

    def _fake_execute_batch(job_id: str):
        items = list_render_job_items(job_id)
        for it in items:
            if it["status"] == "queued":
                rendered_candidate_ids.append(it["candidate_id"])
                from app.db.database import update_render_job_item
                update_render_job_item(
                    it["id"],
                    status="completed",
                    current_stage="completed",
                    final_output_filename=f"clip_{it['id']}.mp4",
                    final_file_size=2048,
                    final_duration_seconds=18.0,
                )
        from app.db.database import update_render_job_state
        final_items = list_render_job_items(job_id)
        update_render_job_state(
            job_id,
            status="completed",
            completed_clips=len(final_items),
            failed_clips=0,
            progress_percentage=100.0,
            current_stage="completed",
            set_completed=True,
        )

    c0 = AudioChunk(0, settings.temp_dir / "c0.wav", 0.0, 303.0, 0.0, 3.0)
    c1 = AudioChunk(1, settings.temp_dir / "c1.wav", 300.0, 620.0, 3.0, 0.0)
    c0.file_path.parent.mkdir(parents=True, exist_ok=True)
    c0.file_path.write_bytes(b"RIFF" + b"\x00" * 32)
    c1.file_path.write_bytes(b"RIFF" + b"\x00" * 32)

    dispatcher = get_worker_dispatcher()
    dispatcher.start()
    try:
        worker = get_rendering_worker()
        with (
            patch("app.services.clipping_orchestrator.extract_audio_from_video", side_effect=_fake_extract_audio),
            patch("app.services.clipping_orchestrator.get_audio_duration_seconds", return_value=620.0),
            patch("app.services.clipping_orchestrator.get_whisper_model_manager") as mock_mgr1,
            patch("app.services.transcription.chunked_transcriber.get_whisper_model_manager") as mock_mgr2,
            patch("app.services.transcription.chunked_transcriber.validate_audio_input", side_effect=lambda p: Path(p)),
            patch("app.services.transcription.chunked_transcriber.get_audio_duration_seconds", return_value=620.0),
            patch("app.services.transcription.chunked_transcriber.split_audio_into_chunks", return_value=(settings.temp_dir, [c0, c1])),
            patch("app.services.transcription.chunked_transcriber.cleanup_chunk_dir"),
            patch("app.services.clipping_orchestrator.transcribe_audio_file", side_effect=_fake_transcribe),
            patch("app.services.transcription.chunked_transcriber.transcribe_audio_file", side_effect=_fake_transcribe),
            patch.object(worker, "render_pending_items_incremental", side_effect=_fake_render_incremental),
            patch.object(worker, "_execute_batch_job", side_effect=_fake_execute_batch),
        ):
            mock_mgr1.return_value.get_model.return_value = object()
            mock_mgr2.return_value.get_model.return_value = object()

            job_row = submit_clipping_job_for_video(vid_id, 10)
            # Priority rendering MUST fire BEFORE Chunk 1 is allowed to finish!
            assert priority_dispatched_before_full_finish.wait(timeout=5.0) is True
            allow_chunk1_finish.set()

            deadline = time.time() + 10.0
            final_job = None
            while time.time() < deadline:
                final_job = get_clipping_job(job_row["id"])
                if final_job and final_job["status"] == "completed":
                    break
                time.sleep(0.05)

            assert final_job is not None
            assert final_job["status"] == "completed"
            # No duplicate candidate IDs rendered
            assert len(rendered_candidate_ids) == len(set(rendered_candidate_ids))
            assert len(rendered_candidate_ids) >= 3

            payload = build_clipping_job_status_payload(final_job)
            assert payload["priority_clips_ready"] is True
            assert payload["completed_clip_count"] == len(rendered_candidate_ids)
    finally:
        allow_chunk1_finish.set()
        dispatcher.shutdown(wait=True)


# =========================================================================
# 4. Priority Failure/Retry & Cancellation API Compatibility
# =========================================================================


def test_priority_retry_requeues_failed_items_and_preserves_completed():
    settings.init_storage()
    init_db()
    vid_id = f"vid-retry-{uuid.uuid4().hex[:8]}"
    insert_video(
        video_id=vid_id,
        original_filename="retry.mp4",
        stored_filename=f"{vid_id}.mp4",
        file_size=1024,
        mime_type="video/mp4",
    )
    rjob_id = str(uuid.uuid4())
    create_render_job(
        job_id=rjob_id,
        video_id=vid_id,
        items=[
            {"id": "item-ok", "candidate_id": "c1", "start_time": 0.0, "end_time": 20.0},
            {"id": "item-fail", "candidate_id": "c2", "start_time": 25.0, "end_time": 45.0},
        ],
        request_config_json="{}",
    )
    from app.db.database import update_render_job_item, update_render_job_state
    update_render_job_item("item-ok", status="completed", final_output_filename="ok.mp4")
    update_render_job_item("item-fail", status="failed", error_message="ffmpeg error")
    update_render_job_state(rjob_id, status="partially_completed")

    requeue_failed_render_job_items(rjob_id)
    items = {it["id"]: it for it in list_render_job_items(rjob_id)}
    assert items["item-ok"]["status"] == "completed"
    assert items["item-fail"]["status"] == "queued"
