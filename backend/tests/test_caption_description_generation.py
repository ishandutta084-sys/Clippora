"""
Comprehensive unit and persistence tests for Phase 6, Task 6.3:
Caption & Description Generation.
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
    CaptionStyle,
    CaptionVariation,
    ContentClipNotFoundError,
    ContentGenerationError,
    ContentGenerationInput,
    ContentTranscriptNotFoundError,
    DescriptionStyle,
    DescriptionVariation,
    SQLiteContentRepository,
    TargetPlatform,
    generate_caption_variations,
    generate_captions_and_descriptions_for_clip,
    generate_titles_and_hooks_for_clip,
    prepare_content_generation_input,
    validate_captions_and_descriptions,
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


def seed_clip(*, with_transcript: bool = True, candidate_id: str | None = "cand-1") -> tuple[str, str]:
    vid = str(uuid.uuid4())
    cid = str(uuid.uuid4())
    insert_video(vid, "source.mp4", f"{vid}.mp4", 4096, "video/mp4")
    create_clip_record(cid, vid, candidate_id or "", 10.0, 26.0, 16.0, status="COMPLETED")
    if with_transcript:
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
    return vid, cid


def test_all_caption_styles_and_length_limits():
    """Verify all 5 caption styles, max 3 variations per call, and length limits."""
    with isolated_db():
        _, cid = seed_clip()
        ctx = prepare_content_generation_input(cid, target_platform="instagram_reels", candidate_category="educational")

        # Verify each of the 5 supported styles produces valid grounded text
        for st in CaptionStyle:
            caps = generate_caption_variations(ctx, styles=[st])
            assert len(caps) == 1
            assert caps[0].style == st
            assert "#" not in caps[0].caption
            assert caps[0].is_ai_generated is True

        # Default generation produces up to 3 variations
        res = generate_captions_and_descriptions_for_clip(
            cid,
            target_platform="instagram_reels",
            candidate_category="educational",
            avoid_title="Local SQLite WAL mode prevents write lock contention during concurrent reads.",
            persist=False,
        )
        assert 1 <= len(res.captions) <= 3
        assert len({c.style for c in res.captions}) == len(res.captions)

        with patch.object(settings, "content_max_caption_length", 60):
            tight = generate_captions_and_descriptions_for_clip(cid, persist=False)
            for cv in tight.captions:
                assert len(cv.caption) <= 60
    print("  [PASS] test_all_caption_styles_and_length_limits")


def test_standard_and_short_descriptions():
    """Verify standard and short description generation and length limits."""
    with isolated_db():
        _, cid = seed_clip()
        res = generate_captions_and_descriptions_for_clip(
            cid,
            candidate_category="educational",
            include_short_description=True,
            persist=False,
        )
        styles = [d.style for d in res.descriptions]
        assert DescriptionStyle.STANDARD in styles
        assert DescriptionStyle.SHORT in styles

        short_desc = next(d for d in res.descriptions if d.style == DescriptionStyle.SHORT)
        assert len(short_desc.description) <= 160
        for d in res.descriptions:
            assert len(d.description) <= settings.content_max_description_length
            assert d.is_ai_generated is True
    print("  [PASS] test_standard_and_short_descriptions")


def test_validation_rejects_fabricated_quotes_claims_hashtags_and_duplicates():
    """Verify validation catches fabricated quotes, unsupported claims, hashtags, and duplicates."""
    ctx = ContentGenerationInput(
        video_id="v1",
        clip_id="c1",
        target_platform=TargetPlatform.YOUTUBE_SHORTS,
        clip_start_time=0.0,
        clip_end_time=16.0,
        clip_duration=16.0,
        clip_transcript_text="Local SQLite WAL mode improves read concurrency.",
        full_transcript_id="tx1",
    )

    val = validate_captions_and_descriptions(
        captions=[
            CaptionVariation(caption='The speaker said "buy this now" #growth', style=CaptionStyle.ENGAGING_CONVERSATIONAL),
            CaptionVariation(caption='The speaker said "buy this now" #growth', style=CaptionStyle.MINIMAL_DIRECT),
        ],
        descriptions=[
            DescriptionVariation(description="100% guaranteed overnight millionaire results.", style=DescriptionStyle.STANDARD),
        ],
        context=ctx,
    )
    assert val.is_valid is False
    assert any("must not contain hashtags" in e.lower() for e in val.errors)
    assert any("fabricated quote" in e.lower() for e in val.errors)
    assert any("duplicate caption" in e.lower() for e in val.errors)
    assert any("unsupported claim" in e.lower() for e in val.errors)
    print("  [PASS] test_validation_rejects_fabricated_quotes_claims_hashtags_and_duplicates")


def test_missing_inputs_versioning_and_determinism():
    """Verify missing clip/transcript/candidate, deterministic output, and version preservation."""
    with isolated_db():
        with assert_raises(ContentClipNotFoundError, "not found"):
            generate_captions_and_descriptions_for_clip("missing-clip")

        _, cid_no_tx = seed_clip(with_transcript=False)
        with assert_raises(ContentTranscriptNotFoundError, "no saved transcript"):
            generate_captions_and_descriptions_for_clip(cid_no_tx)

        _, cid_no_cand = seed_clip(with_transcript=True, candidate_id="")
        with assert_raises(ContentGenerationError, "no associated candidate_id"):
            generate_captions_and_descriptions_for_clip(cid_no_cand, require_candidate=True)

        # Persist Task 6.2 titles/hooks in v1, then Task 6.3 captions/descriptions in v2 & v3
        _, cid = seed_clip()
        th_res = generate_titles_and_hooks_for_clip(cid, target_platform="tiktok", candidate_category="educational")
        assert th_res.record.version_number == 1

        cd1 = generate_captions_and_descriptions_for_clip(cid, target_platform="tiktok", candidate_category="educational")
        cd2 = generate_captions_and_descriptions_for_clip(cid, target_platform="tiktok", candidate_category="educational")

        assert cd1.captions == cd2.captions
        assert cd1.descriptions == cd2.descriptions
        assert cd1.record.version_number == 2
        assert cd2.record.version_number == 3
        assert cd1.record.hashtags == []

        # Version 1 titles & hooks remain intact
        repo = SQLiteContentRepository()
        versions = repo.list_content_by_clip_id(cid, target_platform=TargetPlatform.TIKTOK)
        assert len(versions) == 3
        assert len(versions[0].title_variations) >= 1
        assert len(versions[0].hook_variations) >= 1
        assert len(versions[1].caption_variations) == len(cd1.captions)
        assert len(versions[1].description_variations) == len(cd1.descriptions)
    print("  [PASS] test_missing_inputs_versioning_and_determinism")


def run_all_caption_description_tests():
    print("==================================================")
    print("STARTING PHASE 6.3 CAPTION & DESCRIPTION TESTS")
    print("==================================================")

    test_all_caption_styles_and_length_limits()
    test_standard_and_short_descriptions()
    test_validation_rejects_fabricated_quotes_claims_hashtags_and_duplicates()
    test_missing_inputs_versioning_and_determinism()

    print("==================================================")
    print("ALL 4 CAPTION & DESCRIPTION TEST GROUPS PASSED!")
    print("==================================================")


if __name__ == "__main__":
    run_all_caption_description_tests()
