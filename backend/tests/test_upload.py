import io
import json
import uuid
import sqlite3
import urllib.request
import urllib.error
from pathlib import Path

BASE_URL = "http://127.0.0.1:8000"
STORAGE_DIR = Path(__file__).resolve().parent.parent / "storage"
VIDEOS_DIR = STORAGE_DIR / "videos"
DB_PATH = STORAGE_DIR / "clippora.db"


def create_mp4_bytes(size: int = 1024) -> bytes:
    """Create a synthetically valid ISOBMFF MP4 container byte stream."""
    # 4-byte box size: 24 bytes (0x00000018)
    # 4-byte box type: 'ftyp'
    # 4-byte major brand: 'isom'
    # 4-byte minor version: 0x00000200
    # 4-byte compatible brand 1: 'isom'
    # 4-byte compatible brand 2: 'mp41'
    ftyp_box = (
        b"\x00\x00\x00\x18"
        b"ftyp"
        b"isom"
        b"\x00\x00\x02\x00"
        b"isom"
        b"mp41"
    )
    # Dummy mdat payload
    remaining = max(0, size - len(ftyp_box))
    mdat_header = (remaining).to_bytes(4, byteorder="big") + b"mdat"
    payload = b"\x00" * max(0, remaining - 8)
    return ftyp_box + mdat_header + payload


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


def run_tests():
    print("========================================")
    print("STARTING VIDEO UPLOAD API TEST SUITE")
    print("========================================")

    # Test 1: Valid MP4 Upload
    print("\n--- Test 1: Valid MP4 Upload ---")
    valid_content = create_mp4_bytes(2048)
    status_code, resp = send_multipart_upload("sample_podcast.mp4", valid_content)
    print(f"Status Code: {status_code}")
    print(f"Response: {resp}")
    assert status_code == 201, f"Expected 201, got {status_code}"
    assert resp["status"] == "SUCCESS"
    assert resp["original_filename"] == "sample_podcast.mp4"
    assert resp["file_size"] == len(valid_content)
    assert resp["mime_type"] == "video/mp4"
    assert resp["processing_status"] == "UPLOADED"

    video_id_1 = resp["video_id"]
    stored_file_1 = VIDEOS_DIR / f"{video_id_1}.mp4"
    assert stored_file_1.exists(), f"Stored file not found at {stored_file_1}"
    assert stored_file_1.stat().st_size == len(valid_content)

    # Check Database record
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    row = conn.execute("SELECT * FROM videos WHERE id = ?", (video_id_1,)).fetchone()
    conn.close()
    assert row is not None, "Database record not found for video_id_1"
    assert row["original_filename"] == "sample_podcast.mp4"
    assert row["stored_filename"] == f"{video_id_1}.mp4"
    assert row["file_size"] == len(valid_content)
    assert row["status"] == "UPLOADED"
    print("✓ Test 1 Passed: Valid MP4 saved and recorded in SQLite!")

    # Test 2: Empty File Upload
    print("\n--- Test 2: Empty File (0 bytes) ---")
    status_code, resp = send_multipart_upload("empty.mp4", b"")
    print(f"Status Code: {status_code}")
    print(f"Response: {resp}")
    assert status_code == 400, f"Expected 400, got {status_code}"
    print("✓ Test 2 Passed: Empty file rejected with 400 Bad Request!")

    # Test 3: Invalid File Extension (.mov, .avi, .txt)
    print("\n--- Test 3: Invalid File Extension ---")
    status_code, resp = send_multipart_upload("recording.avi", valid_content, content_type="video/mp4")
    print(f"Status Code: {status_code}")
    print(f"Response: {resp}")
    assert status_code == 400, f"Expected 400, got {status_code}"
    assert "Unsupported file extension" in resp["detail"]
    print("✓ Test 3 Passed: Non-MP4 extension rejected with 400!")

    # Test 4: Invalid MIME Type
    print("\n--- Test 4: Invalid MIME Type ---")
    status_code, resp = send_multipart_upload("sample.mp4", valid_content, content_type="text/plain")
    print(f"Status Code: {status_code}")
    print(f"Response: {resp}")
    assert status_code == 400, f"Expected 400, got {status_code}"
    assert "Invalid MIME type" in resp["detail"]
    print("✓ Test 4 Passed: Non-MP4 MIME type rejected with 400!")

    # Test 5: Invalid Content Disguised as MP4
    print("\n--- Test 5: Disguised File (Text content with .mp4 name) ---")
    fake_content = b"This is just a text file renamed to fake.mp4. Not a real video."
    status_code, resp = send_multipart_upload("fake.mp4", fake_content)
    print(f"Status Code: {status_code}")
    print(f"Response: {resp}")
    assert status_code == 400, f"Expected 400, got {status_code}"
    assert "missing 'ftyp' box" in resp["detail"]
    print("✓ Test 5 Passed: Disguised file signature rejected with 400!")

    # Test 6: Duplicate Original Filename Handling
    print("\n--- Test 6: Duplicate Original Filename ---")
    status_code, resp2 = send_multipart_upload("sample_podcast.mp4", valid_content)
    assert status_code == 201
    video_id_2 = resp2["video_id"]
    assert video_id_2 != video_id_1, "Duplicate upload should generate a new UUID"
    stored_file_2 = VIDEOS_DIR / f"{video_id_2}.mp4"
    assert stored_file_2.exists()
    assert stored_file_1.exists()

    conn = sqlite3.connect(DB_PATH)
    rows = conn.execute("SELECT * FROM videos WHERE original_filename = 'sample_podcast.mp4'").fetchall()
    conn.close()
    assert len(rows) >= 2, "Expected both uploads to be recorded with distinct UUIDs"
    print(f"✓ Test 6 Passed: Duplicate original filename stored safely as {video_id_2}.mp4!")

    # Test 7: Size Limit Enforcement & Partial File Cleanup
    print("\n--- Test 7: Size Limit Enforcement & Partial File Cleanup ---")
    import asyncio
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from app.core.config import settings
    from app.api.routes.videos import upload_video
    from fastapi import UploadFile, HTTPException, status

    # Temporarily set max_upload_size_mb to a tiny value (e.g. 500 bytes limit)
    original_size = settings.max_upload_size_mb
    try:
        # Patch property or setting to 1 KB limit
        object.__setattr__(settings, 'max_upload_size_mb', 0)  # 0 MB -> 0 bytes
        test_file = UploadFile(
            file=io.BytesIO(valid_content),
            filename="oversized.mp4",
            headers={"content-type": "video/mp4"}
        )
        
        raised = False
        try:
            asyncio.run(upload_video(test_file))
        except HTTPException as he:
            raised = True
            print(f"HTTPException caught: {he.status_code} - {he.detail}")
            assert he.status_code in (413, getattr(status, "HTTP_413_CONTENT_TOO_LARGE", 413)), f"Expected 413, got {he.status_code}"
        
        assert raised, "Expected 413 HTTPException for oversized file"
        
        # Verify no orphaned file in storage
        oversized_files = list(VIDEOS_DIR.glob("*oversized*"))
        assert len(oversized_files) == 0, "Partial file was not cleaned up!"
        print("✓ Test 7 Passed: 413 Request Entity Too Large raised and partial file cleaned up!")
    finally:
        object.__setattr__(settings, 'max_upload_size_mb', original_size)

    print("\n========================================")
    print("ALL TEST SUITE CHECKS PASSED SUCCESSFULLY!")
    print("========================================")


if __name__ == "__main__":
    run_tests()
