import io
import math
import shutil
import sys
import tempfile
import asyncio
from pathlib import Path
from unittest.mock import patch, MagicMock

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import yt_dlp
from fastapi import HTTPException, UploadFile, status
from fastapi.responses import FileResponse

from app.core.config import settings
from app.db.database import (
    init_db,
    get_db_connection,
    get_video_by_id,
    insert_video,
    delete_video_by_id,
)
from app.services.video_metadata import extract_video_metadata
from app.services.thumbnail_service import generate_video_thumbnail
from app.services.youtube_service import (
    validate_youtube_url,
    sanitize_title,
    download_youtube_video,
)
from app.api.routes.videos import (
    upload_video,
    ingest_youtube_video,
    get_video_details,
    get_video_library,
    get_video_thumbnail,
    delete_video,
    get_storage_summary,
    YouTubeIngestRequest,
)

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"
SAMPLE_MP4 = FIXTURES_DIR / "sample_with_audio.mp4"


def is_valid_jpeg(data: bytes) -> bool:
    """Check JPEG SOI and EOI markers."""
    return len(data) >= 4 and data[:2] == b"\xff\xd8" and data[-2:] == b"\xff\xd9"


def make_upload_file(name: str, content: bytes, content_type: str = "video/mp4") -> UploadFile:
    """Helper to construct an UploadFile for direct route testing."""
    return UploadFile(
        file=io.BytesIO(content),
        filename=name,
        headers={"content-type": content_type},
    )


class IsolatedE2ETestContext:
    """Context manager for complete test isolation using a temporary directory."""

    def __init__(self):
        self.temp_dir = None
        self.original_storage_dir = None

    def __enter__(self):
        self.temp_dir = tempfile.mkdtemp(prefix="clippora_e2e_")
        self.original_storage_dir = settings.storage_dir
        settings.storage_dir = Path(self.temp_dir)
        init_db()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        settings.storage_dir = self.original_storage_dir
        if self.temp_dir and Path(self.temp_dir).exists():
            shutil.rmtree(self.temp_dir, ignore_errors=True)


# =========================================================================
# 1. COMPLETE MP4 INGESTION LIFECYCLE
# =========================================================================

def test_mp4_complete_lifecycle():
    print("\n--- 1. Testing Complete MP4 Ingestion Lifecycle ---")
    with IsolatedE2ETestContext():
        mp4_bytes = SAMPLE_MP4.read_bytes()
        upload_f = make_upload_file("podcast_sample.mp4", mp4_bytes, "video/mp4")

        # 1. Upload
        res = asyncio.run(upload_video(file=upload_f))
        assert res["status"] == "SUCCESS"
        video_id = res["video_id"]
        assert video_id is not None
        assert res["original_filename"] == "podcast_sample.mp4"
        assert res["file_size"] == len(mp4_bytes)
        assert res["mime_type"] == "video/mp4"
        assert res["processing_status"] == "UPLOADED"
        assert res["metadata_status"] == "COMPLETED"
        assert res["thumbnail_status"] == "COMPLETED"
        assert res["thumbnail_url"] == f"/api/videos/{video_id}/thumbnail"
        print("  ✓ Step 1 & 2: Successful upload response returned")

        # 2. Database record
        db_rec = get_video_by_id(video_id)
        assert db_rec is not None
        assert db_rec["id"] == video_id
        assert db_rec["original_filename"] == "podcast_sample.mp4"
        assert db_rec["status"] == "UPLOADED"
        assert db_rec["duration_seconds"] == 1.0
        assert db_rec["width"] == 320
        assert db_rec["height"] == 240
        assert db_rec["video_codec"] == "h264"
        print("  ✓ Step 3 & 5: Database record created with accurate FFprobe metadata")

        # 3. Video storage
        stored_video_path = settings.videos_dir / f"{video_id}.mp4"
        assert stored_video_path.exists()
        assert stored_video_path.stat().st_size == len(mp4_bytes)
        print("  ✓ Step 4: Stored video exists at backend/storage/videos/<uuid>.mp4")

        # 4. Thumbnail accessible
        stored_thumb_path = settings.thumbnails_dir / f"{video_id}.jpg"
        assert stored_thumb_path.exists()
        thumb_bytes = stored_thumb_path.read_bytes()
        assert is_valid_jpeg(thumb_bytes)

        thumb_resp = get_video_thumbnail(video_id=video_id)
        assert isinstance(thumb_resp, FileResponse)
        assert thumb_resp.media_type == "image/jpeg"
        print("  ✓ Step 6: Thumbnail file verified on disk and served via endpoint")

        # 5. Details endpoint
        details = get_video_details(video_id=video_id)
        assert details["video_id"] == video_id
        assert details["upload_status"] == "UPLOADED"
        assert details["metadata_status"] == "COMPLETED"
        assert details["metadata"]["video_codec"] == "h264"
        assert details["thumbnail_url"] == f"/api/videos/{video_id}/thumbnail"
        print("  ✓ Step 7: Video details endpoint returns complete record")

        # 6. Listing endpoint
        lib = get_video_library(page=1, limit=10)
        assert lib["total_count"] == 1
        assert len(lib["items"]) == 1
        assert lib["items"][0].video_id == video_id
        print("  ✓ Step 8: Video library listing includes the uploaded video")

        # 7. Storage summary
        summary = get_storage_summary()
        assert summary["total_videos_db"] == 1
        assert summary["total_video_files"] == 1
        assert summary["total_thumbnail_files"] == 1
        assert summary["total_video_bytes"] == len(mp4_bytes)
        assert summary["total_thumbnail_bytes"] == len(thumb_bytes)
        print("  ✓ Step 9: Storage summary accurately measures disk and DB stats")

        # 8. Deletion
        del_res = delete_video(video_id=video_id)
        assert del_res["status"] == "SUCCESS"
        assert del_res["deleted_video_file"] is True
        assert del_res["deleted_thumbnail_file"] is True

        assert get_video_by_id(video_id) is None
        assert not stored_video_path.exists()
        assert not stored_thumb_path.exists()

        summary_after = get_storage_summary()
        assert summary_after["total_videos_db"] == 0
        assert summary_after["total_video_files"] == 0
        assert summary_after["total_thumbnail_files"] == 0
        print("  ✓ Step 10 & 11: Cascade deletion removes DB record, video, and thumbnail cleanly")


# =========================================================================
# 2. COMPLETE YOUTUBE INGESTION LIFECYCLE
# =========================================================================

def test_youtube_complete_lifecycle():
    print("\n--- 2. Testing Complete YouTube Ingestion Lifecycle ---")
    with IsolatedE2ETestContext():
        def mock_download(canonical_url, output_path, **kwargs):
            shutil.copy(SAMPLE_MP4, output_path)
            return {
                "title": "Clippora_Intro",
                "raw_title": "Clippora: Automated Short-Form Content",
                "duration": 1.0,
                "file_size": SAMPLE_MP4.stat().st_size,
                "file_path": output_path,
            }

        with patch("app.api.routes.videos.download_youtube_video", side_effect=mock_download):
            req = YouTubeIngestRequest(
                url="https://www.youtube.com/watch?v=dQw4w9WgXcQ",
                confirm_rights=True,
            )
            res = asyncio.run(ingest_youtube_video(payload=req))

            assert res["status"] == "SUCCESS"
            video_id = res["video_id"]
            assert res["original_title"] == "Clippora: Automated Short-Form Content"
            assert res["original_filename"] == "Clippora_Intro.mp4"
            assert res["downloaded_filename"] == f"{video_id}.mp4"
            assert res["metadata_status"] == "COMPLETED"
            assert res["thumbnail_status"] == "COMPLETED"
            print("  ✓ Step 1-6: YouTube URL validated, downloaded to MP4, metadata & thumbnail extracted")

            # Check DB
            db_rec = get_video_by_id(video_id)
            assert db_rec is not None
            assert db_rec["status"] == "UPLOADED"
            assert db_rec["video_codec"] == "h264"
            assert db_rec["width"] == 320

            # Check Details and Library
            details = get_video_details(video_id)
            assert details["video_id"] == video_id

            lib = get_video_library(page=1, limit=10)
            assert lib["total_count"] == 1
            assert lib["items"][0].video_id == video_id
            print("  ✓ Step 7: Details and library endpoints expose the ingested YouTube video")

            # Check Deletion
            del_res = delete_video(video_id)
            assert del_res["status"] == "SUCCESS"
            assert get_video_by_id(video_id) is None
            assert not (settings.videos_dir / f"{video_id}.mp4").exists()
            assert not (settings.thumbnails_dir / f"{video_id}.jpg").exists()
            print("  ✓ Step 8: Deletion cleans up all assets and DB record")


# =========================================================================
# 3. FAILURE SCENARIOS & RESILIENCE
# =========================================================================

def test_failure_scenarios():
    print("\n--- 3. Testing Failure Scenarios & Edge Cases ---")
    with IsolatedE2ETestContext():
        # 1. Invalid upload extension (.avi)
        try:
            asyncio.run(upload_video(make_upload_file("test.avi", b"fake", "video/avi")))
            assert False, "Should have rejected .avi"
        except HTTPException as e:
            assert e.status_code == 400
            assert "Unsupported file extension" in e.detail
        print("  ✓ Invalid file extension rejected (400)")

        # 2. Corrupt MP4 (missing ftyp box)
        try:
            asyncio.run(upload_video(make_upload_file("corrupt.mp4", b"not_an_mp4_at_all_12345", "video/mp4")))
            assert False, "Should have rejected corrupt MP4"
        except HTTPException as e:
            assert e.status_code == 400
            assert "missing 'ftyp' box" in e.detail
        print("  ✓ Corrupt MP4 container rejected (400)")

        # 3. Empty upload (0 bytes)
        try:
            asyncio.run(upload_video(make_upload_file("empty.mp4", b"", "video/mp4")))
            assert False, "Should have rejected empty file"
        except HTTPException as e:
            assert e.status_code == 400
            assert "empty" in e.detail
        print("  ✓ Empty file rejected (400)")

        # 4. Invalid YouTube URL
        for bad_url in [
            "https://vimeo.com/12345",
            "https://youtube.com.attacker.com/watch?v=dQw4w9WgXcQ",
            "http://localhost/watch?v=dQw4w9WgXcQ",
            "https://www.youtube.com/playlist?list=PL123",
            "https://www.youtube.com/watch?v=too_short",
        ]:
            try:
                asyncio.run(ingest_youtube_video(YouTubeIngestRequest(url=bad_url, confirm_rights=True)))
                assert False, f"Should have rejected bad URL: {bad_url}"
            except HTTPException as e:
                assert e.status_code == 400
        print("  ✓ Malformed, lookalike, SSRF, playlist, and invalid URLs rejected (400)")

        # 5. Missing YouTube rights confirmation
        try:
            asyncio.run(ingest_youtube_video(YouTubeIngestRequest(url="https://www.youtube.com/watch?v=dQw4w9WgXcQ", confirm_rights=False)))
            assert False, "Should have rejected unconfirmed rights"
        except HTTPException as e:
            assert e.status_code == 400
            assert "rights or permission" in e.detail
        print("  ✓ Missing confirm_rights rejected (400)")

        # 6. Unavailable YouTube video (DownloadError)
        with patch("yt_dlp.YoutubeDL") as mock_ydl:
            mock_inst = MagicMock()
            mock_ydl.return_value.__enter__.return_value = mock_inst
            mock_inst.extract_info.side_effect = yt_dlp.utils.DownloadError("Video private")
            try:
                asyncio.run(ingest_youtube_video(YouTubeIngestRequest(url="https://www.youtube.com/watch?v=dQw4w9WgXcQ", confirm_rights=True)))
                assert False, "Should have handled unavailable video"
            except HTTPException as e:
                assert e.status_code == 400
                assert "unavailable or restricted" in e.detail
        print("  ✓ Unavailable/private YouTube video handled gracefully (400)")

        # 7. YouTube download failure & partial file cleanup
        test_stem_file = settings.videos_dir / "test_partial_check.mp4"
        with patch("yt_dlp.YoutubeDL") as mock_ydl:
            mock_inst = MagicMock()
            mock_ydl.return_value.__enter__.return_value = mock_inst
            mock_inst.extract_info.return_value = {"title": "Test", "duration": 10, "filesize": 1000}
            def fail_download(urls):
                test_stem_file.write_bytes(b"partial corrupted")
                raise Exception("Network failure")
            mock_inst.download.side_effect = fail_download

            try:
                download_youtube_video("https://www.youtube.com/watch?v=dQw4w9WgXcQ", test_stem_file)
                assert False, "Should have raised on network failure"
            except RuntimeError as e:
                assert "download failed" in str(e)
                assert not test_stem_file.exists(), "Partial file must be cleaned up"
        print("  ✓ Download failure cleans up partial file from storage")

        # 8. Maximum duration exceeded (> 7200s)
        with patch("yt_dlp.YoutubeDL") as mock_ydl:
            mock_inst = MagicMock()
            mock_ydl.return_value.__enter__.return_value = mock_inst
            mock_inst.extract_info.return_value = {"title": "Long", "duration": 99999, "filesize": 1000}
            try:
                download_youtube_video("https://www.youtube.com/watch?v=dQw4w9WgXcQ", test_stem_file, max_duration=7200)
                assert False, "Should have rejected duration > 7200s"
            except ValueError as e:
                assert "exceeds maximum allowed duration" in str(e)
        print("  ✓ Maximum duration limit enforced pre-download")

        # 9. Maximum file size exceeded on upload
        original_max_mb = settings.max_upload_size_mb
        try:
            settings.max_upload_size_mb = 0  # 0 MB forces immediate 413
            mp4_content = SAMPLE_MP4.read_bytes()
            upload_f = make_upload_file("big.mp4", mp4_content, "video/mp4")
            try:
                asyncio.run(upload_video(file=upload_f))
                assert False, "Should have raised 413"
            except HTTPException as e:
                assert e.status_code in (413, getattr(status, "HTTP_413_CONTENT_TOO_LARGE", 413))
            # Verify no orphaned file left
            assert len(list(settings.videos_dir.glob("*.mp4"))) == 0
        finally:
            settings.max_upload_size_mb = original_max_mb
        print("  ✓ Maximum file size enforced and partial files removed")

        # 10. Downstream failure resilience: FFprobe failure does not delete video
        mp4_content = SAMPLE_MP4.read_bytes()
        with patch("app.api.routes.videos.extract_video_metadata", return_value=(False, None, "FFprobe corrupted binary")):
            res = asyncio.run(upload_video(file=make_upload_file("resilience.mp4", mp4_content, "video/mp4")))
            res_id = res["video_id"]
            assert res["metadata_status"] == "FAILED"
            assert (settings.videos_dir / f"{res_id}.mp4").exists(), "Video must be preserved"
            assert get_video_by_id(res_id) is not None, "DB record must be preserved"
            delete_video(res_id)
        print("  ✓ FFprobe failure marks FAILED without deleting uploaded video")

        # 11. Downstream failure resilience: Thumbnail failure does not delete video
        with patch("app.api.routes.videos.generate_video_thumbnail", return_value=(False, "FFmpeg timeout")):
            res = asyncio.run(upload_video(file=make_upload_file("resilience_thumb.mp4", mp4_content, "video/mp4")))
            res_id = res["video_id"]
            assert res["thumbnail_status"] == "FAILED"
            assert (settings.videos_dir / f"{res_id}.mp4").exists(), "Video must be preserved"
            assert get_video_by_id(res_id) is not None, "DB record must be preserved"
            delete_video(res_id)
        print("  ✓ Thumbnail failure marks FAILED without deleting uploaded video")

        # 12. Unknown video ID handling
        fake_id = "00000000-0000-0000-0000-000000000000"
        for endpoint_func in [get_video_details, get_video_thumbnail, delete_video]:
            try:
                endpoint_func(fake_id)
                assert False, f"{endpoint_func.__name__} should return 404 for unknown ID"
            except HTTPException as e:
                assert e.status_code == 404
        print("  ✓ Unknown video ID returns 404 across details, thumbnail, and deletion")

        # 13. Missing video file on disk during deletion handled gracefully
        mp4_content = SAMPLE_MP4.read_bytes()
        res = asyncio.run(upload_video(file=make_upload_file("ghost.mp4", mp4_content, "video/mp4")))
        ghost_id = res["video_id"]
        # Intentionally unlink the file behind the scenes
        (settings.videos_dir / f"{ghost_id}.mp4").unlink(missing_ok=True)
        del_resp = delete_video(ghost_id)
        assert del_resp["deleted_video_file"] is False
        assert get_video_by_id(ghost_id) is None, "DB record safely removed despite missing file"
        print("  ✓ Missing video file on disk handled gracefully on deletion")


# =========================================================================
# 4. PAGINATION, SEARCH, FILTERING & STORAGE CONSISTENCY
# =========================================================================

def test_pagination_and_storage_consistency():
    print("\n--- 4. Testing Pagination, Filtering & Storage Consistency ---")
    with IsolatedE2ETestContext():
        mp4_bytes = SAMPLE_MP4.read_bytes()
        video_ids = []

        # Create 5 distinct test videos
        titles = [
            "alpha_tutorial.mp4",
            "beta_podcast.mp4",
            "gamma_interview.mp4",
            "delta_tutorial.mp4",
            "epsilon_podcast.mp4",
        ]

        for title in titles:
            upload_f = make_upload_file(title, mp4_bytes, "video/mp4")
            res = asyncio.run(upload_video(file=upload_f))
            video_ids.append(res["video_id"])

        print(f"  ✓ Uploaded {len(video_ids)} distinct videos into isolated storage")

        # Verify storage summary
        summary = get_storage_summary()
        assert summary["total_videos_db"] == 5
        assert summary["total_video_files"] == 5
        assert summary["total_thumbnail_files"] == 5
        assert summary["total_video_bytes"] == len(mp4_bytes) * 5
        print("  ✓ Storage summary accurately counts 5 videos, 5 thumbnails, and exact bytes")

        # Pagination: Page 1 with limit 2
        p1 = get_video_library(page=1, limit=2)
        assert p1["total_count"] == 5
        assert p1["total_pages"] == 3
        assert p1["page"] == 1
        assert len(p1["items"]) == 2

        # Pagination: Page 3 with limit 2 (last page, 1 item remaining)
        p3 = get_video_library(page=3, limit=2)
        assert p3["total_count"] == 5
        assert p3["total_pages"] == 3
        assert len(p3["items"]) == 1

        # Ordering check: Newest first
        all_items = get_video_library(page=1, limit=10)["items"]
        assert len(all_items) == 5
        for i in range(len(all_items) - 1):
            assert all_items[i].created_at >= all_items[i + 1].created_at
        returned_filenames = {item.original_filename for item in all_items}
        assert returned_filenames == set(titles)
        print("  ✓ Pagination boundaries, all-items coverage, and newest-first ordering verified")

        # Search filter: "tutorial"
        search_res = get_video_library(page=1, limit=10, search="tutorial")
        assert search_res["total_count"] == 2
        for item in search_res["items"]:
            assert "tutorial" in item.original_filename
        print("  ✓ Search filter successfully isolates matching filenames")

        # Status filter: "UPLOADED"
        status_res = get_video_library(page=1, limit=10, status_filter="UPLOADED")
        assert status_res["total_count"] == 5

        # Metadata status filter: "COMPLETED"
        meta_res = get_video_library(page=1, limit=10, metadata_status="COMPLETED")
        assert meta_res["total_count"] == 5

        # Invalid filter value rejection (400)
        try:
            get_video_library(page=1, limit=10, status_filter="NONEXISTENT")
            assert False, "Should have rejected invalid status filter"
        except HTTPException as e:
            assert e.status_code == 400
        print("  ✓ Status filters verified and invalid filter values rejected (400)")

        # Deletion updates storage totals
        delete_video(video_ids[0])
        summary_after_del = get_storage_summary()
        assert summary_after_del["total_videos_db"] == 4
        assert summary_after_del["total_video_files"] == 4
        assert summary_after_del["total_thumbnail_files"] == 4
        assert summary_after_del["total_video_bytes"] == len(mp4_bytes) * 4
        print("  ✓ Deletion immediately updates aggregate storage metrics")


# =========================================================================
# RUNNER
# =========================================================================

def run_all_e2e_tests():
    print("==================================================")
    print("STARTING CLIPPORA END-TO-END INGESTION TEST SUITE")
    print("==================================================")
    test_mp4_complete_lifecycle()
    test_youtube_complete_lifecycle()
    test_failure_scenarios()
    test_pagination_and_storage_consistency()
    print("==================================================")
    print("ALL END-TO-END INGESTION TESTS PASSED SUCCESSFULLY!")
    print("==================================================")


if __name__ == "__main__":
    run_all_e2e_tests()
