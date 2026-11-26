"""
Comprehensive unit and persistence tests for Phase 6, Task 6.5:
Platform-Specific Content Formatting.
Uses Python standard library without requiring pytest.
"""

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
    init_db,
    insert_video,
    save_transcript,
)
from app.services.content_generation import (
    ContentGenerationError,
    ContentGenerationStatus,
    ContentValidationError,
    GeneratedContentDraft,
    GenerationMethod,
    InvalidPlatformError,
    SQLiteContentRepository,
    TargetPlatform,
    format_content_for_platform,
    generate_captions_and_descriptions_for_clip,
    generate_hashtags_for_clip,
    generate_titles_and_hooks_for_clip,
    get_saved_platform_package,
    list_saved_platform_packages,
    prepare_content_generation_input,
)


@contextmanager
def isolated_db():
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_storage = Path(tmp_dir).resolve()
        with patch.object(settings, "storage_dir", tmp_storage):
            init_db()
            yield tmp_storage


@contextmanager
def assert_raises(expected_exception, match_pattern=None):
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


def seed_full_generated_content() -> tuple[str, str, str]:
    """Seed a clip + transcript + full titles/hooks/captions/descriptions/hashtags record."""
    vid = str(uuid.uuid4())
    cid = str(uuid.uuid4())
    insert_video(vid, "source.mp4", f"{vid}.mp4", 4096, "video/mp4")
    create_clip_record(cid, vid, "cand-1", 10.0, 26.0, 16.0, status="COMPLETED")
    segs = [
        {"segment_index": 0, "start_time": 10.0, "end_time": 18.0, "text": "Local SQLite WAL mode prevents write lock contention during concurrent reads."},
        {"segment_index": 1, "start_time": 18.0, "end_time": 26.0, "text": "Enabling it takes one pragma and keeps local apps responsive."},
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

    th = generate_titles_and_hooks_for_clip(cid, candidate_category="educational", persist=False)
    cd = generate_captions_and_descriptions_for_clip(cid, candidate_category="educational", persist=False)
    ht = generate_hashtags_for_clip(
        cid,
        candidate_category="educational",
        supporting_title=th.titles[0].title,
        persist=False,
    )

    ctx = prepare_content_generation_input(cid, target_platform="youtube_shorts", candidate_category="educational")
    draft = GeneratedContentDraft(
        target_platform=TargetPlatform.YOUTUBE_SHORTS,
        language="en",
        generation_method=GenerationMethod.DETERMINISTIC_TEMPLATE,
        title=th.titles[0].title,
        title_style=th.titles[0].style,
        title_variations=th.titles,
        hook=th.hooks[0].text,
        is_hook_spoken=th.hooks[0].is_spoken,
        hook_type=th.hooks[0].hook_type,
        hook_source_start=th.hooks[0].source_start_time,
        hook_source_end=th.hooks[0].source_end_time,
        hook_variations=th.hooks,
        caption=cd.captions[0].caption,
        caption_style=cd.captions[0].style,
        caption_variations=cd.captions,
        description=cd.descriptions[0].description,
        description_style=cd.descriptions[0].style,
        description_variations=cd.descriptions,
        hashtags=ht.hashtags + ["#sqlite", "#bad tag"],  # include duplicate + invalid for formatter test
        hashtag_items=ht.hashtag_items,
    )
    repo = SQLiteContentRepository()
    rec = repo.save_content(ctx, draft, status=ContentGenerationStatus.COMPLETED)
    return vid, cid, rec.content_id


def test_all_three_platforms_formatting_and_immutability():
    """Format one ClipContentRecord across Instagram Reels, YouTube Shorts, and TikTok."""
    with isolated_db():
        _, cid, content_id = seed_full_generated_content()
        repo = SQLiteContentRepository()
        before_record = repo.get_content_by_id(content_id)

        ig = format_content_for_platform(content_id, "instagram_reels")
        yt = format_content_for_platform(content_id, "youtube_shorts")
        tt = format_content_for_platform(content_id, "tiktok")

        # Platform-specific hashtag caps & deduplication
        assert len(ig.hashtags) <= settings.platform_instagram_max_hashtags
        assert len(yt.hashtags) <= settings.platform_youtube_max_hashtags
        assert len(tt.hashtags) <= settings.platform_tiktok_max_hashtags
        assert "#bad tag" not in ig.hashtags
        assert len({t.lower() for t in ig.hashtags}) == len(ig.hashtags)

        # YouTube starts with title; Instagram & TikTok are caption/hook-first
        assert yt.combined_text.startswith(yt.selected_title)
        assert ig.formatted_caption in ig.combined_text
        assert tt.formatted_caption in tt.combined_text

        # Original generated content record untouched
        assert repo.get_content_by_id(content_id) == before_record

        # Multiple packages persisted per clip
        all_pkgs = list_saved_platform_packages(cid)
        assert len(all_pkgs) == 3

        # Re-formatting same platform creates version 2 without overwriting version 1
        yt_v2 = format_content_for_platform(content_id, "youtube_shorts")
        assert yt_v2.package_version == 2
        assert yt_v2.combined_text == yt.combined_text  # deterministic
        assert get_saved_platform_package(yt.package_id).package_version == 1
        assert len(list_saved_platform_packages(cid, target_platform="youtube_shorts")) == 2
    print("  [PASS] test_all_three_platforms_formatting_and_immutability")


def test_validation_errors_missing_content_and_invalid_platform():
    """Verify length-limit validation errors, missing content, and invalid platform."""
    with isolated_db():
        _, _, content_id = seed_full_generated_content()

        with assert_raises(ContentGenerationError, "not found"):
            format_content_for_platform("missing-content-id", "tiktok")

        with assert_raises(InvalidPlatformError, "unsupported"):
            format_content_for_platform(content_id, "snapchat_spotlight")

        # Title exceeds tight YouTube limit -> ContentValidationError
        with patch.object(settings, "platform_youtube_max_title_length", 15):
            with assert_raises(ContentValidationError, "exceeds youtube shorts max length"):
                format_content_for_platform(content_id, "youtube_shorts", persist=False)

        # Caption exceeds tight TikTok limit -> ContentValidationError
        with patch.object(settings, "platform_tiktok_max_caption_length", 50):
            with assert_raises(ContentValidationError, "exceeds tiktok max length"):
                format_content_for_platform(content_id, "tiktok", persist=False)
    print("  [PASS] test_validation_errors_missing_content_and_invalid_platform")


def run_all_platform_formatting_tests():
    print("==================================================")
    print("STARTING PHASE 6.5 PLATFORM FORMATTING TESTS")
    print("==================================================")

    test_all_three_platforms_formatting_and_immutability()
    test_validation_errors_missing_content_and_invalid_platform()

    print("==================================================")
    print("ALL 2 PLATFORM FORMATTING TEST GROUPS PASSED!")
    print("==================================================")


if __name__ == "__main__":
    run_all_platform_formatting_tests()
