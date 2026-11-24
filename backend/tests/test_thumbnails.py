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
THUMBNAILS_DIR = STORAGE_DIR / "thumbnails"
DB_PATH = STORAGE_DIR / "clippora.db"
FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"


def is_valid_jpeg(data: bytes) -> bool:
    """Verify JPEG magic bytes (Starts with SOI 0xFFD8 and ends with EOI 0xFFD9)."""
    return len(data) >= 4 and data[:2] == b"\xff\xd8" and data[-2:] == b"\xff\xd9"


def send_multipart_upload(filename: str, content: bytes, content_type: str = "video/mp4"):
    boundary = f"----WebKitFormBoundary{uuid.uuid4().hex}"
    body = io.BytesIO()
    body.write(f"--{boundary}\r\n".encode())
    body.write(f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'.encode())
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


def get_video_thumbnail(video_id: str):
    req = urllib.request.Request(f"{BASE_URL}/api/videos/{video_id}/thumbnail", method="GET")
    try:
        with urllib.request.urlopen(req) as resp:
            return resp.status, resp.read(), resp.headers.get("Content-Type")
    except urllib.error.HTTPError as e:
        error_body = e.read().decode()
        try:
            parsed = json.loads(error_body)
        except Exception:
            parsed = {"detail": error_body}
        return e.code, parsed, e.headers.get("Content-Type")


def get_video_details(video_id: str):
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


def run_thumbnail_tests():
    print("==================================================")
    print("STARTING FFmpeg THUMBNAIL GENERATION TEST SUITE")
    print("==================================================")

    # 1. Normal Landscape MP4
    print("\n--- Test 1: Normal Landscape MP4 (320x240) ---")
    with open(FIXTURES_DIR / "sample_with_audio.mp4", "rb") as f:
        content_landscape = f.read()

    status_code, resp1 = send_multipart_upload("sample_landscape.mp4", content_landscape)
    print(f"Status Code: {status_code}")
    print(f"Response: {resp1}")
    assert status_code == 201
    assert resp1["thumbnail_status"] == "COMPLETED"
    video_id_1 = resp1["video_id"]
    assert resp1["thumbnail_url"] == f"/api/videos/{video_id_1}/thumbnail"

    thumb_file_1 = THUMBNAILS_DIR / f"{video_id_1}.jpg"
    assert thumb_file_1.exists(), f"Thumbnail not found at {thumb_file_1}"
    assert thumb_file_1.stat().st_size > 0
    with open(thumb_file_1, "rb") as tf:
        thumb_bytes = tf.read()
    assert is_valid_jpeg(thumb_bytes), "Generated thumbnail is not a valid JPEG!"
    print(f"✓ Test 1 Passed: Landscape thumbnail generated ({len(thumb_bytes)} bytes)!")

    # 2. Portrait MP4
    print("\n--- Test 2: Portrait MP4 (240x320) ---")
    with open(FIXTURES_DIR / "sample_portrait.mp4", "rb") as f:
        content_portrait = f.read()

    status_code, resp2 = send_multipart_upload("sample_portrait.mp4", content_portrait)
    print(f"Status Code: {status_code}")
    print(f"Response: {resp2}")
    assert status_code == 201
    assert resp2["thumbnail_status"] == "COMPLETED"
    video_id_2 = resp2["video_id"]
    thumb_file_2 = THUMBNAILS_DIR / f"{video_id_2}.jpg"
    assert thumb_file_2.exists()
    assert is_valid_jpeg(thumb_file_2.read_bytes())
    print("✓ Test 2 Passed: Portrait thumbnail generated and verified as valid JPEG!")

    # 3. Very Short MP4 (0.5s duration)
    print("\n--- Test 3: Very Short MP4 (0.5s) ---")
    with open(FIXTURES_DIR / "sample_very_short.mp4", "rb") as f:
        content_short = f.read()

    status_code, resp3 = send_multipart_upload("sample_very_short.mp4", content_short)
    assert status_code == 201
    assert resp3["thumbnail_status"] == "COMPLETED"
    video_id_3 = resp3["video_id"]
    thumb_file_3 = THUMBNAILS_DIR / f"{video_id_3}.jpg"
    assert thumb_file_3.exists()
    print("✓ Test 3 Passed: Very short clip sampled safe timestamp without seeking past end!")

    # 4. Video Without Audio
    print("\n--- Test 4: Video Without Audio ---")
    with open(FIXTURES_DIR / "sample_no_audio.mp4", "rb") as f:
        content_no_audio = f.read()

    status_code, resp4 = send_multipart_upload("sample_no_audio.mp4", content_no_audio)
    assert status_code == 201
    assert resp4["thumbnail_status"] == "COMPLETED"
    video_id_4 = resp4["video_id"]
    assert (THUMBNAILS_DIR / f"{video_id_4}.jpg").exists()
    print("✓ Test 4 Passed: Video without audio generated thumbnail successfully!")

    # 5. Thumbnail Retrieval Endpoint GET /api/videos/{video_id}/thumbnail
    print("\n--- Test 5: Thumbnail Retrieval Endpoint ---")
    t_status, t_content, t_ctype = get_video_thumbnail(video_id_1)
    print(f"Thumbnail Status: {t_status}, Content-Type: {t_ctype}, Size: {len(t_content)} bytes")
    assert t_status == 200
    assert "image/jpeg" in t_ctype
    assert is_valid_jpeg(t_content)

    # Check GET /api/videos/{video_id} includes thumbnail fields
    g_status, g_data = get_video_details(video_id_1)
    assert g_status == 200
    assert g_data["thumbnail_status"] == "COMPLETED"
    assert g_data["thumbnail_url"] == f"/api/videos/{video_id_1}/thumbnail"
    assert g_data["thumbnail_error"] is None
    print("✓ Test 5 Passed: GET thumbnail returns 200 image/jpeg, details endpoint includes URL!")

    # 6. Unknown Video ID returns 404
    print("\n--- Test 6: Unknown Video ID returns 404 ---")
    random_id = str(uuid.uuid4())
    nf_status, nf_resp, _ = get_video_thumbnail(random_id)
    assert nf_status == 404
    print("✓ Test 6 Passed: Unknown video ID returns 404 for thumbnail request!")

    # 7. Database Migration & Historical Integrity
    print("\n--- Test 7: Database Migration & Historical Integrity ---")
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute("PRAGMA table_info(videos);")
    cols = {row["name"]: row["type"] for row in cursor.fetchall()}
    assert "thumbnail_filename" in cols
    assert "thumbnail_status" in cols
    assert "thumbnail_error" in cols

    row = cursor.execute("SELECT * FROM videos WHERE id = ?", (video_id_1,)).fetchone()
    assert row["thumbnail_status"] == "COMPLETED"
    assert row["thumbnail_filename"] == f"{video_id_1}.jpg"

    total_rows = cursor.execute("SELECT COUNT(*) FROM videos").fetchone()[0]
    conn.close()
    assert total_rows >= 4
    print(f"✓ Test 7 Passed: SQLite schema migrated safely, {total_rows} total rows intact!")

    # 8. Service Unit Test: Missing FFmpeg executable simulation
    print("\n--- Test 8: Missing FFmpeg Simulation ---")
    import sys
    sys.path.insert(0, str(BACKEND_DIR))
    from app.services.thumbnail_service import generate_video_thumbnail

    with patch("app.services.thumbnail_service.is_ffmpeg_available", return_value=False):
        ok, err = generate_video_thumbnail(
            FIXTURES_DIR / "sample_with_audio.mp4",
            1.0,
            THUMBNAILS_DIR / "mock_test.jpg"
        )
        assert ok is False
        assert "FFmpeg executable not found" in err
    print("✓ Test 8 Passed: Missing FFmpeg handled safely with descriptive error!")

    # 9. Service Unit Test: Subprocess Timeout
    print("\n--- Test 9: Subprocess Timeout Simulation ---")
    ok_to, err_to = generate_video_thumbnail(
        FIXTURES_DIR / "sample_with_audio.mp4",
        1.0,
        THUMBNAILS_DIR / "timeout_test.jpg",
        timeout=0.000001
    )
    assert ok_to is False
    assert "timed out" in err_to
    assert not (THUMBNAILS_DIR / "timeout_test.jpg").exists(), "Incomplete thumbnail was not cleaned up!"
    print("✓ Test 9 Passed: Timeout handled cleanly and partial file deleted!")

    # 10. Thumbnail Failure Preserves Uploaded Video and DB Record
    print("\n--- Test 10: Thumbnail Failure Preserves Uploaded Video ---")
    from app.api.routes.videos import upload_video
    from fastapi import UploadFile
    import asyncio

    with patch("app.api.routes.videos.generate_video_thumbnail", return_value=(False, "Simulated thumbnail failure")):
        test_upload = UploadFile(
            file=io.BytesIO(content_landscape),
            filename="thumb_fail_test.mp4",
            headers={"content-type": "video/mp4"}
        )
        res = asyncio.run(upload_video(test_upload))
        fail_id = res["video_id"]
        assert res["status"] == "SUCCESS"
        assert res["thumbnail_status"] == "FAILED"
        assert res["thumbnail_error"] == "Simulated thumbnail failure"
        assert res["thumbnail_url"] is None
        # Crucial check: video file must NOT be deleted
        assert (VIDEOS_DIR / f"{fail_id}.mp4").exists(), "Video file was improperly deleted on thumbnail failure!"

        # Thumbnail endpoint for failed thumbnail should return 404
        t_fail_status, _, _ = get_video_thumbnail(fail_id)
        assert t_fail_status == 404
    print("✓ Test 10 Passed: Thumbnail failure preserved uploaded video and marked status FAILED!")

    print("\n==================================================")
    print("ALL 10 THUMBNAIL TESTS PASSED SUCCESSFULLY!")
    print("==================================================")


if __name__ == "__main__":
    run_thumbnail_tests()
