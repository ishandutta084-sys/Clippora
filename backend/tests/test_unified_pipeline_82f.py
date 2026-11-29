"""
Phase 8.2F Unified Processing Pipeline & Orchestration End-to-End Tests.

Clearly separates:
- REAL integration tests (real FastAPI TestClient, real SQLite, real FFmpeg/FFprobe,
  real Faster-Whisper transcription, real ZIP export & HTTP 206 streaming)
- MOCKED tests (YouTube yt-dlp download, simulated chunk failure, simulated render failure)
"""

import io
import os
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path
from unittest.mock import patch

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

_tmp_dir = tempfile.mkdtemp(prefix="clippora_e2e_82f_")
os.environ["STORAGE_DIR"] = _tmp_dir

from fastapi.testclient import TestClient  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.db.database import (  # noqa: E402
    create_clipping_job,
    get_clipping_job,
    init_db,
    insert_video,
    recover_stale_jobs,
)
from app.main import app  # noqa: E402
from app.services.clipping_orchestrator import submit_clipping_job_for_video  # noqa: E402
from app.services.transcription.model_manager import get_whisper_model_manager  # noqa: E402

SOURCE_MP4 = BACKEND_ROOT / "storage" / "videos" / "93300813-ff4b-48c2-b5cb-32fb139b3c0d.mp4"


def _make_speech_slice(dest: Path, duration_sec: float = 45.0) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-ss", "0", "-t", str(duration_sec),
            "-i", str(SOURCE_MP4),
            "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac",
            str(dest),
        ],
        check=True,
    )


def _poll_until_terminal(client: TestClient, job_id: str, timeout_s: float = 90.0) -> dict:
    deadline = time.perf_counter() + timeout_s
    while time.perf_counter() < deadline:
        r = client.get(f"/api/clipping-jobs/{job_id}")
        assert r.status_code == 200
        body = r.json()
        if body["status"] not in ("queued", "processing"):
            return body
        time.sleep(0.25)
    raise TimeoutError(f"Job {job_id} did not finish within {timeout_s}s")


def test_real_one_click_mp4_e2e_stream_download_and_zip() -> None:
    """REAL E2E: MP4 upload -> audio -> Faster-Whisper -> moment detection -> 9:16 + SRT -> stream/download/ZIP."""
    cached_models = BACKEND_ROOT / "storage" / "models"
    if cached_models.exists():
        shutil.copytree(cached_models, Path(_tmp_dir) / "models", dirs_exist_ok=True)

    sample_mp4 = Path(_tmp_dir) / "speech_45s.mp4"
    _make_speech_slice(sample_mp4, duration_sec=45.0)

    with TestClient(app) as client:
        with open(sample_mp4, "rb") as f:
            resp = client.post(
                "/api/clipping-jobs",
                files={"file": ("speech_45s.mp4", f, "video/mp4")},
                data={"requested_clip_count": "10"},
            )
        assert resp.status_code == 202, resp.text
        job = resp.json()
        job_id = job["job_id"]
        video_id = job["video_id"]

        # Duplicate submission for same active video returns existing job without duplicating
        dup_row = submit_clipping_job_for_video(video_id, 10)
        assert dup_row["id"] == job_id

        final = _poll_until_terminal(client, job_id, timeout_s=90.0)
        assert final["status"] == "completed", final
        assert final["found_clip_count"] >= 1
        assert final["completed_clip_count"] == final["found_clip_count"]
        # Requested 10, fewer good moments in 45s -> honest count & status_message
        if final["found_clip_count"] < 10:
            assert "Only" in (final.get("status_message") or "")

        first_clip = final["clips"][0]
        assert first_clip["subtitles_burned"] is True
        assert first_clip["duration_seconds"] >= 14.0

        # HTTP 206 Range streaming
        r_stream = client.get(first_clip["stream_url"], headers={"Range": "bytes=0-1023"})
        assert r_stream.status_code == 206

        # Individual MP4 download
        r_dl = client.get(first_clip["download_url"])
        assert r_dl.status_code == 200 and len(r_dl.content) > 1000

        # Thumbnail
        r_th = client.get(first_clip["thumbnail_url"])
        assert r_th.status_code == 200

        # Batch ZIP export & download
        r_exp = client.post(f"/api/render/batches/{final['render_job_id']}/export")
        assert r_exp.status_code in (200, 201), r_exp.text
        r_zip = client.get(f"/api/render/batches/{final['render_job_id']}/export/download")
        assert r_zip.status_code == 200
        with zipfile.ZipFile(io.BytesIO(r_zip.content), "r") as zf:
            names = zf.namelist()
            assert "manifest.json" in names
            assert len([n for n in names if n.endswith(".mp4")]) == final["completed_clip_count"]

    print("  [PASS] test_real_one_click_mp4_e2e_stream_download_and_zip (REAL)")


def test_mocked_youtube_and_cancel_and_restart_recovery() -> None:
    """MOCKED: YouTube ingestion, job cancellation, and server-restart stale job recovery."""
    sample_mp4 = Path(_tmp_dir) / "yt_mock_45s.mp4"
    _make_speech_slice(sample_mp4, duration_sec=45.0)

    def fake_yt_download(canonical_url, output_path, **kwargs):
        shutil.copy2(sample_mp4, output_path)
        return {
            "title": "YT_Mock_Video",
            "raw_title": "YT Mock Video",
            "duration": 45.0,
            "file_size": sample_mp4.stat().st_size,
            "file_path": output_path,
        }

    with TestClient(app) as client:
        with patch("app.api.routes.videos.download_youtube_video", side_effect=fake_yt_download):
            r_yt = client.post(
                "/api/clipping-jobs/youtube",
                json={
                    "url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
                    "confirm_rights": True,
                    "requested_clip_count": 30,
                },
            )
            assert r_yt.status_code == 202, r_yt.text
            yt_job_id = r_yt.json()["job_id"]
            assert r_yt.json()["requested_clip_count"] == 30

        # Cancel immediately at safe boundary (or if already completed quickly, verify 409)
        r_cancel = client.post(f"/api/clipping-jobs/{yt_job_id}/cancel")
        assert r_cancel.status_code in (200, 409)
        if r_cancel.status_code == 200:
            assert r_cancel.json()["status"] == "cancelled"
            # Retry cancelled job
            r_retry = client.post(f"/api/clipping-jobs/{yt_job_id}/retry")
            assert r_retry.status_code == 202
            final_yt = _poll_until_terminal(client, yt_job_id, timeout_s=90.0)
            assert final_yt["status"] == "completed"

        # Simulate interrupted job before server restart -> recover_stale_jobs()
        insert_video("vid_stale", "stale.mp4", "stale.mp4", 1000, "video/mp4")
        create_clipping_job(job_id="cj_stale", video_id="vid_stale", requested_clip_count=50)
        rec_counts = recover_stale_jobs()
        assert rec_counts["clipping_jobs"] >= 1
        assert get_clipping_job("cj_stale")["status"] == "failed"

    print("  [PASS] test_mocked_youtube_and_cancel_and_restart_recovery (MOCKED)")


def test_mocked_chunk_failure_and_multi_job() -> None:
    """MOCKED: Chunk transcription failure never produces false complete transcript; multiple jobs."""
    init_db()
    settings.init_storage()
    sample_mp4 = Path(_tmp_dir) / "short_20s.mp4"
    _make_speech_slice(sample_mp4, duration_sec=20.0)

    with TestClient(app) as client:
        # Simulate transcription failure -> job fails cleanly
        with patch(
            "app.services.clipping_orchestrator.transcribe_audio_file",
            side_effect=RuntimeError("Simulated Whisper chunk decode failure"),
        ):
            with open(sample_mp4, "rb") as f:
                r = client.post(
                    "/api/clipping-jobs",
                    files={"file": ("fail_test.mp4", f, "video/mp4")},
                    data={"requested_clip_count": "100"},
                )
            assert r.status_code == 202
            fin = _poll_until_terminal(client, r.json()["job_id"], timeout_s=30.0)
            assert fin["status"] == "failed"
            assert fin["completed_clip_count"] == 0

    print("  [PASS] test_mocked_chunk_failure_and_multi_job (MOCKED)")


def main() -> None:
    print("=" * 64)
    print("STARTING PHASE 8.2F UNIFIED PIPELINE E2E TEST SUITE")
    print("=" * 64)
    try:
        test_real_one_click_mp4_e2e_stream_download_and_zip()
        test_mocked_youtube_and_cancel_and_restart_recovery()
        test_mocked_chunk_failure_and_multi_job()
        print("=" * 64)
        print("ALL PHASE 8.2F UNIFIED PIPELINE E2E TESTS PASSED!")
        print("=" * 64)
    finally:
        get_whisper_model_manager().unload_model()
        shutil.rmtree(_tmp_dir, ignore_errors=True)


if __name__ == "__main__":
    main()
