"""
Comprehensive unit and persistence tests for Phase 6, Task 6.1:
AI Content Generation Foundation.
Uses Python standard library without requiring pytest.
"""

import sqlite3
import sys
import tempfile
import uuid
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import settings
from app.db.database import (
    create_clip_record,
    delete_clip_by_id,
    delete_video_by_id,
    init_db,
    insert_video,
    save_transcript,
)
from app.services.content_generation import (
    BasicContentValidator,
    ContentClipNotFoundError,
    ContentGenerationStatus,
    ContentTranscriptNotFoundError,
    DeterministicTemplateContentProvider,
    EmptyContentTranscriptError,
    GeneratedContentDraft,
    GenerationMethod,
    InvalidPlatformError,
    SQLiteContentRepository,
    TargetPlatform,
    prepare_content_generation_input,
    resolve_target_platform,
)


@contextmanager
def isolated_db():
    """Temporarily point settings.storage_dir to an isolated directory and init SQLite."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_storage = Path(tmp_dir).resolve()
        with patch.object(settings, "storage_dir", tmp_storage):
            init_db()
            yield tmp_storage


@contextmanager
def assert_raises(expected_exception, match_pattern=None):
    """Assert that the block raises expected_exception."""
    try:
        yield
    except expected_exception as exc:
        if match_pattern and match_pattern.lower() not in str(exc).lower():
            raise AssertionError(f"Expected '{match_pattern}' in '{exc}'")
        return
    except Exception as exc:
        raise AssertionError(
            f"Expected {expected_exception.__name__}, got {type(exc).__name__}: {exc}"
        )
    raise AssertionError(f"Expected {expected_exception.__name__}, but nothing was raised.")


def seed_clip_and_transcript(*, with_transcript: bool = True, clip_start: float = 10.0, clip_end: float = 25.0):
    vid = str(uuid.uuid4())
    cid = str(uuid.uuid4())
    insert_video(vid, "source.mp4", f"{vid}.mp4", 4096, "video/mp4")
    create_clip_record(cid, vid, "cand-1", clip_start, clip_end, clip_end - clip_start, status="COMPLETED")
    if with_transcript:
        save_transcript(
            video_id=vid,
            formatted_transcript={
                "language": "en",
                "language_probability": 0.99,
                "audio_duration": 30.0,
                "processing_duration": 0.4,
                "full_text": "Did you know this workflow saves hours? Here is how it works.",
                "segments": [
                    {"segment_index": 0, "start_time": 10.0, "end_time": 17.0, "text": "Did you know this workflow saves hours?"},
                    {"segment_index": 1, "start_time": 17.0, "end_time": 25.0, "text": "Here is how it works step by step."},
                ],
            },
        )
    return vid, cid


# ===========================================================================
# 1. Configuration & Platform Validation
# ===========================================================================

def test_configuration_defaults():
    """Verify Phase 6.1 configuration defaults."""
    assert settings.content_default_language == "en"
    assert settings.content_supported_platforms == ["instagram_reels", "youtube_shorts", "tiktok"]
    assert settings.content_max_title_length == 100
    assert settings.content_max_caption_length == 2200
    assert settings.content_max_description_length == 5000
    assert settings.content_max_hashtag_count == 10
    assert settings.content_default_generation_method == "deterministic_template"
    print("  [PASS] test_configuration_defaults")


def test_platform_validation():
    """Verify supported platforms resolve cleanly and invalid platforms raise InvalidPlatformError."""
    assert resolve_target_platform("instagram_reels") == TargetPlatform.INSTAGRAM_REELS
    assert resolve_target_platform("youtube_shorts") == TargetPlatform.YOUTUBE_SHORTS
    assert resolve_target_platform("tiktok") == TargetPlatform.TIKTOK

    with assert_raises(InvalidPlatformError, "unsupported"):
        resolve_target_platform("linkedin_video")

    with patch.object(settings, "content_supported_platforms", ["youtube_shorts"]):
        with assert_raises(InvalidPlatformError, "not enabled"):
            resolve_target_platform("tiktok")
    print("  [PASS] test_platform_validation")


# ===========================================================================
# 2. Grounding, Missing Clip/Transcript & Deterministic Provider
# ===========================================================================

def test_missing_clip_and_transcript_errors():
    """Verify ContentClipNotFoundError, ContentTranscriptNotFoundError, EmptyContentTranscriptError."""
    with isolated_db():
        with assert_raises(ContentClipNotFoundError, "not found"):
            prepare_content_generation_input("missing-clip-id")

        _, cid_no_tx = seed_clip_and_transcript(with_transcript=False)
        with assert_raises(ContentTranscriptNotFoundError, "no saved transcript"):
            prepare_content_generation_input(cid_no_tx)

        # Clip interval with no overlapping transcript segments
        vid, cid_outside = seed_clip_and_transcript(with_transcript=True, clip_start=0.0, clip_end=5.0)
        with assert_raises(EmptyContentTranscriptError, "no spoken transcript text"):
            prepare_content_generation_input(cid_outside)
    print("  [PASS] test_missing_clip_and_transcript_errors")


def test_deterministic_provider_and_validator():
    """Verify reproducible output, spoken-hook distinction, and validation rules."""
    with isolated_db():
        _, cid = seed_clip_and_transcript()
        ctx = prepare_content_generation_input(
            cid,
            target_platform="youtube_shorts",
            candidate_category="educational",
            spoken_hook_text="Did you know this workflow saves hours?",
        )

        provider = DeterministicTemplateContentProvider()
        draft1 = provider.generate(ctx)
        draft2 = provider.generate(ctx)

        assert draft1 == draft2
        assert draft1.generation_method == GenerationMethod.DETERMINISTIC_TEMPLATE
        assert draft1.is_hook_spoken is True
        assert draft1.hook == "Did you know this workflow saves hours?"
        assert "#shorts" in draft1.hashtags

        validator = BasicContentValidator()
        assert validator.validate(draft1, ctx).is_valid is True

        # Non-spoken hook when spoken_hook_text is omitted
        ctx_no_hook = prepare_content_generation_input(cid, target_platform="tiktok", candidate_category="educational")
        draft_gen = provider.generate(ctx_no_hook)
        assert draft_gen.is_hook_spoken is False

        # Validator rejects fabricated spoken hook not in transcript
        bad_draft = GeneratedContentDraft(
            target_platform=TargetPlatform.YOUTUBE_SHORTS,
            generation_method=GenerationMethod.DETERMINISTIC_TEMPLATE,
            title="Valid Title",
            hook="Quote that was never spoken in the video",
            is_hook_spoken=True,
            caption="Caption",
            description="Description",
            hashtags=["#shorts"],
        )
        res = validator.validate(bad_draft, ctx)
        assert res.is_valid is False
        assert any("does not appear verbatim" in e for e in res.errors)
    print("  [PASS] test_deterministic_provider_and_validator")


# ===========================================================================
# 3. DB Migration, Versioning & Foreign Key Cascade Tests
# ===========================================================================

def test_db_persistence_versioning_and_foreign_keys():
    """Verify multiple content versions per clip, idempotent init_db, and FK cascades."""
    with isolated_db():
        # Repeated init_db() must be idempotent
        init_db()

        vid, cid = seed_clip_and_transcript()
        repo = SQLiteContentRepository()
        provider = DeterministicTemplateContentProvider()

        ctx_yt = prepare_content_generation_input(cid, target_platform="youtube_shorts")
        d_yt_1 = provider.generate(ctx_yt)
        d_yt_2 = provider.generate(ctx_yt)

        rec1 = repo.save_content(ctx_yt, d_yt_1)
        rec2 = repo.save_content(ctx_yt, d_yt_2)

        assert rec1.content_id != rec2.content_id
        assert rec1.version_number == 1
        assert rec2.version_number == 2
        assert rec1.status == ContentGenerationStatus.COMPLETED

        # Separate platform starts at version 1 without overwriting YouTube versions
        ctx_tt = prepare_content_generation_input(cid, target_platform="tiktok")
        rec_tt = repo.save_content(ctx_tt, provider.generate(ctx_tt))
        assert rec_tt.version_number == 1

        all_for_clip = repo.list_content_by_clip_id(cid)
        assert len(all_for_clip) == 3
        yt_only = repo.list_content_by_clip_id(cid, target_platform=TargetPlatform.YOUTUBE_SHORTS)
        assert len(yt_only) == 2

        # Cascade delete when clip is deleted
        assert delete_clip_by_id(cid) is True
        assert repo.get_content_by_id(rec1.content_id) is None
        assert repo.get_content_by_id(rec2.content_id) is None
        assert repo.get_content_by_id(rec_tt.content_id) is None

        # Foreign key enforcement rejects non-existent clip/video
        conn = sqlite3.connect(settings.db_path)
        conn.execute("PRAGMA foreign_keys = ON;")
        try:
            with assert_raises(sqlite3.IntegrityError):
                conn.execute(
                    """
                    INSERT INTO clip_contents (id, video_id, clip_id, target_platform, generation_method)
                    VALUES ('bad-id', 'no-vid', 'no-clip', 'tiktok', 'deterministic_template');
                    """
                )
        finally:
            conn.close()

        assert delete_video_by_id(vid) is True
    print("  [PASS] test_db_persistence_versioning_and_foreign_keys")


# ===========================================================================
# Runner
# ===========================================================================

def run_all_content_foundation_tests():
    print("==================================================")
    print("STARTING PHASE 6.1 CONTENT GENERATION FOUNDATION TESTS")
    print("==================================================")

    test_configuration_defaults()
    test_platform_validation()
    test_missing_clip_and_transcript_errors()
    test_deterministic_provider_and_validator()
    test_db_persistence_versioning_and_foreign_keys()

    print("==================================================")
    print("ALL 5 CONTENT GENERATION FOUNDATION TESTS PASSED!")
    print("==================================================")


if __name__ == "__main__":
    run_all_content_foundation_tests()
