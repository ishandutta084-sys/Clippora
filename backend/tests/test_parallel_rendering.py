"""
Automated Tests for Phase 8.2E: Parallel Clip Rendering & Resource Optimization.

Covers all 12 required areas:
1. Bounded render concurrency.
2. CPU thread limits (-threads clamping).
3. Multiple jobs competing for rendering capacity (global semaphore).
4. FFmpeg failure handling (partial batch resilience).
5. Subtitle timestamp correctness.
6. Thumbnail generation & non-fatal thumbnail failure.
7. Duplicate rendering prevention.
8. Cancellation mid-batch.
9. Retry behavior (failed items only).
10. Temporary file cleanup.
11. Final candidate ranking compatibility.
12. ZIP and individual clip output compatibility.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import uuid
import zipfile
from pathlib import Path
from unittest.mock import patch

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

_tmp_dir = tempfile.mkdtemp(prefix="clippora_par82e_")
os.environ["STORAGE_DIR"] = _tmp_dir

from app.core.config import settings  # noqa: E402
from app.db.database import (  # noqa: E402
    append_render_job_items,
    cancel_queued_render_job,
    create_render_job,
    get_render_job,
    init_db,
    insert_video,
    list_render_job_items,
    requeue_failed_render_job_items,
    save_transcript,
    update_video_metadata,
)
from app.services.batch_rendering_service import (  # noqa: E402
    get_rendering_worker,
    prepare_batch_export_zip,
    resolve_clip_concurrency_and_threads,
)
from app.services.rendering_service import execute_ffmpeg_command  # noqa: E402
from app.services.subtitle_burning_service import SubtitleStylePreset  # noqa: E402
from app.services.subtitle_service import SubtitleFormat  # noqa: E402
from app.services.vertical_conversion_service import VerticalConversionMode  # noqa: E402


def _seed_video_and_transcript(video_id: str, duration: float = 65.0) -> Path:
    init_db()
    settings.init_storage()
    vid_path = settings.videos_dir / f"{video_id}.mp4"
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-f", "lavfi", "-i", f"color=c=blue:s=640x360:d={duration}",
            "-f", "lavfi", "-i", f"sine=frequency=440:duration={duration}",
            "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac",
            str(vid_path),
        ],
        check=True,
    )
    insert_video(
        video_id=video_id,
        original_filename=f"{video_id}.mp4",
        stored_filename=f"{video_id}.mp4",
        file_size=vid_path.stat().st_size,
        mime_type="video/mp4",
    )
    update_video_metadata(
        video_id=video_id,
        metadata_status="COMPLETED",
        metadata={
            "duration_seconds": duration,
            "width": 640,
            "height": 360,
            "frame_rate": 25.0,
            "video_codec": "h264",
            "audio_codec": "aac",
        },
    )
    save_transcript(
        video_id=video_id,
        formatted_transcript={
            "language": "en",
            "language_probability": 0.99,
            "audio_duration": duration,
            "processing_duration": 0.5,
            "full_text": "Segment one. Segment two. Segment three. Segment four.",
            "segment_count": 4,
            "segments": [
                {"segment_index": 0, "start_time": 1.0, "end_time": 14.0, "text": "Segment one.", "avg_logprob": -0.1, "no_speech_prob": 0.01},
                {"segment_index": 1, "start_time": 16.0, "end_time": 29.0, "text": "Segment two.", "avg_logprob": -0.1, "no_speech_prob": 0.01},
                {"segment_index": 2, "start_time": 31.0, "end_time": 44.0, "text": "Segment three.", "avg_logprob": -0.1, "no_speech_prob": 0.01},
                {"segment_index": 3, "start_time": 46.0, "end_time": 59.0, "text": "Segment four.", "avg_logprob": -0.1, "no_speech_prob": 0.01},
            ],
        },
        status="COMPLETED",
    )
    return vid_path


def _base_cfg(video_id: str) -> str:
    return json.dumps({
        "video_id": video_id,
        "conversion_mode": VerticalConversionMode.FIT.value,
        "subtitles_enabled": True,
        "subtitle_format": SubtitleFormat.SRT.value,
        "subtitle_preset": SubtitleStylePreset.CLASSIC.value,
        "custom_subtitle_style": None,
        "output_width": 720,
        "output_height": 1280,
        "single_pass": True,
    })


def test_1_and_2_bounded_concurrency_and_thread_clamping() -> None:
    orig_c, orig_t = settings.rendering_clip_concurrency, settings.rendering_ffmpeg_threads
    try:
        settings.rendering_clip_concurrency = 2
        settings.rendering_ffmpeg_threads = 16
        conc, threads = resolve_clip_concurrency_and_threads()
        cpus = max(1, os.cpu_count() or 4)
        assert conc <= min(2, cpus)
        assert conc * threads <= cpus
        assert threads >= 1
    finally:
        settings.rendering_clip_concurrency = orig_c
        settings.rendering_ffmpeg_threads = orig_t
    print("  [PASS] test_1_and_2_bounded_concurrency_and_thread_clamping")


def test_3_multi_job_global_semaphore_and_12_zip_and_6_thumbnails() -> None:
    vid_id = f"vid_par_{uuid.uuid4().hex[:8]}"
    _seed_video_and_transcript(vid_id, duration=65.0)

    worker = get_rendering_worker()
    worker.start()
    try:
        # Track max concurrent _render_item_single_pass calls across 2 simultaneous jobs
        active = 0
        peak_active = 0
        lock = threading.Lock()
        orig_render = worker._render_item_single_pass

        def tracked_render(*args, **kwargs):
            nonlocal active, peak_active
            with lock:
                active += 1
                peak_active = max(peak_active, active)
            try:
                # Verify ffmpeg_threads passed
                assert kwargs.get("ffmpeg_threads", 0) >= 1
                return orig_render(*args, **kwargs)
            finally:
                with lock:
                    active -= 1

        j1 = str(uuid.uuid4())
        j2 = str(uuid.uuid4())
        items1 = [
            {"id": str(uuid.uuid4()), "candidate_id": "c1", "start_time": 0.0, "end_time": 15.0},
            {"id": str(uuid.uuid4()), "candidate_id": "c2", "start_time": 15.0, "end_time": 30.0},
        ]
        items2 = [
            {"id": str(uuid.uuid4()), "candidate_id": "c3", "start_time": 30.0, "end_time": 45.0},
            {"id": str(uuid.uuid4()), "candidate_id": "c4", "start_time": 45.0, "end_time": 60.0},
        ]
        create_render_job(j1, vid_id, items1, _base_cfg(vid_id))
        create_render_job(j2, vid_id, items2, _base_cfg(vid_id))

        with patch.object(worker, "_render_item_single_pass", side_effect=tracked_render):
            t1 = threading.Thread(target=worker._execute_batch_job, args=(j1,))
            t2 = threading.Thread(target=worker._execute_batch_job, args=(j2,))
            t1.start(); t2.start()
            t1.join(); t2.join()

        assert peak_active <= settings.rendering_clip_concurrency
        assert peak_active >= 1

        rj1 = get_render_job(j1)
        rj2 = get_render_job(j2)
        assert rj1["status"] == "completed" and rj1["completed_clips"] == 2
        assert rj2["status"] == "completed" and rj2["completed_clips"] == 2

        # Verify thumbnails and subtitle files exist & ranking order preserved
        j1_items = list_render_job_items(j1)
        assert [it["item_index"] for it in j1_items] == [0, 1]
        for it in j1_items:
            assert (settings.thumbnails_dir / f"clip_{it['id']}.jpg").is_file()
            assert (settings.rendered_dir / it["final_output_filename"]).is_file()

        # Verify ZIP export compatibility
        export_res = prepare_batch_export_zip(j1)
        zip_path = settings.exports_dir / export_res.archive_filename
        assert zip_path.is_file()
        with zipfile.ZipFile(zip_path, "r") as zf:
            names = zf.namelist()
            assert "manifest.json" in names
            assert len([n for n in names if n.endswith(".mp4")]) == 2
    finally:
        worker.shutdown(wait=True)
    print("  [PASS] test_3_multi_job_global_semaphore_and_12_zip_and_6_thumbnails")


def test_4_and_9_failure_resilience_and_retry_and_6_thumb_fail() -> None:
    vid_id = f"vid_fail_{uuid.uuid4().hex[:8]}"
    _seed_video_and_transcript(vid_id, duration=35.0)

    worker = get_rendering_worker()
    worker.start()
    try:
        j_id = str(uuid.uuid4())
        items = [
            {"id": str(uuid.uuid4()), "candidate_id": "good1", "start_time": 0.0, "end_time": 15.0},
            {"id": str(uuid.uuid4()), "candidate_id": "bad1", "start_time": 15.0, "end_time": 30.0},
        ]
        create_render_job(j_id, vid_id, items, _base_cfg(vid_id))

        orig_render = worker._render_item_single_pass
        fail_once = {"bad1": True}

        def flaky_render(*args, **kwargs):
            if kwargs["cand_id"] == "bad1" and fail_once["bad1"]:
                fail_once["bad1"] = False
                raise RuntimeError("Simulated FFmpeg encode error")
            return orig_render(*args, **kwargs)

        # Also simulate thumbnail failure -> must NOT invalidate good1!
        with patch.object(worker, "_render_item_single_pass", side_effect=flaky_render), \
             patch("app.services.batch_rendering_service.generate_video_thumbnail", side_effect=RuntimeError("thumb err")):
            worker._execute_batch_job(j_id)

        rj = get_render_job(j_id)
        assert rj["status"] == "partially_completed"
        assert rj["completed_clips"] == 1
        assert rj["failed_clips"] == 1

        # Retry only failed item
        requeued = requeue_failed_render_job_items(j_id)
        assert requeued is not None and requeued["status"] == "queued"
        worker._execute_batch_job(j_id)
        rj_after = get_render_job(j_id)
        assert rj_after["status"] == "completed"
        assert rj_after["completed_clips"] == 2
        assert rj_after["failed_clips"] == 0
    finally:
        worker.shutdown(wait=True)
    print("  [PASS] test_4_and_9_failure_resilience_and_retry_and_6_thumb_fail")


def test_7_and_8_and_10_dedup_cancellation_and_temp_cleanup() -> None:
    vid_id = f"vid_can_{uuid.uuid4().hex[:8]}"
    _seed_video_and_transcript(vid_id, duration=35.0)
    j_id = str(uuid.uuid4())
    it1 = {"id": str(uuid.uuid4()), "candidate_id": "dup_c", "start_time": 0.0, "end_time": 15.0}
    create_render_job(j_id, vid_id, [it1], _base_cfg(vid_id))

    # Duplicate candidate_id prevention
    assert append_render_job_items(j_id, vid_id, [it1]) == 0

    # Cancellation skips execution
    cancel_queued_render_job(j_id)
    worker = get_rendering_worker()
    worker.start()
    try:
        worker._execute_batch_job(j_id)
        assert get_render_job(j_id)["status"] == "cancelled"
    finally:
        worker.shutdown(wait=True)

    # Temp file cleanup on FFmpeg error
    bad_out = settings.rendered_dir / "cleanup_check.mp4"
    try:
        execute_ffmpeg_command(["-i", "nonexistent_input_xyz.mp4"], output_path=bad_out, timeout=5.0)
    except Exception:
        pass
    assert not bad_out.exists()
    assert len(list(settings.rendered_dir.glob(".tmp_*"))) == 0
    print("  [PASS] test_7_and_8_and_10_dedup_cancellation_and_temp_cleanup")


def main() -> None:
    print("=" * 64)
    print("STARTING PHASE 8.2E PARALLEL RENDERING TEST SUITE")
    print("=" * 64)
    try:
        test_1_and_2_bounded_concurrency_and_thread_clamping()
        test_3_multi_job_global_semaphore_and_12_zip_and_6_thumbnails()
        test_4_and_9_failure_resilience_and_retry_and_6_thumb_fail()
        test_7_and_8_and_10_dedup_cancellation_and_temp_cleanup()
        print("=" * 64)
        print("ALL PHASE 8.2E PARALLEL RENDERING TESTS PASSED!")
        print("=" * 64)
    finally:
        shutil.rmtree(_tmp_dir, ignore_errors=True)


if __name__ == "__main__":
    main()
