import io
import json
import uuid
import sqlite3
import urllib.request
import urllib.error
from pathlib import Path

BASE_URL = "http://127.0.0.1:8000"
BACKEND_DIR = Path(__file__).resolve().parent.parent
STORAGE_DIR = BACKEND_DIR / "storage"
VIDEOS_DIR = STORAGE_DIR / "videos"
THUMBNAILS_DIR = STORAGE_DIR / "thumbnails"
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


def api_get(endpoint: str):
    req = urllib.request.Request(f"{BASE_URL}{endpoint}", method="GET")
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


def api_delete(endpoint: str):
    req = urllib.request.Request(f"{BASE_URL}{endpoint}", method="DELETE")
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


def run_library_tests():
    print("==================================================")
    print("STARTING VIDEO LIBRARY & STORAGE API TEST SUITE")
    print("==================================================")

    # 1. Storage Summary Endpoint
    print("\n--- Test 1: Storage Summary Endpoint ---")
    status_code, summary = api_get("/api/videos/storage/summary")
    print(f"Status Code: {status_code}")
    print(f"Summary: {summary}")
    assert status_code == 200
    assert "total_videos_db" in summary
    assert "total_video_files" in summary
    assert "total_thumbnail_files" in summary
    assert "total_storage_bytes" in summary
    assert "human_readable_total" in summary
    print("✓ Test 1 Passed: Storage summary returned valid metrics!")

    # 2. Upload Seed Videos for Library Testing
    print("\n--- Test 2: Upload Seed Videos for Testing ---")
    with open(FIXTURES_DIR / "sample_with_audio.mp4", "rb") as f:
        video_bytes = f.read()

    _, seed1 = send_multipart_upload("alpha_podcast_100%.mp4", video_bytes)
    _, seed2 = send_multipart_upload("beta_interview_part_1.mp4", video_bytes)
    _, seed3 = send_multipart_upload("gamma_short_clip.mp4", video_bytes)

    id1, id2, id3 = seed1["video_id"], seed2["video_id"], seed3["video_id"]
    print(f"Uploaded seed videos: {id1}, {id2}, {id3}")

    # 3. Video Listing & Pagination
    print("\n--- Test 3: Video Listing & Pagination ---")
    code, list_resp = api_get("/api/videos?page=1&limit=2")
    assert code == 200
    assert len(list_resp["items"]) == 2
    assert list_resp["total_count"] >= 3
    assert list_resp["page"] == 1
    assert list_resp["limit"] == 2
    assert list_resp["total_pages"] >= 2
    print(f"✓ Test 3 Passed: Page 1 returned 2 items out of {list_resp['total_count']} total!")

    # 4. Search by Filename
    print("\n--- Test 4: Search by Filename ---")
    code, search_resp = api_get("/api/videos?search=beta_interview")
    assert code == 200
    assert search_resp["total_count"] >= 1
    found = any(item["video_id"] == id2 for item in search_resp["items"])
    assert found, "Expected id2 to be found by search query!"
    print("✓ Test 4 Passed: Search by filename successfully located item!")

    # 5. Search with SQL Wildcard Characters ('%', '_', '\')
    print("\n--- Test 5: Search with SQL Wildcards ---")
    # Search for literal '%' in filename 'alpha_podcast_100%.mp4'
    code, wildcard_resp = api_get("/api/videos?search=100%")
    assert code == 200
    assert any(item["video_id"] == id1 for item in wildcard_resp["items"])

    # Search for non-existent pattern with wildcards
    code, empty_search = api_get("/api/videos?search=non_existent_pattern_12345%")
    assert code == 200
    assert empty_search["total_count"] == 0
    print("✓ Test 5 Passed: SQL wildcards escaped cleanly without query injection or false positives!")

    # 6. Filtering by Valid Status
    print("\n--- Test 6: Filtering by Valid Status ---")
    code, filter_resp = api_get("/api/videos?metadata_status=COMPLETED&thumbnail_status=COMPLETED")
    assert code == 200
    assert filter_resp["total_count"] >= 3
    for it in filter_resp["items"]:
        assert it["metadata_status"] == "COMPLETED"
        assert it["thumbnail_status"] == "COMPLETED"
        assert it["thumbnail_url"] is not None
    print("✓ Test 6 Passed: Valid status filters returned matching items!")

    # 7. Rejecting Invalid Filter Values
    print("\n--- Test 7: Rejecting Invalid Filter Values (400 Bad Request) ---")
    code, err_filter = api_get("/api/videos?metadata_status=INVALID_STATUS")
    assert code == 400
    assert "Invalid metadata_status filter" in err_filter["detail"]

    code, err_status = api_get("/api/videos?status=NON_EXISTENT")
    assert code == 400
    print("✓ Test 7 Passed: Invalid filter values rejected with 400 Bad Request!")

    # 8. Ordering (Newest First)
    print("\n--- Test 8: Newest First Ordering ---")
    code, order_resp = api_get("/api/videos?limit=10")
    items = order_resp["items"]
    for i in range(len(items) - 1):
        assert items[i]["created_at"] >= items[i + 1]["created_at"], "Items are not sorted newest-first!"
    print("✓ Test 8 Passed: Newest-first ordering verified!")

    # 9. GET Single Video Details
    print("\n--- Test 9: GET Single Video Details ---")
    code, det = api_get(f"/api/videos/{id1}")
    assert code == 200
    assert det["video_id"] == id1
    assert det["original_filename"] == "alpha_podcast_100%.mp4"
    assert det["metadata_status"] == "COMPLETED"
    assert det["thumbnail_status"] == "COMPLETED"
    print("✓ Test 9 Passed: Single video details returned complete metadata and thumbnail URL!")

    # 10. Delete Video Endpoint (DELETE /api/videos/{video_id})
    print("\n--- Test 10: Delete Video Endpoint ---")
    v_file = VIDEOS_DIR / f"{id3}.mp4"
    t_file = THUMBNAILS_DIR / f"{id3}.jpg"
    assert v_file.exists()
    assert t_file.exists()

    code, del_resp = api_delete(f"/api/videos/{id3}")
    print(f"Delete Status Code: {code}")
    print(f"Delete Response: {del_resp}")
    assert code == 200
    assert del_resp["status"] == "SUCCESS"
    assert del_resp["deleted_video_file"] is True
    assert del_resp["deleted_thumbnail_file"] is True

    # Confirm files deleted from disk
    assert not v_file.exists(), "Video file was not removed from disk!"
    assert not t_file.exists(), "Thumbnail file was not removed from disk!"

    # Confirm record removed from database
    conn = sqlite3.connect(DB_PATH)
    r = conn.execute("SELECT * FROM videos WHERE id = ?", (id3,)).fetchone()
    conn.close()
    assert r is None, "Database record was not deleted!"

    # Confirm GET returns 404
    get_after_del, _ = api_get(f"/api/videos/{id3}")
    assert get_after_del == 404
    print("✓ Test 10 Passed: Video, thumbnail, and database record cleanly deleted!")

    # 11. Delete Unknown Video ID
    print("\n--- Test 11: Delete Unknown Video ID (404) ---")
    code, del_404 = api_delete(f"/api/videos/{uuid.uuid4()}")
    assert code == 404
    print("✓ Test 11 Passed: Unknown video ID returns 404 Not Found on deletion!")

    # 12. Delete Video when Files are Already Missing on Disk
    print("\n--- Test 12: Delete Video with Missing Files on Disk ---")
    # Delete id2 file manually first
    v2_file = VIDEOS_DIR / f"{id2}.mp4"
    v2_file.unlink(missing_ok=True)
    assert not v2_file.exists()

    code, del_missing = api_delete(f"/api/videos/{id2}")
    assert code == 200
    assert del_missing["deleted_video_file"] is False  # reports file wasn't on disk

    # DB record should still be cleanly removed
    get_missing, _ = api_get(f"/api/videos/{id2}")
    assert get_missing == 404
    print("✓ Test 12 Passed: Missing files handled gracefully and DB record safely removed!")

    # Clean up id1
    api_delete(f"/api/videos/{id1}")

    print("\n==================================================")
    print("ALL 12 VIDEO LIBRARY TESTS PASSED SUCCESSFULLY!")
    print("==================================================")


if __name__ == "__main__":
    run_library_tests()
