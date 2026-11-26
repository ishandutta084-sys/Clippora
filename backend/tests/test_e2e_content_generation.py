"""
Phase 6.7: Full End-to-End Content Generation Verification.

Exercises the complete Phase 6 workflow against FastAPI + SQLite in an
isolated temporary environment:
Video -> Saved Transcript -> Phase 4 Candidate -> Rendered Clip ->
POST /api/clips/{clip_id}/content/generate (3 platforms) ->
GET / PATCH selection / Version 2 / DELETE Version 1 ->
DB integrity, grounding checks, OpenAPI & health verification.
"""

import sqlite3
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
    get_clip_content_by_id,
    get_transcript_with_segments,
    get_video_by_id,
    init_db,
    insert_video,
    save_transcript,
)
from app.main import app
from app.services.moment_detection_pipeline import detect_moments_for_video


@contextmanager
def isolated_e2e_env():
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_storage = Path(tmp_dir).resolve()
        with patch.object(settings, "storage_dir", tmp_storage):
            with TestClient(app) as client:
                yield client, tmp_storage


def test_full_phase6_e2e_content_pipeline():
    """Verify full E2E API workflow, grounding, versioning, platform packages, and DB integrity."""
    with isolated_e2e_env() as (client, _):
        # 0. Health & OpenAPI check
        assert client.get("/health").json()["status"] == "healthy"
        paths = client.get("/openapi.json").json()["paths"]
        for expected_route in (
            "/api/clips/{clip_id}/content/generate",
            "/api/clips/{clip_id}/content",
            "/api/content/{content_id}",
            "/api/content/{content_id}/selection",
        ):
            assert expected_route in paths, f"Missing OpenAPI route: {expected_route}"

        # 1. Create video, saved transcript, Phase 4 candidate, and rendered clip
        vid = str(uuid.uuid4())
        insert_video(vid, "e2e_talk.mp4", f"{vid}.mp4", 8192, "video/mp4")
        segments = [
            {
                "segment_index": 0,
                "start_time": 0.0,
                "end_time": 9.0,
                "text": "Did you know local SQLite WAL mode prevents write lock contention?",
                "avg_log_probability": -0.15,
                "no_speech_probability": 0.02,
            },
            {
                "segment_index": 1,
                "start_time": 9.0,
                "end_time": 18.0,
                "text": "Here is how it works step by step in production Python services.",
                "avg_log_probability": -0.14,
                "no_speech_probability": 0.02,
            },
            {
                "segment_index": 2,
                "start_time": 18.0,
                "end_time": 27.0,
                "text": "And that single pragma keeps local database reads fast and predictable!",
                "avg_log_probability": -0.16,
                "no_speech_probability": 0.03,
            },
        ]
        full_text = " ".join(s["text"] for s in segments)
        save_transcript(
            video_id=vid,
            formatted_transcript={
                "language": "en",
                "language_probability": 0.99,
                "audio_duration": 27.0,
                "processing_duration": 0.5,
                "full_text": full_text,
                "segments": segments,
            },
        )
        selection = detect_moments_for_video(vid, requested_count=10)
        assert len(selection.selected_candidates) >= 1
        cand = selection.selected_candidates[0]

        clip_id = str(uuid.uuid4())
        create_clip_record(
            clip_id=clip_id,
            video_id=vid,
            candidate_id=cand.candidate_id,
            start_time=cand.start_time,
            end_time=cand.end_time,
            requested_duration=cand.duration,
            status="COMPLETED",
        )

        # 2. Generate v1 content across all 3 platforms via API
        gen_v1 = client.post(
            f"/api/clips/{clip_id}/content/generate",
            json={
                "platforms": ["instagram_reels", "youtube_shorts", "tiktok"],
                "language": "en",
                "variation_count": 3,
                "candidate_category": cand.category.value if cand.category.value != "unknown" else "educational",
                "spoken_hook_text": cand.hook_text,
            },
        )
        assert gen_v1.status_code == 201, gen_v1.text
        v1_data = gen_v1.json()
        assert len(v1_data["results"]) == 3

        # 3. Verify grounding & platform formatting for all 3 platforms
        examples = {}
        for bundle in v1_data["results"]:
            c = bundle["content"]
            pkg = bundle["packages"][0]
            examples[c["target_platform"]] = pkg["combined_text"]

            assert c["version_number"] == 1
            assert 1 <= len(c["title_variations"]) <= 3
            assert 1 <= len(c["hook_variations"]) <= 3
            assert 1 <= len(c["caption_variations"]) <= 3
            assert len(c["description_variations"]) >= 1
            assert len(c["hashtags"]) >= 1

            # Spoken vs editorial hook grounding check
            for hv in c["hook_variations"]:
                if hv["hook_type"] == "spoken":
                    assert hv["is_spoken"] is True and hv["is_ai_generated"] is False
                    assert hv["text"] in full_text
                    assert hv["source_start_time"] >= 0 and hv["source_end_time"] > hv["source_start_time"]
                else:
                    assert hv["is_spoken"] is False and hv["is_ai_generated"] is True
                    assert "not spoken" in hv["label"].lower()

            # Hashtags unique & valid
            assert len({t.lower() for t in pkg["hashtags"]}) == len(pkg["hashtags"])
            assert all(t.startswith("#") and " " not in t for t in pkg["hashtags"])
            assert pkg["validation"]["is_valid"] is True

        # 4. Retrieve & update preferred selection on YouTube Shorts v1
        yt_v1 = next(b for b in v1_data["results"] if b["content"]["target_platform"] == "youtube_shorts")
        yt_v1_id = yt_v1["content"]["content_id"]
        if len(yt_v1["content"]["title_variations"]) > 1:
            alt_title = yt_v1["content"]["title_variations"][1]
            patch_resp = client.patch(
                f"/api/content/{yt_v1_id}/selection",
                json={"title_variation_id": alt_title["variation_id"]},
            )
            assert patch_resp.status_code == 200
            fetched = client.get(f"/api/content/{yt_v1_id}").json()
            assert fetched["content"]["title"] == alt_title["title"]
            assert fetched["packages"][-1]["selected_title"] == alt_title["title"]

        # 5. Generate v2 without overwriting v1
        gen_v2 = client.post(
            f"/api/clips/{clip_id}/content/generate",
            json={"platforms": ["youtube_shorts"], "variation_count": 2, "candidate_category": "educational"},
        )
        assert gen_v2.status_code == 201
        yt_v2_id = gen_v2.json()["results"][0]["content"]["content_id"]
        assert gen_v2.json()["results"][0]["content"]["version_number"] == 2
        assert len(client.get(f"/api/clips/{clip_id}/content?platform=youtube_shorts").json()) == 2

        # 6. Delete v1; verify v2, clip, video, and transcript remain intact
        assert client.delete(f"/api/content/{yt_v1_id}").status_code == 200
        assert get_clip_content_by_id(yt_v1_id) is None
        assert get_clip_content_by_id(yt_v2_id) is not None
        assert get_clip_by_id(clip_id) is not None
        assert get_video_by_id(vid) is not None
        assert get_transcript_with_segments(vid) is not None

        # 7. Verify idempotent init_db() migration
        init_db()
        assert get_clip_content_by_id(yt_v2_id) is not None

        print("  [PASS] test_full_phase6_e2e_content_pipeline")
        for plat, txt in examples.items():
            print(f"\n--- Example ({plat}) ---\n{txt}")


if __name__ == "__main__":
    print("==================================================")
    print("STARTING PHASE 6.7 E2E CONTENT GENERATION AUDIT")
    print("==================================================")
    test_full_phase6_e2e_content_pipeline()
    print("==================================================")
    print("PHASE 6.7 E2E CONTENT GENERATION AUDIT PASSED!")
    print("==================================================")
