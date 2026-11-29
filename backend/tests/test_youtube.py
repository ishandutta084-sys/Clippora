import io
import json
import uuid
import shutil
import sqlite3
import sys
import urllib.request
import urllib.error
from pathlib import Path
from unittest.mock import patch, MagicMock

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import yt_dlp

from app.core.config import settings
from app.db.database import get_video_by_id, delete_video_by_id
from app.services.youtube_service import (
    validate_youtube_url,
    sanitize_title,
    download_youtube_video,
)
from app.api.routes.videos import ingest_youtube_video, YouTubeIngestRequest
from fastapi import HTTPException

BASE_URL = "http://127.0.0.1:8000"
BACKEND_DIR = Path(__file__).resolve().parent.parent
STORAGE_DIR = BACKEND_DIR / "storage"
VIDEOS_DIR = STORAGE_DIR / "videos"
THUMBNAILS_DIR = STORAGE_DIR / "thumbnails"
DB_PATH = STORAGE_DIR / "clippora.db"
FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"
SAMPLE_MP4 = FIXTURES_DIR / "sample_with_audio.mp4"


def api_post_json(endpoint: str, data: dict):
    body = json.dumps(data).encode("utf-8")
    req = urllib.request.Request(
        f"{BASE_URL}{endpoint}",
        data=body,
        headers={"Content-Type": "application/json", "Content-Length": str(len(body))},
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


def test_url_validation():
    print("\n--- 1. Testing URL Validation Logic ---")

    # Valid URLs
    valid_cases = [
        ("https://www.youtube.com/watch?v=dQw4w9WgXcQ", "dQw4w9WgXcQ"),
        ("http://youtube.com/watch?v=dQw4w9WgXcQ", "dQw4w9WgXcQ"),
        ("https://m.youtube.com/watch?v=dQw4w9WgXcQ", "dQw4w9WgXcQ"),
        ("https://youtu.be/dQw4w9WgXcQ", "dQw4w9WgXcQ"),
        ("https://www.youtube.com/shorts/dQw4w9WgXcQ", "dQw4w9WgXcQ"),
        ("https://www.youtube.com/embed/dQw4w9WgXcQ", "dQw4w9WgXcQ"),
        ("https://www.youtube.com/v/dQw4w9WgXcQ", "dQw4w9WgXcQ"),
    ]

    for url, expected_id in valid_cases:
        canonical, vid = validate_youtube_url(url)
        assert vid == expected_id, f"Expected {expected_id}, got {vid} for {url}"
        assert canonical == f"https://www.youtube.com/watch?v={expected_id}"
    print("  [PASS] All valid YouTube URL variants correctly parsed & canonicalized")

    # Invalid URLs (must raise ValueError)
    invalid_cases = [
        ("", "Empty URL"),
        ("not_a_url", "Malformed URL"),
        ("https://vimeo.com/123456789", "Arbitrary non-YouTube domain"),
        ("https://youtube.com.evil.com/watch?v=dQw4w9WgXcQ", "Lookalike domain"),
        ("https://notyoutube.com/watch?v=dQw4w9WgXcQ", "Fake YouTube domain"),
        ("http://localhost/watch?v=dQw4w9WgXcQ", "Localhost address"),
        ("http://127.0.0.1/watch?v=dQw4w9WgXcQ", "Loopback IP address"),
        ("file:///etc/passwd", "File URI scheme"),
        ("javascript:alert(1)", "JavaScript URI scheme"),
        ("https://www.youtube.com/watch?v=short", "Video ID too short"),
        ("https://www.youtube.com/watch?v=too_long_video_id_123", "Video ID too long"),
        ("https://www.youtube.com/watch?v=dQw4w9WgXcQ&list=PL12345", "Playlist parameter rejected"),
        ("https://www.youtube.com/playlist?list=PL12345", "Playlist URL rejected"),
        ("https://youtu.be/", "Missing youtu.be video ID"),
    ]

    for bad_url, description in invalid_cases:
        try:
            validate_youtube_url(bad_url)
            assert False, f"Should have rejected {description}: {bad_url}"
        except ValueError:
            pass
    print("  [PASS] All invalid URLs, playlists, lookalikes, and SSRF vectors rejected")


def test_title_sanitization():
    print("\n--- 2. Testing Title Sanitization ---")
    assert sanitize_title("Hello World! 123") == "Hello_World_123"
    assert sanitize_title("../../etc/passwd") == "etcpasswd"
    assert sanitize_title("<script>alert(1)</script>") == "scriptalert1script"
    assert sanitize_title("A" * 150, max_length=50) == "A" * 50
    assert sanitize_title("") == "youtube_video"
    print("  [PASS] Title sanitization strips unsafe characters and limits length")


def test_download_service_mocks():
    print("\n--- 3. Testing Download Service with Mocks ---")
    test_target = VIDEOS_DIR / "test_mock_target.mp4"
    test_target.unlink(missing_ok=True)

    # 1. Live stream rejection
    with patch("yt_dlp.YoutubeDL") as mock_ydl_cls:
        mock_instance = MagicMock()
        mock_ydl_cls.return_value.__enter__.return_value = mock_instance
        mock_instance.extract_info.return_value = {
            "title": "Live Stream Test",
            "is_live": True,
            "duration": 100,
        }
        try:
            download_youtube_video("https://www.youtube.com/watch?v=dQw4w9WgXcQ", test_target)
            assert False, "Should have rejected live stream"
        except ValueError as e:
            assert "Live stream" in str(e)
    print("  [PASS] Live streams correctly rejected")

    # 2. Playlist info rejection
    with patch("yt_dlp.YoutubeDL") as mock_ydl_cls:
        mock_instance = MagicMock()
        mock_ydl_cls.return_value.__enter__.return_value = mock_instance
        mock_instance.extract_info.return_value = {
            "_type": "playlist",
            "entries": [{}, {}],
        }
        try:
            download_youtube_video("https://www.youtube.com/watch?v=dQw4w9WgXcQ", test_target)
            assert False, "Should have rejected playlist info"
        except ValueError as e:
            assert "Playlists are not supported" in str(e)
    print("  [PASS] Playlist metadata objects correctly rejected")

    # 3. Exceeds max duration
    with patch("yt_dlp.YoutubeDL") as mock_ydl_cls:
        mock_instance = MagicMock()
        mock_ydl_cls.return_value.__enter__.return_value = mock_instance
        mock_instance.extract_info.return_value = {
            "title": "Long Video",
            "is_live": False,
            "duration": 999999,
        }
        try:
            download_youtube_video(
                "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
                test_target,
                max_duration=7200,
            )
            assert False, "Should have rejected excessive duration"
        except ValueError as e:
            assert "exceeds maximum allowed duration" in str(e)
    print("  [PASS] Videos exceeding maximum duration rejected pre-download")

    # 4. Exceeds estimated max size
    with patch("yt_dlp.YoutubeDL") as mock_ydl_cls:
        mock_instance = MagicMock()
        mock_ydl_cls.return_value.__enter__.return_value = mock_instance
        mock_instance.extract_info.return_value = {
            "title": "Huge Video",
            "is_live": False,
            "duration": 60,
            "filesize": 5 * 1024 * 1024 * 1024,
        }
        try:
            download_youtube_video(
                "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
                test_target,
                max_size_bytes=1024 * 1024,
            )
            assert False, "Should have rejected excessive estimated size"
        except ValueError as e:
            assert "exceeds maximum allowed download size" in str(e)
    print("  [PASS] Videos exceeding estimated maximum size rejected pre-download")

    # 5. Unavailable video / DownloadError
    with patch("yt_dlp.YoutubeDL") as mock_ydl_cls:
        mock_instance = MagicMock()
        mock_ydl_cls.return_value.__enter__.return_value = mock_instance
        mock_instance.extract_info.side_effect = yt_dlp.utils.DownloadError("Private video")
        try:
            download_youtube_video("https://www.youtube.com/watch?v=dQw4w9WgXcQ", test_target)
            assert False, "Should have raised ValueError on DownloadError"
        except ValueError as e:
            assert "unavailable or restricted" in str(e)
    print("  [PASS] Unavailable/private video handled with informative error")

    # 6. Download failure cleanup
    with patch("yt_dlp.YoutubeDL") as mock_ydl_cls:
        mock_instance = MagicMock()
        mock_ydl_cls.return_value.__enter__.return_value = mock_instance
        mock_instance.extract_info.return_value = {
            "title": "Test Title",
            "duration": 10,
            "filesize": 1000,
        }
        # Simulate partial file written, then error
        def mock_download(urls):
            test_target.write_bytes(b"partial corrupted data")
            raise Exception("Network connection lost")

        mock_instance.download.side_effect = mock_download
        try:
            download_youtube_video("https://www.youtube.com/watch?v=dQw4w9WgXcQ", test_target)
            assert False, "Should have raised RuntimeError on download failure"
        except RuntimeError as e:
            assert "download failed" in str(e)
            assert not test_target.exists(), "Partial file must be cleaned up on failure"
    print("  [PASS] Partial files cleanly removed on download failure")

    # 7. Successful download simulation using genuine fixture
    with patch("yt_dlp.YoutubeDL") as mock_ydl_cls:
        mock_instance = MagicMock()
        mock_ydl_cls.return_value.__enter__.return_value = mock_instance
        mock_instance.extract_info.return_value = {
            "title": "My Sample Video 2026",
            "duration": 1.0,
            "filesize": SAMPLE_MP4.stat().st_size,
        }
        def mock_download_success(urls):
            shutil.copy(SAMPLE_MP4, test_target)

        mock_instance.download.side_effect = mock_download_success
        result = download_youtube_video("https://www.youtube.com/watch?v=dQw4w9WgXcQ", test_target)
        assert result["title"] == "My_Sample_Video_2026"
        assert result["raw_title"] == "My Sample Video 2026"
        assert result["file_size"] == SAMPLE_MP4.stat().st_size
        assert test_target.exists()
        test_target.unlink(missing_ok=True)
    print("  [PASS] Successful mock download returns sanitized title and valid file")


import asyncio

def test_full_ingestion_pipeline():
    print("\n--- 4. Testing Full Ingestion Pipeline via Route Handler ---")
    created_video_id = None
    created_file = None
    created_thumb = None

    try:
        # Mock download_youtube_video to use our playable MP4 fixture
        def mock_download(canonical_url, output_path, **kwargs):
            shutil.copy(SAMPLE_MP4, output_path)
            return {
                "title": "Test_Ingest_Video",
                "raw_title": "Test Ingest Video (Official)",
                "duration": 1.0,
                "file_size": SAMPLE_MP4.stat().st_size,
                "file_path": output_path,
            }

        with patch("app.services.youtube_ingestion_service.download_youtube_video", side_effect=mock_download):
            req = YouTubeIngestRequest(
                url="https://www.youtube.com/watch?v=dQw4w9WgXcQ",
                confirm_rights=True,
            )
            response = asyncio.run(ingest_youtube_video(req))

            assert response["status"] == "SUCCESS"
            created_video_id = response["video_id"]
            created_file = VIDEOS_DIR / f"{created_video_id}.mp4"
            created_thumb = THUMBNAILS_DIR / f"{created_video_id}.jpg"

            assert response["original_title"] == "Test Ingest Video (Official)"
            assert response["original_filename"] == "Test_Ingest_Video.mp4"
            assert response["downloaded_filename"] == f"{created_video_id}.mp4"
            assert response["metadata_status"] == "COMPLETED"
            assert response["thumbnail_status"] == "COMPLETED"
            assert response["thumbnail_url"] == f"/api/videos/{created_video_id}/thumbnail"
            assert response["duration"] is not None and response["duration"] > 0
            assert response["metadata"] is not None
            assert response["metadata"]["video_codec"] == "h264"

            # Check database persistence
            record = get_video_by_id(created_video_id)
            assert record is not None
            assert record["status"] == "UPLOADED"
            assert record["metadata_status"] == "COMPLETED"
            assert record["thumbnail_status"] == "COMPLETED"
            assert record["duration_seconds"] is not None
            assert record["video_codec"] == "h264"
            assert record["width"] == 320
            assert record["height"] == 240

            # Check filesystem
            assert created_file.exists()
            assert created_thumb.exists()

        print("  [PASS] Full ingestion pipeline creates DB record, extracts metadata, and generates thumbnail")

    finally:
        if created_video_id:
            delete_video_by_id(created_video_id)
        if created_file:
            created_file.unlink(missing_ok=True)
        if created_thumb:
            created_thumb.unlink(missing_ok=True)


def test_pipeline_downstream_failure_resilience():
    print("\n--- 5. Testing Resilience to Downstream Failures ---")
    created_video_id = None
    created_file = None

    try:
        def mock_download(canonical_url, output_path, **kwargs):
            shutil.copy(SAMPLE_MP4, output_path)
            return {
                "title": "Resilience_Test",
                "raw_title": "Resilience Test",
                "duration": 1.0,
                "file_size": SAMPLE_MP4.stat().st_size,
                "file_path": output_path,
            }

        # Simulate metadata extraction failure
        with patch("app.services.youtube_ingestion_service.download_youtube_video", side_effect=mock_download), \
             patch("app.services.youtube_ingestion_service.extract_video_metadata", return_value=(False, None, "Simulated ffprobe crash")):
            
            req = YouTubeIngestRequest(
                url="https://www.youtube.com/watch?v=dQw4w9WgXcQ",
                confirm_rights=True,
            )
            response = asyncio.run(ingest_youtube_video(req))
            created_video_id = response["video_id"]
            created_file = VIDEOS_DIR / f"{created_video_id}.mp4"

            assert response["metadata_status"] == "FAILED"
            assert response["metadata_error"] == "Simulated ffprobe crash"
            # Crucial: video file and DB record must NOT be deleted
            assert created_file.exists()
            record = get_video_by_id(created_video_id)
            assert record is not None
            assert record["metadata_status"] == "FAILED"

        print("  [PASS] Video file and DB record preserved even when metadata extraction fails")
    finally:
        if created_video_id:
            delete_video_by_id(created_video_id)
        if created_file:
            created_file.unlink(missing_ok=True)


def test_http_endpoint_validation():
    print("\n--- 6. Testing HTTP Endpoint Validation via Live Server ---")

    # Missing confirm_rights
    status_code, body = api_post_json(
        "/api/videos/youtube",
        {"url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ", "confirm_rights": False},
    )
    assert status_code == 400, f"Expected 400, got {status_code}: {body}"
    assert "rights or permission" in body.get("detail", "")
    print("  [PASS] HTTP 400 when confirm_rights is False")

    # Omitting confirm_rights
    status_code, body = api_post_json(
        "/api/videos/youtube",
        {"url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ"},
    )
    assert status_code == 400, f"Expected 400, got {status_code}: {body}"
    assert "rights or permission" in body.get("detail", "")
    print("  [PASS] HTTP 400 when confirm_rights is omitted (defaults to False)")

    # Arbitrary domain
    status_code, body = api_post_json(
        "/api/videos/youtube",
        {"url": "https://vimeo.com/123456789", "confirm_rights": True},
    )
    assert status_code == 400, f"Expected 400, got {status_code}: {body}"
    assert "Invalid hostname" in body.get("detail", "")
    print("  [PASS] HTTP 400 for non-YouTube hostnames")

    # Lookalike domain
    status_code, body = api_post_json(
        "/api/videos/youtube",
        {"url": "https://youtube.com.attacker.com/watch?v=dQw4w9WgXcQ", "confirm_rights": True},
    )
    assert status_code == 400, f"Expected 400, got {status_code}: {body}"
    assert "Invalid hostname" in body.get("detail", "")
    print("  [PASS] HTTP 400 for lookalike attacker domain")

    # Playlist URL
    status_code, body = api_post_json(
        "/api/videos/youtube",
        {"url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ&list=PL12345", "confirm_rights": True},
    )
    assert status_code == 400, f"Expected 400, got {status_code}: {body}"
    assert "Playlist" in body.get("detail", "")
    print("  [PASS] HTTP 400 for playlist URLs")

    # Invalid ID
    status_code, body = api_post_json(
        "/api/videos/youtube",
        {"url": "https://www.youtube.com/watch?v=bad", "confirm_rights": True},
    )
    assert status_code == 400, f"Expected 400, got {status_code}: {body}"
    assert "11-character" in body.get("detail", "")
    print("  [PASS] HTTP 400 for invalid video IDs")


def run_all_youtube_tests():
    print("==================================================")
    print("STARTING YOUTUBE INGESTION TEST SUITE")
    print("==================================================")
    test_url_validation()
    test_title_sanitization()
    test_download_service_mocks()
    test_full_ingestion_pipeline()
    test_pipeline_downstream_failure_resilience()
    test_http_endpoint_validation()
    print("==================================================")
    print("ALL YOUTUBE INGESTION TESTS PASSED SUCCESSFULLY!")
    print("==================================================")


if __name__ == "__main__":
    run_all_youtube_tests()
