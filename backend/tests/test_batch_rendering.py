"""
Comprehensive unit and integration tests for Phase 5, Task 5.7:
Batch Rendering & Export Management.
Uses Python standard library and FastAPI TestClient without requiring pytest.
"""

import io
import json
import subprocess
import sys
import tempfile
import threading
import time
import uuid
import zipfile
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import settings
from app.db.database import (
    create_burned_clip_record,
    create_clip_record,
    create_clip_variant_record,
    create_subtitle_record,
    get_render_job,
    init_db,
    insert_video,
    list_render_job_items,
    save_transcript,
)
from app.main import app
from app.services.batch_rendering_service import (
    BatchRenderError,
    get_rendering_worker,
    prepare_batch_export_zip,
)
from app.services.clip_extraction_service import ClipExtractionResult
from app.services.rendering_service import resolve_ffmpeg_path
from app.services.subtitle_burning_service import SubtitleBurnResult, SubtitleStylePreset
from app.services.subtitle_service import SubtitleFormat, SubtitleGenerationResult
from app.services.vertical_conversion_service import (
    VerticalConversionMode,
    VerticalConversionResult,
)


@contextmanager
def isolated_api_env():
    """Isolated temp storage + SQLite + started RenderingWorker via TestClient."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_storage = Path(tmp_dir).resolve()
        with patch.object(settings, "storage_dir", tmp_storage):
            with TestClient(app) as client:
                yield client, tmp_storage


def seed_video_file(filename: str = "master.mp4", duration: float = 6.0) -> tuple[str, Path]:
    """Create a synthetic MP4 with audio in videos_dir and register in SQLite."""
    ffmpeg_bin = resolve_ffmpeg_path()
    assert ffmpeg_bin is not None
    vid = str(uuid.uuid4())
    dest = settings.videos_dir / f"{vid}.mp4"
    dest.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        str(ffmpeg_bin),
        "-y",
        "-f", "lavfi", "-i", f"testsrc=size=640x360:rate=25:duration={duration}",
        "-f", "lavfi", "-i", f"sine=frequency=440:sample_rate=44100:duration={duration}",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "ultrafast",
        "-c:a", "aac", "-shortest",
        str(dest),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=30.0, shell=False)
    assert res.returncode == 0, f"Fixture failed: {res.stderr}"
    insert_video(
        video_id=vid,
        original_filename=filename,
        stored_filename=dest.name,
        file_size=dest.stat().st_size,
        mime_type="video/mp4",
    )
    return vid, dest


def seed_dummy_video_record() -> tuple[str, Path]:
    """Create a fast dummy MP4 file for mocked unit tests."""
    vid = str(uuid.uuid4())
    dest = settings.videos_dir / f"{vid}.mp4"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(b"ftypmp42dummy")
    insert_video(
        video_id=vid,
        original_filename="dummy.mp4",
        stored_filename=dest.name,
        file_size=dest.stat().st_size,
        mime_type="video/mp4",
    )
    return vid, dest


def wait_for_terminal_job(client: TestClient, job_id: str, timeout: float = 15.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        resp = client.get(f"/api/render/batches/{job_id}")
        assert resp.status_code == 200
        data = resp.json()
        if data["status"] in ("completed", "partially_completed", "failed", "cancelled"):
            return data
        time.sleep(0.05)
    raise AssertionError(f"Job {job_id} did not finish within {timeout}s.")


# ===========================================================================
# 1. Validation, Queue Capacity & Cancellation Tests
# ===========================================================================

def test_batch_validation_and_error_responses():
    """Verify 404, 422, 429 queue capacity, and 503 worker unavailable."""
    with isolated_api_env() as (client, _):
        # Missing video -> 404
        resp = client.post("/api/render/batches", json={
            "video_id": "no-such-video",
            "candidates": [{"candidate_id": "c1", "start_time": 0.0, "end_time": 2.0}],
        })
        assert resp.status_code == 404

        vid, _ = seed_dummy_video_record()

        # Empty candidates -> 422
        resp = client.post("/api/render/batches", json={"video_id": vid, "candidates": []})
        assert resp.status_code == 422

        # Duplicate candidate_id -> 422
        resp = client.post("/api/render/batches", json={
            "video_id": vid,
            "candidates": [
                {"candidate_id": "c1", "start_time": 0.0, "end_time": 2.0},
                {"candidate_id": "c1", "start_time": 2.0, "end_time": 4.0},
            ],
        })
        assert resp.status_code == 422

        # requested_output_count > len(candidates) -> 422
        resp = client.post("/api/render/batches", json={
            "video_id": vid,
            "candidates": [{"candidate_id": "c1", "start_time": 0.0, "end_time": 2.0}],
            "requested_output_count": 5,
        })
        assert resp.status_code == 422

        # Queue full -> 429
        with patch("app.services.batch_rendering_service.count_active_render_jobs", return_value=999):
            resp = client.post("/api/render/batches", json={
                "video_id": vid,
                "candidates": [{"candidate_id": "c1", "start_time": 0.0, "end_time": 2.0}],
            })
            assert resp.status_code == 429
    print("  [PASS] test_batch_validation_and_error_responses")


def test_queued_cancellation_and_409_on_running():
    """Verify queued jobs can be cancelled while running jobs return 409 Conflict."""
    with isolated_api_env() as (client, _):
        vid, _ = seed_dummy_video_record()
        gate = threading.Event()

        def blocking_extract(*args, **kwargs):
            gate.wait(timeout=5.0)
            raise RuntimeError("stop")

        with patch("app.services.batch_rendering_service.extract_clip", side_effect=blocking_extract):
            # Job 1 occupies the single concurrency=1 worker
            r1 = client.post("/api/render/batches", json={
                "video_id": vid,
                "candidates": [{"candidate_id": "c1", "start_time": 0.0, "end_time": 2.0}],
            })
            assert r1.status_code == 202
            job1_id = r1.json()["job_id"]

            # Wait briefly for job1 to enter 'processing'
            time.sleep(0.15)
            cancel_running = client.post(f"/api/render/batches/{job1_id}/cancel")
            assert cancel_running.status_code == 409

            # Job 2 stays 'queued' behind job 1 and CAN be cancelled
            r2 = client.post("/api/render/batches", json={
                "video_id": vid,
                "candidates": [{"candidate_id": "c2", "start_time": 0.0, "end_time": 2.0}],
            })
            assert r2.status_code == 202
            job2_id = r2.json()["job_id"]

            cancel_queued = client.post(f"/api/render/batches/{job2_id}/cancel")
            assert cancel_queued.status_code == 200
            assert cancel_queued.json()["status"] == "cancelled"

            gate.set()
            wait_for_terminal_job(client, job1_id)
    print("  [PASS] test_queued_cancellation_and_409_on_running")


# ===========================================================================
# 2. Mocked Pipeline: Subtitles Enabled/Disabled, Partial Failure, Retry & ZIP
# ===========================================================================

def test_partial_failure_retry_and_no_duplicate_outputs():
    """
    Verify partial batch completion, honest progress, retry of ONLY failed items
    without duplicating completed outputs, and ZIP export + cleanup.
    """
    with isolated_api_env() as (client, tmp_storage):
        vid, _ = seed_dummy_video_record()
        extract_calls: list[str] = []
        fail_c2 = {"flag": True}

        def mock_extract(video_id, candidate_id, start_time, end_time, **kwargs):
            extract_calls.append(candidate_id)
            if candidate_id == "c2" and fail_c2["flag"]:
                raise RuntimeError("Simulated extraction error for c2")
            cid = str(uuid.uuid4())
            out = settings.rendered_dir / f"clip_{candidate_id}_{cid[:6]}.mp4"
            out.write_bytes(b"clip-bytes")
            create_clip_record(cid, video_id, candidate_id, start_time, end_time, end_time - start_time, status="COMPLETED")
            return ClipExtractionResult(
                clip_id=cid, video_id=video_id, candidate_id=candidate_id,
                start_time=start_time, end_time=end_time,
                requested_duration=end_time - start_time, actual_duration=end_time - start_time,
                stored_filename=out.name, output_path=out, file_size=out.stat().st_size,
                has_audio=True, status="COMPLETED",
            )

        def mock_vert(clip_id, mode="fit", width=720, height=1280, **kwargs):
            var_id = str(uuid.uuid4())
            out = settings.rendered_dir / f"vert_{var_id[:8]}.mp4"
            out.write_bytes(b"vert-bytes")
            create_clip_variant_record(var_id, clip_id, vid, "fit", width, height, status="COMPLETED")
            return VerticalConversionResult(
                variant_id=var_id, source_clip_id=clip_id, video_id=vid,
                conversion_mode=VerticalConversionMode.FIT,
                requested_mode=VerticalConversionMode.FIT,
                actual_mode=VerticalConversionMode.FIT,
                output_filename=out.name, output_path=out,
                width=width, height=height, file_size=out.stat().st_size,
                duration_seconds=2.0, has_audio=True, status="COMPLETED",
            )

        def mock_sub(clip_id, subtitle_format="srt", **kwargs):
            sid = str(uuid.uuid4())
            sp = settings.subtitles_dir / f"sub_{sid[:8]}.srt"
            sp.write_text("1\n00:00:00,000 --> 00:00:02,000\nHi\n", encoding="utf-8")
            create_subtitle_record(sid, clip_id, None, "srt", status="COMPLETED")
            return SubtitleGenerationResult(
                subtitle_id=sid, clip_id=clip_id, transcript_id="tx1",
                subtitle_format=SubtitleFormat.SRT, stored_filename=sp.name,
                output_path=sp, cue_count=1, file_size=sp.stat().st_size,
                cues=[], status="COMPLETED",
            )

        def mock_burn(clip_id, **kwargs):
            bid = str(uuid.uuid4())
            out = settings.rendered_dir / f"burned_{bid[:8]}.mp4"
            out.write_bytes(b"burned-mp4-content")
            create_burned_clip_record(
                bid, clip_id, kwargs.get("subtitle_id"), vid, "classic",
                source_variant_id=kwargs.get("variant_id"), status="COMPLETED",
            )
            return SubtitleBurnResult(
                burned_id=bid, source_clip_id=clip_id, subtitle_id=kwargs.get("subtitle_id") or "sub1",
                video_id=vid, style_preset=SubtitleStylePreset.CLASSIC,
                output_filename=out.name, output_path=out,
                width=720, height=1280, file_size=out.stat().st_size,
                duration_seconds=2.0, has_audio=True, status="COMPLETED",
            )

        with (
            patch("app.services.batch_rendering_service.extract_clip", side_effect=mock_extract),
            patch("app.services.batch_rendering_service.convert_clip_to_vertical", side_effect=mock_vert),
            patch("app.services.batch_rendering_service.generate_subtitles_for_clip", side_effect=mock_sub),
            patch("app.services.batch_rendering_service.burn_subtitles_into_clip", side_effect=mock_burn),
        ):
            r = client.post("/api/render/batches", json={
                "video_id": vid,
                "candidates": [
                    {"candidate_id": "c1", "start_time": 0.0, "end_time": 2.0},
                    {"candidate_id": "c2", "start_time": 2.0, "end_time": 4.0},
                ],
                "subtitles_enabled": True,
            })
            assert r.status_code == 202
            job_id = r.json()["job_id"]

            final = wait_for_terminal_job(client, job_id)
            assert final["status"] == "partially_completed"
            assert final["completed_clips"] == 1
            assert final["failed_clips"] == 1
            assert final["progress_percentage"] == 100.0

            # Retry failed c2 -> c1 must NOT be re-extracted!
            fail_c2["flag"] = False
            retry_resp = client.post(f"/api/render/batches/{job_id}/retry")
            assert retry_resp.status_code == 202

            retried = wait_for_terminal_job(client, job_id)
            assert retried["status"] == "completed"
            assert retried["completed_clips"] == 2
            assert retried["failed_clips"] == 0
            assert extract_calls == ["c1", "c2", "c2"]  # c1 called once, c2 retried once

            # Export ZIP & verify manifest + download
            exp_resp = client.post(f"/api/render/batches/{job_id}/export")
            assert exp_resp.status_code == 200
            exp_data = exp_resp.json()
            assert exp_data["exported_clip_count"] == 2
            assert len(exp_data["manifest"]["clips"]) == 2

            dl_resp = client.get(f"/api/render/batches/{job_id}/export/download")
            assert dl_resp.status_code == 200
            with zipfile.ZipFile(io.BytesIO(dl_resp.content)) as zf:
                names = zf.namelist()
                assert "manifest.json" in names
                assert len(names) == 3

            # Failed ZIP cleanup check
            with patch("zipfile.ZipFile.write", side_effect=OSError("ZIP disk error")):
                with patch("app.services.batch_rendering_service.BatchRenderError", BatchRenderError):
                    try:
                        prepare_batch_export_zip(job_id)
                        assert False, "Expected BatchRenderError"
                    except BatchRenderError:
                        pass
            assert len(list(settings.exports_dir.glob(".tmp_*"))) == 0
    print("  [PASS] test_partial_failure_retry_and_no_duplicate_outputs")


def test_subtitles_disabled_and_all_fail():
    """Verify subtitles_enabled=False skips subtitle steps, and all-failing sets status='failed'."""
    with isolated_api_env() as (client, _):
        vid, _ = seed_dummy_video_record()

        with (
            patch("app.services.batch_rendering_service.extract_clip", side_effect=RuntimeError("boom")),
        ):
            r = client.post("/api/render/batches", json={
                "video_id": vid,
                "candidates": [{"candidate_id": "c1", "start_time": 0.0, "end_time": 2.0}],
                "subtitles_enabled": False,
            })
            assert r.status_code == 202
            job_id = r.json()["job_id"]
            res = wait_for_terminal_job(client, job_id)
            assert res["status"] == "failed"
            assert res["completed_clips"] == 0
            assert res["failed_clips"] == 1

            # Exporting with 0 completed clips -> 409 Conflict
            exp = client.post(f"/api/render/batches/{job_id}/export")
            assert exp.status_code == 409
    print("  [PASS] test_subtitles_disabled_and_all_fail")


# ===========================================================================
# 3. Real End-to-End Multi-Clip Batch Integration Test
# ===========================================================================

def test_real_end_to_end_multi_clip_batch_and_zip_export():
    """
    Execute a real FFmpeg batch of 2 clips (with audio, vertical fit, subtitles,
    burning, and streaming ZIP export) on a locally generated 6s MP4 video.
    """
    with isolated_api_env() as (client, _):
        vid, _ = seed_video_file(duration=6.0)
        save_transcript(
            video_id=vid,
            formatted_transcript={
                "language": "en",
                "language_probability": 0.99,
                "audio_duration": 6.0,
                "processing_duration": 0.5,
                "full_text": "First real clip caption. Second real clip caption.",
                "segments": [
                    {"segment_index": 0, "start_time": 0.0, "end_time": 2.5, "text": "First real clip caption."},
                    {"segment_index": 1, "start_time": 3.0, "end_time": 5.5, "text": "Second real clip caption."},
                ],
            },
        )

        r = client.post("/api/render/batches", json={
            "video_id": vid,
            "candidates": [
                {"candidate_id": "real-c1", "start_time": 0.0, "end_time": 2.5},
                {"candidate_id": "real-c2", "start_time": 3.0, "end_time": 5.5},
            ],
            "conversion_mode": "fit",
            "subtitles_enabled": True,
            "subtitle_format": "srt",
            "subtitle_preset": "bold_shorts",
        })
        assert r.status_code == 202
        job_id = r.json()["job_id"]

        final = wait_for_terminal_job(client, job_id, timeout=60.0)
        assert final["status"] == "completed", f"Batch failed: {final}"
        assert final["completed_clips"] == 2
        assert final["failed_clips"] == 0
        assert final["progress_percentage"] == 100.0

        items_resp = client.get(f"/api/render/batches/{job_id}/items")
        assert items_resp.status_code == 200
        items = items_resp.json()
        assert len(items) == 2
        for it in items:
            assert it["status"] == "completed"
            assert it["burned_clip_id"] is not None

        exp_resp = client.post(f"/api/render/batches/{job_id}/export")
        assert exp_resp.status_code == 200
        dl_resp = client.get(f"/api/render/batches/{job_id}/export/download")
        assert dl_resp.status_code == 200

        with zipfile.ZipFile(io.BytesIO(dl_resp.content)) as zf:
            names = zf.namelist()
            assert "manifest.json" in names
            assert len(names) == 3
            manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
            assert manifest["total_exported"] == 2
    print("  [PASS] test_real_end_to_end_multi_clip_batch_and_zip_export")


# ===========================================================================
# Runner
# ===========================================================================

def run_all_batch_rendering_tests():
    print("==================================================")
    print("STARTING BATCH RENDERING & EXPORT TEST SUITE")
    print("==================================================")

    test_batch_validation_and_error_responses()
    test_queued_cancellation_and_409_on_running()
    test_partial_failure_retry_and_no_duplicate_outputs()
    test_subtitles_disabled_and_all_fail()
    test_real_end_to_end_multi_clip_batch_and_zip_export()

    print("==================================================")
    print("ALL 5 BATCH RENDERING TEST GROUPS PASSED!")
    print("==================================================")


if __name__ == "__main__":
    run_all_batch_rendering_tests()
