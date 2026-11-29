"""
Real End-to-End Integration Tests for Unified One-Click Clipping System.
"""

import io
import json
import os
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

_tmp_dir = tempfile.mkdtemp(prefix="clippora_unified_e2e_")
os.environ["STORAGE_DIR"] = _tmp_dir

from fastapi.testclient import TestClient  # noqa: E402
from app.main import app  # noqa: E402
from app.services.video_metadata import extract_video_metadata  # noqa: E402


def _create_test_mp4(dest: Path, duration: int = 22) -> None:
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"testsrc=duration={duration}:size=640x360:rate=15",
            "-f",
            "lavfi",
            "-i",
            f"sine=frequency=440:duration={duration}",
            "-c:v",
            "libx264",
            "-c:a",
            "aac",
            str(dest),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def test_unified_one_click_pipeline_real_mp4_with_subtitles() -> None:
    mp4_path = Path(_tmp_dir) / "unified_source.mp4"
    _create_test_mp4(mp4_path, duration=22)

    # Provide deterministic speech segments from Faster-Whisper output shape so FFmpeg
    # exercises real audio extraction, moment detection, 9:16 vertical conversion,
    # SRT subtitle generation, and libass subtitle burn-in end-to-end.
    mocked_whisper_result = {
        "status": "COMPLETED",
        "metadata": {
            "language": "en",
            "language_probability": 0.99,
            "audio_duration": 22.0,
            "processing_duration": 0.25,
        },
        "segments": [
            {
                "segment_index": 0,
                "start_time": 0.5,
                "end_time": 7.5,
                "text": "Why do most short videos lose viewers in the first three seconds?",
                "avg_log_probability": -0.2,
                "no_speech_probability": 0.01,
            },
            {
                "segment_index": 1,
                "start_time": 8.0,
                "end_time": 15.5,
                "text": "Because the opening hook must state a clear problem right away.",
                "avg_log_probability": -0.2,
                "no_speech_probability": 0.01,
            },
            {
                "segment_index": 2,
                "start_time": 16.0,
                "end_time": 21.0,
                "text": "Keep your pacing tight and add clear burned-in captions.",
                "avg_log_probability": -0.2,
                "no_speech_probability": 0.01,
            },
        ],
    }

    with patch(
        "app.services.clipping_orchestrator.transcribe_audio_file",
        return_value=mocked_whisper_result,
    ):
        with TestClient(app) as client:
            # 1. Invalid clip count rejected
            with open(mp4_path, "rb") as f:
                bad_cnt = client.post(
                    "/api/clipping-jobs",
                    files={"file": ("unified_source.mp4", f, "video/mp4")},
                    data={"requested_clip_count": "15"},
                )
            assert bad_cnt.status_code == 400, bad_cnt.text

            # 2. Invalid extension rejected
            bad_ext = client.post(
                "/api/clipping-jobs",
                files={"file": ("bad.mov", b"not_mp4", "video/quicktime")},
                data={"requested_clip_count": "10"},
            )
            assert bad_ext.status_code == 400, bad_ext.text

            # 3. Start unified one-click job (requested 30, expect fewer honest count)
            with open(mp4_path, "rb") as f:
                resp = client.post(
                    "/api/clipping-jobs",
                    files={"file": ("unified_source.mp4", f, "video/mp4")},
                    data={"requested_clip_count": "30"},
                )
            assert resp.status_code == 202, resp.text
            job_data = resp.json()
            job_id = job_data["job_id"]
            assert job_data["requested_clip_count"] == 30

            # 4. Poll until completion
            deadline = time.time() + 90
            final_job = None
            while time.time() < deadline:
                poll = client.get(f"/api/clipping-jobs/{job_id}")
                assert poll.status_code == 200, poll.text
                final_job = poll.json()
                if final_job["status"] in ("completed", "partially_completed", "failed"):
                    break
                time.sleep(0.5)

            assert final_job is not None
            assert final_job["status"] == "completed", final_job
            assert final_job["found_clip_count"] >= 1
            assert final_job["found_clip_count"] < 30
            assert "Only" in (final_job["status_message"] or "")
            assert len(final_job["clips"]) == final_job["found_clip_count"]

            clip = final_job["clips"][0]
            assert clip["subtitles_burned"] is True
            assert clip["stream_url"]
            assert clip["download_url"]

            # 5. Verify HTTP Range streaming (206 Partial Content) & full MP4 download
            rng_res = client.get(
                clip["stream_url"],
                headers={"Range": "bytes=0-1023"},
            )
            assert rng_res.status_code == 206, rng_res.text
            assert rng_res.headers.get("accept-ranges") == "bytes"
            assert len(rng_res.content) == 1024

            dl_res = client.get(clip["download_url"])
            assert dl_res.status_code == 200, dl_res.text
            assert dl_res.headers.get("content-type") == "video/mp4"
            assert len(dl_res.content) > 10000

            # 6. Verify FFprobe metadata of downloaded rendered MP4 (720x1280, H.264, AAC)
            dl_file = Path(_tmp_dir) / "downloaded_clip.mp4"
            dl_file.write_bytes(dl_res.content)
            ok, meta, err = extract_video_metadata(dl_file)
            assert ok and meta is not None, err
            assert meta["width"] == 720 and meta["height"] == 1280, meta
            assert meta["video_codec"] == "h264", meta
            assert meta["audio_codec"] == "aac", meta

            # 7. Verify batch ZIP export using render_job_id
            exp_res = client.post(f"/api/render/batches/{final_job['render_job_id']}/export")
            assert exp_res.status_code == 200, exp_res.text
            zip_dl = client.get(f"/api/render/batches/{final_job['render_job_id']}/export/download")
            assert zip_dl.status_code == 200
            with zipfile.ZipFile(io.BytesIO(zip_dl.content), "r") as zf:
                assert "manifest.json" in zf.namelist()
                manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
                assert manifest["total_exported"] == final_job["found_clip_count"]


if __name__ == "__main__":
    print("=" * 60)
    print("STARTING UNIFIED ONE-CLICK CLIPPING E2E TEST")
    print("=" * 60)
    test_unified_one_click_pipeline_real_mp4_with_subtitles()
    print("  [PASS] test_unified_one_click_pipeline_real_mp4_with_subtitles")

    # Verify YouTube clipping validation
    with TestClient(app) as client:
        r1 = client.post(
            "/api/clipping-jobs/youtube",
            json={"url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ", "confirm_rights": False, "requested_clip_count": 10},
        )
        assert r1.status_code == 400
        r2 = client.post(
            "/api/clipping-jobs/youtube",
            json={"url": "https://example.com/bad", "confirm_rights": True, "requested_clip_count": 10},
        )
        assert r2.status_code == 400
        r3 = client.post(
            "/api/clipping-jobs/youtube",
            json={"url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ", "confirm_rights": True, "requested_clip_count": 15},
        )
        assert r3.status_code == 400
    print("  [PASS] youtube_clipping_validation")
    print("=" * 60)
    print("UNIFIED ONE-CLICK CLIPPING E2E TEST PASSED!")
    print("=" * 60)
