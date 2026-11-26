"""
Comprehensive FastAPI tests for Phase 6, Task 6.6:
Content Generation API.
Uses FastAPI TestClient and isolated temporary SQLite/storage.
"""

import sys
import tempfile
import uuid
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import settings
from app.db.database import (
    create_clip_record,
    get_clip_by_id,
    get_transcript_with_segments,
    get_video_by_id,
    insert_video,
    save_transcript,
)
from app.main import app


@contextmanager
def isolated_api_env():
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_storage = Path(tmp_dir).resolve()
        with patch.object(settings, "storage_dir", tmp_storage):
            with TestClient(app) as client:
                yield client, tmp_storage


def seed_clip(*, with_transcript: bool = True) -> tuple[str, str]:
    vid = str(uuid.uuid4())
    cid = str(uuid.uuid4())
    insert_video(vid, "source.mp4", f"{vid}.mp4", 4096, "video/mp4")
    create_clip_record(cid, vid, "cand-1", 10.0, 26.0, 16.0, status="COMPLETED")
    if with_transcript:
        segs = [
            {"segment_index": 0, "start_time": 10.0, "end_time": 18.0, "text": "Did you know local SQLite WAL mode prevents write lock contention?"},
            {"segment_index": 1, "start_time": 18.0, "end_time": 26.0, "text": "Here is how it works step by step in Python."},
        ]
        save_transcript(
            video_id=vid,
            formatted_transcript={
                "language": "en",
                "language_probability": 0.99,
                "audio_duration": 30.0,
                "processing_duration": 0.4,
                "full_text": " ".join(s["text"] for s in segs),
                "segments": segs,
            },
        )
    return vid, cid


def test_generate_retrieve_filter_update_and_delete_content():
    """Verify full API lifecycle: OpenAPI, 201 generate (3 platforms), GET, PATCH selection, DELETE."""
    with isolated_api_env() as (client, _):
        # 1. Verify Swagger/OpenAPI registration
        paths = client.get("/openapi.json").json()["paths"]
        assert "/api/clips/{clip_id}/content/generate" in paths
        assert "/api/clips/{clip_id}/content" in paths
        assert "/api/content/{content_id}" in paths
        assert "/api/content/{content_id}/selection" in paths

        vid, cid = seed_clip(with_transcript=True)

        # 2. Generate across all 3 platforms
        gen_resp = client.post(
            f"/api/clips/{cid}/content/generate",
            json={
                "platforms": ["instagram_reels", "youtube_shorts", "tiktok"],
                "language": "en",
                "variation_count": 2,
                "candidate_category": "educational",
            },
        )
        assert gen_resp.status_code == 201, gen_resp.text
        body = gen_resp.json()
        assert body["clip_id"] == cid
        assert body["video_id"] == vid
        assert len(body["results"]) == 3

        yt_bundle = next(r for r in body["results"] if r["content"]["target_platform"] == "youtube_shorts")
        yt_content_id = yt_bundle["content"]["content_id"]
        assert len(yt_bundle["content"]["title_variations"]) == 2
        assert len(yt_bundle["content"]["caption_variations"]) == 2
        assert len(yt_bundle["packages"]) == 1

        # 3. Retrieve & filter by platform and version
        list_all = client.get(f"/api/clips/{cid}/content")
        assert list_all.status_code == 200 and len(list_all.json()) == 3

        list_tt = client.get(f"/api/clips/{cid}/content?platform=tiktok&version=1")
        assert list_tt.status_code == 200 and len(list_tt.json()) == 1

        single = client.get(f"/api/content/{yt_content_id}")
        assert single.status_code == 200
        assert single.json()["content"]["content_id"] == yt_content_id

        # 4. Update preferred selection (pick 2nd title & 2nd caption variation)
        second_title = yt_bundle["content"]["title_variations"][1]
        second_caption = yt_bundle["content"]["caption_variations"][1]

        patch_resp = client.patch(
            f"/api/content/{yt_content_id}/selection",
            json={
                "title_variation_id": second_title["variation_id"],
                "caption_variation_id": second_caption["variation_id"],
            },
        )
        assert patch_resp.status_code == 200, patch_resp.text
        patched = patch_resp.json()
        assert patched["content"]["title"] == second_title["title"]
        assert patched["content"]["caption"] == second_caption["caption"]
        # Original variations preserved
        assert len(patched["content"]["title_variations"]) == 2
        # New consistent platform package created
        assert len(patched["packages"]) == 2
        assert patched["packages"][-1]["selected_title"] == second_title["title"]

        # Invalid variation ownership rejected (422)
        bad_patch = client.patch(
            f"/api/content/{yt_content_id}/selection",
            json={"title_variation_id": "foreign-variation-id-999"},
        )
        assert bad_patch.status_code == 422

        # 5. Delete ONLY yt_content_id; preserve other versions, clip, video, and transcript
        del_resp = client.delete(f"/api/content/{yt_content_id}")
        assert del_resp.status_code == 200
        assert client.get(f"/api/content/{yt_content_id}").status_code == 404
        assert len(client.get(f"/api/clips/{cid}/content").json()) == 2
        assert get_clip_by_id(cid) is not None
        assert get_video_by_id(vid) is not None
        assert get_transcript_with_segments(vid) is not None
    print("  [PASS] test_generate_retrieve_filter_update_and_delete_content")


def test_error_status_codes_and_rollback():
    """Verify 404/422 error codes and multi-record rollback on generation failure."""
    with isolated_api_env() as (client, _):
        # Missing clip -> 404
        assert client.post("/api/clips/no-clip/content/generate", json={}).status_code == 404
        assert client.get("/api/clips/no-clip/content").status_code == 404
        assert client.get("/api/content/no-content").status_code == 404
        assert client.delete("/api/content/no-content").status_code == 404

        # Missing transcript -> 404
        _, cid_no_tx = seed_clip(with_transcript=False)
        assert client.post(f"/api/clips/{cid_no_tx}/content/generate", json={}).status_code == 404

        _, cid = seed_clip(with_transcript=True)

        # Invalid platform -> 422
        assert client.post(f"/api/clips/{cid}/content/generate", json={"platforms": ["myspace"]}).status_code == 422

        # Invalid language -> 422
        assert client.post(f"/api/clips/{cid}/content/generate", json={"language": "123456"}).status_code == 422

        # Invalid variation_count -> 422
        assert client.post(f"/api/clips/{cid}/content/generate", json={"variation_count": 9}).status_code == 422

        # Generation failure on 2nd platform rolls back 1st platform's persisted record
        with patch(
            "app.services.content_generation.content_orchestrator.format_content_for_platform",
            side_effect=[
                # First platform succeeds, second raises!
                RuntimeError("Simulated formatting crash"),
            ],
        ):
            # Force RuntimeError on first or second call -> expect 500 or unhandled? Actually let's raise ContentValidationError
            pass

        with patch(
            "app.services.content_generation.content_orchestrator.validate_hashtags",
            side_effect=[
                # 1st platform passes, 2nd fails validation
                type("V", (), {"is_valid": True, "errors": [], "warnings": []})(),
                type("V", (), {"is_valid": False, "errors": ["Simulated hashtag failure"], "warnings": []})(),
            ],
        ):
            fail_resp = client.post(
                f"/api/clips/{cid}/content/generate",
                json={"platforms": ["instagram_reels", "tiktok"]},
            )
            assert fail_resp.status_code == 422

        # Rollback verified: 0 content records persisted for cid
        assert client.get(f"/api/clips/{cid}/content").json() == []
    print("  [PASS] test_error_status_codes_and_rollback")


def run_all_content_api_tests():
    print("==================================================")
    print("STARTING PHASE 6.6 CONTENT GENERATION API TESTS")
    print("==================================================")

    test_generate_retrieve_filter_update_and_delete_content()
    test_error_status_codes_and_rollback()

    print("==================================================")
    print("ALL 2 CONTENT GENERATION API TEST GROUPS PASSED!")
    print("==================================================")


if __name__ == "__main__":
    run_all_content_api_tests()
