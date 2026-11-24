import io
import json
import uuid
import sqlite3
import urllib.request
import urllib.error
from pathlib import Path
from unittest.mock import patch

BASE_URL = "http://127.0.0.1:8000"
BACKEND_DIR = Path(__file__).resolve().parent.parent
STORAGE_DIR = BACKEND_DIR / "storage"
VIDEOS_DIR = STORAGE_DIR / "videos"
DB_PATH = STORAGE_DIR / "clippora.db"
FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"


def send_multipart_upload(filename: str, content: bytes, content_type: str = "video/mp4"):
    """Send multipart/form-data POST request using standard library."""
    boundary = f"----WebKitFormBoundary{uuid.uuid4().hex}"
    
    body = io.BytesIO()
    body.write(f"--{boundary}\r\n".encode())
    body.write(
        f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'.encode()
    )
    body.write(f"Content-Type: {content_type}\r\n\r\n".encode())
    body.write(content)
    body.write(f"\r\n--{boundary}--\r\n".encode())
    
    body_bytes = body.getvalue()
    
    req = urllib.request.Request(
        f"{BASE_URL}/api/videos/upload",
        data=body_bytes,
        headers={
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "Content-Length": str(len(body_bytes)),
        },
        method="POST",
    )
    
    try:
        with urllib.request.urlopen(req) as resp:
            return resp.status, json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        error_body = e.read().decode()
        try:
            parsed = json.loads(error_body)
        except Exception:
            parsed = {"detail": error_body}
        return e.code, parsed


def get_video_details(video_id: str):
    """Call GET /api/videos/{video_id}."""
    req = urllib.request.Request(f"{BASE_URL}/api/videos/{video_id}", method="GET")
    try:
        with urllib.request.urlopen(req) as resp:
            return resp.status, json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        error_body = e.read().decode()
        try:
            parsed = json.loads(error_body)
        except Exception:
            parsed = {"detail": error_body}
        return e.code, parsed


def run_metadata_tests():
    print("==================================================")
    print("STARTING FFPROBE METADATA EXTRACTION TEST SUITE")
    print("==================================================")

    # 1. Valid Real MP4 with Video and Audio
    print("\n--- Test 1: Real MP4 with Audio & Video ---")
    with_audio_path = FIXTURES_DIR / "sample_with_audio.mp4"
    assert with_audio_path.exists(), "sample_with_audio.mp4 fixture missing"
    with open(with_audio_path, "rb") as f:
        content_with_audio = f.read()

    status_code, resp1 = send_multipart_upload("sample_with_audio.mp4", content_with_audio)
    print(f"Status Code: {status_code}")
    print(f"Response: {resp1}")
    assert status_code == 201, f"Expected 201, got {status_code}"
    assert resp1["status"] == "SUCCESS"
    assert resp1["metadata_status"] == "COMPLETED"
    assert resp1["metadata_error"] is None

    meta1 = resp1["metadata"]
    assert meta1 is not None
    assert meta1["width"] == 320
    assert meta1["height"] == 240
    assert meta1["frame_rate"] == 30.0
    assert meta1["video_codec"] == "h264"
    assert meta1["pixel_format"] == "yuv420p"
    assert meta1["audio_codec"] == "aac"
    assert meta1["audio_sample_rate"] == 44100
    assert meta1["audio_channels"] == 1
    assert meta1["duration_seconds"] is not None and meta1["duration_seconds"] >= 0.9
    assert meta1["format_name"] is not None
    print("✓ Test 1 Passed: Real MP4 with video & audio metadata successfully extracted!")

    # 2. Valid Real MP4 Without Audio
    print("\n--- Test 2: Real MP4 Without Audio ---")
    no_audio_path = FIXTURES_DIR / "sample_no_audio.mp4"
    assert no_audio_path.exists(), "sample_no_audio.mp4 fixture missing"
    with open(no_audio_path, "rb") as f:
        content_no_audio = f.read()

    status_code, resp2 = send_multipart_upload("sample_no_audio.mp4", content_no_audio)
    print(f"Status Code: {status_code}")
    print(f"Response: {resp2}")
    assert status_code == 201, f"Expected 201, got {status_code}"
    assert resp2["status"] == "SUCCESS"
    assert resp2["metadata_status"] == "COMPLETED"

    meta2 = resp2["metadata"]
    assert meta2 is not None
    assert meta2["width"] == 320
    assert meta2["height"] == 240
    assert meta2["frame_rate"] == 25.0
    assert meta2["video_codec"] == "h264"
    assert meta2["audio_codec"] is None
    assert meta2["audio_sample_rate"] is None
    assert meta2["audio_channels"] is None
    print("✓ Test 2 Passed: MP4 without audio handled gracefully (audio fields null)!")

    # 3. GET /api/videos/{video_id} endpoint
    print("\n--- Test 3: GET Video Details Endpoint ---")
    video_id_1 = resp1["video_id"]
    status_code, details1 = get_video_details(video_id_1)
    print(f"Status Code: {status_code}")
    print(f"Details: {details1}")
    assert status_code == 200
    assert details1["video_id"] == video_id_1
    assert details1["original_filename"] == "sample_with_audio.mp4"
    assert details1["upload_status"] == "UPLOADED"
    assert details1["metadata_status"] == "COMPLETED"
    assert details1["metadata"]["width"] == 320
    assert details1["metadata"]["video_codec"] == "h264"
    print("✓ Test 3 Passed: GET video details returns extracted metadata correctly!")

    # 4. Unknown Video ID returns 404
    print("\n--- Test 4: Unknown Video ID returns 404 ---")
    random_id = str(uuid.uuid4())
    status_code, details_404 = get_video_details(random_id)
    print(f"Status Code: {status_code}")
    print(f"Response: {details_404}")
    assert status_code == 404
    assert f"'{random_id}' not found" in details_404["detail"]
    print("✓ Test 4 Passed: 404 returned for non-existent video ID!")

    # 5. Database Persistence & Schema Migration Check
    print("\n--- Test 5: Database Persistence & Schema Migration ---")
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    row = conn.execute("SELECT * FROM videos WHERE id = ?", (video_id_1,)).fetchone()
    assert row is not None
    assert row["width"] == 320
    assert row["height"] == 240
    assert row["metadata_status"] == "COMPLETED"
    assert row["video_codec"] == "h264"
    assert row["audio_codec"] == "aac"

    # Verify older records exist without corruption
    all_rows = conn.execute("SELECT id, original_filename, metadata_status FROM videos").fetchall()
    conn.close()
    assert len(all_rows) >= 2, "Historical records were lost!"
    print(f"✓ Test 5 Passed: Total records in DB: {len(all_rows)}, all historical rows intact!")

    # 6. Service Unit Tests: Missing FFprobe & Timeout handling
    print("\n--- Test 6: Unit Test - Missing FFprobe Simulation ---")
    import sys
    sys.path.insert(0, str(BACKEND_DIR))
    from app.services.video_metadata import extract_video_metadata

    with patch("app.services.video_metadata.is_ffprobe_available", return_value=False):
        success, meta, err = extract_video_metadata(with_audio_path)
        assert success is False
        assert meta is None
        assert "FFprobe executable not found" in err
    print("✓ Test 6 Passed: Missing FFprobe handled cleanly without exception!")

    print("\n--- Test 7: Unit Test - Subprocess Timeout ---")
    success, meta, err = extract_video_metadata(with_audio_path, timeout=0.00001)
    assert success is False
    assert meta is None
    assert "timed out" in err
    print("✓ Test 7 Passed: Timeout handled cleanly!")

    # 8. Metadata Failure Preserves Uploaded File and DB Record
    print("\n--- Test 8: Metadata Failure Preserves Video & Marks FAILED ---")
    from app.api.routes.videos import upload_video
    from fastapi import UploadFile
    import asyncio

    with patch("app.api.routes.videos.extract_video_metadata", return_value=(False, None, "Simulated extraction failure")):
        test_upload = UploadFile(
            file=io.BytesIO(content_with_audio),
            filename="failure_test.mp4",
            headers={"content-type": "video/mp4"}
        )
        result = asyncio.run(upload_video(test_upload))
        fail_id = result["video_id"]
        assert result["status"] == "SUCCESS"
        assert result["metadata_status"] == "FAILED"
        assert result["metadata_error"] == "Simulated extraction failure"
        assert result["metadata"] is None

        # Verify the file on disk was NOT deleted
        stored_fail_file = VIDEOS_DIR / f"{fail_id}.mp4"
        assert stored_fail_file.exists(), "Uploaded file was incorrectly deleted on metadata failure!"

        # Verify DB has metadata_status FAILED
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        fail_row = conn.execute("SELECT * FROM videos WHERE id = ?", (fail_id,)).fetchone()
        conn.close()
        assert fail_row is not None
        assert fail_row["metadata_status"] == "FAILED"
        assert fail_row["metadata_error"] == "Simulated extraction failure"
    print("✓ Test 8 Passed: Metadata failure preserved upload and marked status FAILED!")

    print("\n==================================================")
    print("ALL METADATA EXTRACTION TESTS PASSED SUCCESSFULLY!")
    print("==================================================")


if __name__ == "__main__":
    run_metadata_tests()
