import io
import json
import uuid
import sqlite3
import shutil
import subprocess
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


def run_audit():
    results = []

    def record_result(test_name, expected, actual, passed):
        results.append({
            "test": test_name,
            "expected": expected,
            "actual": actual,
            "passed": passed
        })
        status_str = "PASS" if passed else "FAIL"
        print(f"[{status_str}] {test_name}: {actual}")

    print("==================================================")
    print("INDEPENDENT TASK 2.2 VERIFICATION AUDIT")
    print("==================================================")

    # ================= PART A =================
    print("\n--- Part A: Environment Verification ---")
    ffmpeg_bin = shutil.which("ffmpeg")
    ffprobe_bin = shutil.which("ffprobe")
    ffmpeg_installed = ffmpeg_bin is not None
    ffprobe_installed = ffprobe_bin is not None

    record_result("FFmpeg binary reachable in PATH", True, ffmpeg_bin, ffmpeg_installed)
    record_result("FFprobe binary reachable in PATH", True, ffprobe_bin, ffprobe_installed)

    ffmpeg_ver = subprocess.run(["ffmpeg", "-version"], capture_output=True, text=True).stdout.splitlines()[0]
    ffprobe_ver = subprocess.run(["ffprobe", "-version"], capture_output=True, text=True).stdout.splitlines()[0]
    print(f"  FFmpeg version line: {ffmpeg_ver}")
    print(f"  FFprobe version line: {ffprobe_ver}")

    # Test missing FFprobe handling via service
    import sys
    sys.path.insert(0, str(BACKEND_DIR))
    from app.services.video_metadata import extract_video_metadata, is_ffprobe_available
    with patch("app.services.video_metadata.is_ffprobe_available", return_value=False):
        ok, meta, err = extract_video_metadata(FIXTURES_DIR / "sample_with_audio.mp4")
        missing_handled = (not ok) and (meta is None) and ("FFprobe executable not found" in str(err))
    record_result("Service handles missing FFprobe cleanly", True, err, missing_handled)

    # ================= PART B =================
    print("\n--- Part B: Upload + Metadata Integration ---")
    with open(FIXTURES_DIR / "sample_with_audio.mp4", "rb") as f:
        real_mp4_bytes = f.read()

    status_code, resp_real = send_multipart_upload("audit_real_video.mp4", real_mp4_bytes)
    upload_success = (status_code == 201) and (resp_real.get("status") == "SUCCESS")
    record_result("Upload real playable MP4 (HTTP 201)", 201, status_code, upload_success)

    video_id = resp_real.get("video_id")
    stored_path = VIDEOS_DIR / f"{video_id}.mp4"
    file_on_disk = stored_path.exists() and stored_path.stat().st_size == len(real_mp4_bytes)
    record_result("Stored under UUID in backend/storage/videos", True, str(stored_path.name), file_on_disk)

    metadata_status = resp_real.get("metadata_status")
    record_result("Metadata status COMPLETED", "COMPLETED", metadata_status, metadata_status == "COMPLETED")

    meta = resp_real.get("metadata") or {}
    meta_valid = (
        meta.get("width") == 320 and
        meta.get("height") == 240 and
        meta.get("frame_rate") == 30.0 and
        meta.get("video_codec") == "h264" and
        meta.get("audio_codec") == "aac" and
        meta.get("audio_sample_rate") == 44100 and
        meta.get("audio_channels") == 1 and
        meta.get("duration_seconds") is not None
    )
    record_result("Extracted video/audio dimensions and codecs accurately", True, meta, meta_valid)

    # ================= PART C =================
    print("\n--- Part C: Database Verification ---")
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute("PRAGMA table_info(videos);")
    cols = {row["name"]: row["type"] for row in cursor.fetchall()}

    expected_cols = [
        "id", "original_filename", "stored_filename", "file_size", "mime_type", "status",
        "created_at", "duration_seconds", "width", "height", "frame_rate", "video_codec",
        "pixel_format", "bitrate", "audio_codec", "audio_sample_rate", "audio_channels",
        "format_name", "metadata_status", "metadata_error"
    ]
    all_cols_exist = all(col in cols for col in expected_cols)
    record_result("All 13 metadata columns exist in SQLite schema", True, list(cols.keys()), all_cols_exist)

    row = cursor.execute("SELECT * FROM videos WHERE id = ?", (video_id,)).fetchone()
    db_persisted = (
        row is not None and
        row["width"] == 320 and
        row["height"] == 240 and
        row["frame_rate"] == 30.0 and
        row["video_codec"] == "h264" and
        row["metadata_status"] == "COMPLETED"
    )
    record_result("Metadata persisted correctly in videos table", True, dict(row) if row else None, db_persisted)

    # Historical records check
    total_records = cursor.execute("SELECT COUNT(*) FROM videos").fetchone()[0]
    record_result("Historical database records preserved intact", True, f"{total_records} records exist", total_records >= 2)
    conn.close()

    # ================= PART D =================
    print("\n--- Part D: GET Endpoint Verification ---")
    get_code, get_data = get_video_details(video_id)
    get_valid = (
        get_code == 200 and
        get_data.get("video_id") == video_id and
        get_data.get("metadata_status") == "COMPLETED" and
        get_data.get("metadata", {}).get("width") == 320
    )
    record_result("GET /api/videos/{video_id} returns metadata", 200, get_code, get_valid)

    # Check that no internal absolute paths are leaked in GET response
    serialized = json.dumps(get_data)
    has_abs_path = "C:" in serialized or "storage" in serialized or "\\" in serialized
    record_result("No local filesystem paths leaked in response", False, has_abs_path, not has_abs_path)

    # 404 test
    not_found_code, not_found_data = get_video_details("non-existent-id-0000")
    record_result("GET /api/videos/non-existent returns 404", 404, not_found_code, not_found_code == 404)

    # ================= PART E =================
    print("\n--- Part E: Failure Testing & Non-Destructive Behavior ---")
    # 1. MP4 without audio
    with open(FIXTURES_DIR / "sample_no_audio.mp4", "rb") as f:
        no_audio_bytes = f.read()
    status_no_audio, resp_no_audio = send_multipart_upload("audit_no_audio.mp4", no_audio_bytes)
    no_audio_meta = resp_no_audio.get("metadata") or {}
    no_audio_valid = (
        status_no_audio == 201 and
        resp_no_audio.get("metadata_status") == "COMPLETED" and
        no_audio_meta.get("audio_codec") is None
    )
    record_result("MP4 without audio: handled gracefully with null audio fields", True, resp_no_audio.get("metadata_status"), no_audio_valid)

    # 2. Corrupt streams (valid ftyp header but corrupted bytes)
    ftyp_header = (
        b"\x00\x00\x00\x18"
        b"ftyp"
        b"isom"
        b"\x00\x00\x02\x00"
        b"isom"
        b"mp41"
    )
    corrupted_mp4 = ftyp_header + b"CORRUPTED_GARBAGE_DATA_1234567890" * 20
    status_corrupt, resp_corrupt = send_multipart_upload("audit_corrupt.mp4", corrupted_mp4)
    corrupt_id = resp_corrupt.get("video_id")
    corrupt_file = VIDEOS_DIR / f"{corrupt_id}.mp4"
    corrupt_handled = (
        status_corrupt == 201 and
        resp_corrupt.get("metadata_status") == "FAILED" and
        resp_corrupt.get("metadata_error") is not None and
        corrupt_file.exists()  # Crucial: file MUST NOT be deleted!
    )
    record_result("Corrupt MP4: upload preserved, metadata marked FAILED, file NOT deleted", True, resp_corrupt.get("metadata_error"), corrupt_handled)

    # 3. Timeout simulation
    ok_to, meta_to, err_to = extract_video_metadata(FIXTURES_DIR / "sample_with_audio.mp4", timeout=0.000001)
    timeout_handled = (not ok_to) and ("timed out" in str(err_to))
    record_result("FFprobe timeout handled gracefully without crash", True, err_to, timeout_handled)

    # Print summary
    print("\n==================================================")
    print("AUDIT RESULTS SUMMARY")
    print("==================================================")
    all_passed = all(r["passed"] for r in results)
    print(f"Total Checks: {len(results)} | Passed: {sum(1 for r in results if r['passed'])} | Failed: {sum(1 for r in results if not r['passed'])}")
    print(f"ALL TESTS PASSED: {all_passed}")

    with open(BACKEND_DIR / "tests" / "audit_report.json", "w") as rf:
        json.dump({
            "ffmpeg_version": ffmpeg_ver,
            "ffprobe_version": ffprobe_ver,
            "all_passed": all_passed,
            "results": results
        }, rf, indent=2)


if __name__ == "__main__":
    run_audit()
