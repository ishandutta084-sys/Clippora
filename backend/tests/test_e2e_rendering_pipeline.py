"""
Phase 5.8: Full End-to-End Rendering Pipeline Verification.

Exercises the complete real pipeline:
Upload MP4 -> Metadata & Thumbnail -> Phase 4 Moment Detection ->
Batch Render (Smart Crop fallback + Subtitles + Burning) ->
FFprobe Verification of Final MP4s -> Streaming ZIP Export & Manifest ->
Silent Video Fit Mode (Subtitles Disabled) -> Duplicate/Ownership Guards.
"""

import hashlib
import io
import json
import subprocess
import sys
import tempfile
import time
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
    get_clip_variant_by_id,
    get_subtitle_by_id,
    get_video_by_id,
    list_render_job_items,
    save_transcript,
)
from app.main import app
from app.services.moment_detection_pipeline import detect_moments_for_video
from app.services.rendering_service import resolve_ffmpeg_path, resolve_ffprobe_path


@contextmanager
def isolated_e2e_env():
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_storage = Path(tmp_dir).resolve()
        with patch.object(settings, "storage_dir", tmp_storage):
            with TestClient(app) as client:
                yield client, tmp_storage


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()


def generate_test_mp4(dest: Path, *, duration: float, with_audio: bool) -> Path:
    ffmpeg_bin = resolve_ffmpeg_path()
    assert ffmpeg_bin is not None, "FFmpeg must be installed for E2E verification"
    cmd = [
        str(ffmpeg_bin),
        "-y",
        "-f", "lavfi", "-i", f"testsrc=size=640x360:rate=25:duration={duration}",
    ]
    if with_audio:
        cmd.extend([
            "-f", "lavfi", "-i", f"sine=frequency=440:sample_rate=44100:duration={duration}",
            "-c:a", "aac", "-shortest",
        ])
    else:
        cmd.append("-an")
    cmd.extend(["-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "ultrafast", str(dest)])
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=45.0, shell=False)
    assert res.returncode == 0, f"FFmpeg fixture generation failed: {res.stderr}"
    return dest


def probe_mp4_bytes(mp4_bytes: bytes, tmp_dir: Path, name: str) -> dict:
    ffprobe_bin = resolve_ffprobe_path()
    assert ffprobe_bin is not None
    p = tmp_dir / name
    p.write_bytes(mp4_bytes)
    res = subprocess.run(
        [str(ffprobe_bin), "-v", "quiet", "-print_format", "json", "-show_format", "-show_streams", str(p)],
        capture_output=True,
        text=True,
        timeout=15.0,
        shell=False,
    )
    assert res.returncode == 0, f"FFprobe failed on {name}: {res.stderr}"
    return json.loads(res.stdout)


def poll_batch_until_done(client: TestClient, job_id: str, timeout: float = 90.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        resp = client.get(f"/api/render/batches/{job_id}")
        assert resp.status_code == 200
        data = resp.json()
        if data["status"] in ("completed", "partially_completed", "failed", "cancelled"):
            return data
        time.sleep(0.1)
    raise AssertionError(f"Batch {job_id} timed out after {timeout}s.")


def test_complete_e2e_rendering_pipeline_with_real_ffmpeg():
    """Verify full upload -> metadata/thumbnail -> moment detection -> batch render -> FFprobe -> ZIP."""
    with isolated_e2e_env() as (client, tmp_storage):
        # 0. Health & OpenAPI check
        health = client.get("/health")
        assert health.status_code == 200 and health.json()["status"] == "healthy"
        openapi_paths = client.get("/openapi.json").json()["paths"]
        assert "/api/render/batches" in openapi_paths
        assert "/api/render/batches/{job_id}/export/download" in openapi_paths

        # 1. Generate and upload 36s MP4 with audio
        raw_mp4 = tmp_storage / "upload_source.mp4"
        generate_test_mp4(raw_mp4, duration=36.0, with_audio=True)
        with open(raw_mp4, "rb") as f:
            up_resp = client.post(
                "/api/videos/upload",
                files={"file": ("e2e_source.mp4", f, "video/mp4")},
            )
        assert up_resp.status_code in (200, 201), up_resp.text
        video_id = up_resp.json()["video_id"]

        # 2. Confirm metadata & thumbnail
        vid_resp = client.get(f"/api/videos/{video_id}")
        assert vid_resp.status_code == 200
        vid_data = vid_resp.json()
        assert vid_data["metadata_status"] == "COMPLETED"
        assert vid_data["metadata"]["duration_seconds"] >= 35.5
        thumb_resp = client.get(f"/api/videos/{video_id}/thumbnail")
        assert thumb_resp.status_code == 200 and len(thumb_resp.content) > 0

        db_video = get_video_by_id(video_id)
        stored_video_path = settings.videos_dir / db_video["stored_filename"]
        source_hash_before = sha256_file(stored_video_path)

        # 3. Save synthetic transcript & run Phase 4 moment detection
        save_transcript(
            video_id=video_id,
            formatted_transcript={
                "language": "en",
                "language_probability": 0.99,
                "audio_duration": 36.0,
                "processing_duration": 0.5,
                "full_text": "Did you know this hidden trick changes everything? Here is why it works step by step.",
                "segments": [
                    {"segment_index": 0, "start_time": 0.0, "end_time": 9.0, "text": "Did you know this hidden trick changes everything in local rendering?"},
                    {"segment_index": 1, "start_time": 9.0, "end_time": 18.0, "text": "Here is why it works step by step and saves hours of editing."},
                    {"segment_index": 2, "start_time": 18.0, "end_time": 27.0, "text": "Nobody talks about this surprising detail: deterministic pipelines scale."},
                    {"segment_index": 3, "start_time": 27.0, "end_time": 36.0, "text": "That is why testing every stage end to end matters so much!"},
                ],
            },
        )
        selection_res = detect_moments_for_video(video_id, requested_count=10)
        assert len(selection_res.selected_candidates) >= 1
        cand = selection_res.selected_candidates[0]

        # 4. Verify ownership & bounds validation
        bad_owner = client.post("/api/render/batches", json={
            "video_id": video_id,
            "candidates": [{"candidate_id": "bad1", "video_id": "other-video", "start_time": 0.0, "end_time": 5.0}],
        })
        assert bad_owner.status_code == 422

        bad_bounds = client.post("/api/render/batches", json={
            "video_id": video_id,
            "candidates": [{"candidate_id": "bad2", "start_time": 0.0, "end_time": 99.0}],
        })
        assert bad_bounds.status_code == 422

        # 5. Submit real batch (smart_crop + bold_shorts subtitles) & test duplicate guard
        payload = {
            "video_id": video_id,
            "candidates": [
                {"candidate_id": cand.candidate_id, "video_id": video_id, "start_time": cand.start_time, "end_time": cand.end_time},
            ],
            "conversion_mode": "smart_crop",
            "subtitles_enabled": True,
            "subtitle_format": "srt",
            "subtitle_preset": "bold_shorts",
        }
        b1 = client.post("/api/render/batches", json=payload)
        assert b1.status_code == 202
        job_id = b1.json()["job_id"]

        b_dup = client.post("/api/render/batches", json=payload)
        assert b_dup.status_code == 202
        assert b_dup.json()["job_id"] == job_id

        final_job = poll_batch_until_done(client, job_id, timeout=90.0)
        assert final_job["status"] == "completed", f"Unexpected status: {final_job}"
        assert final_job["completed_clips"] == 1
        assert final_job["failed_clips"] == 0
        assert final_job["progress_percentage"] == 100.0

        # 6. Verify Smart Crop fallback metadata & clip-relative subtitles
        items = list_render_job_items(job_id)
        assert len(items) == 1
        item = items[0]
        variant = get_clip_variant_by_id(item["variant_id"])
        assert variant["requested_mode"] == "smart_crop"
        assert variant["actual_mode"] == "center_crop"
        assert variant["fallback_occurred"] == 1

        sub_row = get_subtitle_by_id(item["subtitle_id"])
        sub_content = (settings.subtitles_dir / sub_row["stored_filename"]).read_text(encoding="utf-8")
        assert "00:00:00,000 -->" in sub_content

        # 7. Export ZIP & FFprobe final MP4 inside ZIP
        exp = client.post(f"/api/render/batches/{job_id}/export")
        assert exp.status_code == 200
        dl = client.get(f"/api/render/batches/{job_id}/export/download")
        assert dl.status_code == 200

        with zipfile.ZipFile(io.BytesIO(dl.content)) as zf:
            names = zf.namelist()
            assert "manifest.json" in names
            mp4_names = [n for n in names if n.endswith(".mp4")]
            assert len(mp4_names) == 1
            manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
            assert manifest["total_exported"] == 1
            assert manifest["clips"][0]["filename"] == mp4_names[0]

            probe = probe_mp4_bytes(zf.read(mp4_names[0]), tmp_storage, "final_e2e.mp4")
            assert "mp4" in probe["format"]["format_name"].lower()
            v_stream = next(s for s in probe["streams"] if s["codec_type"] == "video")
            a_stream = next(s for s in probe["streams"] if s["codec_type"] == "audio")
            assert v_stream["width"] == 720 and v_stream["height"] == 1280
            assert v_stream["pix_fmt"] == "yuv420p"
            assert v_stream.get("display_aspect_ratio") == "9:16"
            expected_dur = cand.end_time - cand.start_time
            assert abs(float(v_stream["duration"]) - expected_dur) <= 1.0
            assert abs(float(v_stream["duration"]) - float(a_stream["duration"])) <= 0.25

        # 8. Silent video Fit mode + subtitles_enabled=False
        silent_mp4 = tmp_storage / "silent_src.mp4"
        generate_test_mp4(silent_mp4, duration=6.0, with_audio=False)
        with open(silent_mp4, "rb") as f:
            up_silent = client.post("/api/videos/upload", files={"file": ("silent.mp4", f, "video/mp4")})
        assert up_silent.status_code in (200, 201)
        silent_vid = up_silent.json()["video_id"]

        b_silent = client.post("/api/render/batches", json={
            "video_id": silent_vid,
            "candidates": [{"candidate_id": "silent-c1", "start_time": 0.5, "end_time": 3.5}],
            "conversion_mode": "fit",
            "subtitles_enabled": False,
        })
        assert b_silent.status_code == 202
        silent_job = poll_batch_until_done(client, b_silent.json()["job_id"], timeout=60.0)
        assert silent_job["status"] == "completed"
        silent_items = list_render_job_items(b_silent.json()["job_id"])
        assert silent_items[0]["subtitle_id"] is None
        assert silent_items[0]["burned_clip_id"] is None

        silent_out_bytes = (settings.rendered_dir / silent_items[0]["final_output_filename"]).read_bytes()
        silent_probe = probe_mp4_bytes(silent_out_bytes, tmp_storage, "final_silent.mp4")
        assert not any(s["codec_type"] == "audio" for s in silent_probe["streams"])
        s_v = next(s for s in silent_probe["streams"] if s["codec_type"] == "video")
        assert s_v["width"] == 720 and s_v["height"] == 1280 and s_v["pix_fmt"] == "yuv420p"

        # 9. Source uploaded video untouched & no temp artifacts lingering
        assert sha256_file(stored_video_path) == source_hash_before
        assert len(list(settings.rendered_dir.glob(".tmp_*"))) == 0
        assert len(list(settings.exports_dir.glob(".tmp_*"))) == 0
    print("  [PASS] test_complete_e2e_rendering_pipeline_with_real_ffmpeg")


if __name__ == "__main__":
    print("==================================================")
    print("STARTING PHASE 5.8 E2E RENDERING PIPELINE AUDIT")
    print("==================================================")
    test_complete_e2e_rendering_pipeline_with_real_ffmpeg()
    print("==================================================")
    print("PHASE 5.8 E2E RENDERING AUDIT PASSED SUCCESSFULLY!")
    print("==================================================")
