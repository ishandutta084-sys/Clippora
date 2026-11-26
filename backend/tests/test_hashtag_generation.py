"""
Comprehensive unit and persistence tests for Phase 6, Task 6.4:
Hashtag Generation Engine.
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
    ContentTranscriptNotFoundError,
    HashtagGroup,
    HashtagItem,
    SQLiteContentRepository,
    TargetPlatform,
    extract_grounded_keywords,
    generate_hashtags_for_clip,
    normalize_hashtag,
    validate_hashtags,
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


def seed_clip(*, with_transcript: bool = True, text: str | None = None) -> tuple[str, str]:
    vid = str(uuid.uuid4())
    cid = str(uuid.uuid4())
    insert_video(vid, "source.mp4", f"{vid}.mp4", 4096, "video/mp4")
    create_clip_record(cid, vid, "cand-1", 10.0, 26.0, 16.0, status="COMPLETED")
    if with_transcript:
        spoken = text or (
            "Local caching with SQLite database indexes cuts query latency. "
            "Faster Python lookups keep backend rendering responsive."
        )
        save_transcript(
            video_id=vid,
            formatted_transcript={
                "language": "en",
                "language_probability": 0.99,
                "audio_duration": 30.0,
                "processing_duration": 0.4,
                "full_text": spoken,
                "segments": [
                    {"segment_index": 0, "start_time": 10.0, "end_time": 26.0, "text": spoken},
                ],
            },
        )
    return vid, cid


def test_keyword_extraction_normalization_and_stopwords():
    """Verify stopword removal, generic tag prevention, phrase conversion, and normalization."""
    phrases, unigrams = extract_grounded_keywords(
        "The viral thing about local caching and SQLite indexes is really great for Python!",
        supporting_text="Database performance guide",
    )
    assert "local caching" in phrases
    assert "sqlite" in unigrams
    # Stopwords and spammy/generic words excluded
    for banned in ("the", "about", "viral", "thing", "really", "great", "for"):
        assert banned not in unigrams

    assert normalize_hashtag("local caching") == "#LocalCaching"
    assert normalize_hashtag("fast-api! v2") == "#FastApiV2"
    assert normalize_hashtag("12345") is None
    assert normalize_hashtag("hi") is None
    assert normalize_hashtag("fyp") is None
    print("  [PASS] test_keyword_extraction_normalization_and_stopwords")


def test_grouped_hashtags_limits_and_uniqueness():
    """Verify topic/niche/general grouping, max limit, and case-insensitive uniqueness."""
    with isolated_db():
        _, cid = seed_clip()
        res = generate_hashtags_for_clip(
            cid,
            target_platform="youtube_shorts",
            candidate_category="educational",
            supporting_title="Local Caching Explained",
            persist=False,
        )
        assert 1 <= len(res.hashtags) <= settings.content_max_hashtag_count
        assert len({t.lower() for t in res.hashtags}) == len(res.hashtags)
        groups = {it.group for it in res.hashtag_items}
        assert HashtagGroup.TOPIC in groups
        assert HashtagGroup.NICHE_CATEGORY in groups

        for tag in res.hashtags:
            assert tag.startswith("#") and " " not in tag

        # Tight max limit
        res_tight = generate_hashtags_for_clip(cid, max_count=4, persist=False)
        assert len(res_tight.hashtags) <= 4
    print("  [PASS] test_grouped_hashtags_limits_and_uniqueness")


def test_insufficient_keywords_and_validation_rules():
    """Verify insufficient keywords return fewer/0 tags without inventing spam, and validation catches dupes."""
    with isolated_db():
        _, cid_sparse = seed_clip(text="And so really that is just the thing today.")
        res_sparse = generate_hashtags_for_clip(cid_sparse, candidate_category="unknown", persist=False)
        assert len(res_sparse.hashtags) == 0
        assert res_sparse.validation.is_valid is True
        assert any("insufficient meaningful keywords" in w.lower() for w in res_sparse.validation.warnings)

        # Case-insensitive duplicate rejected by validator
        bad_items = [
            HashtagItem(tag="#Sqlite", group=HashtagGroup.TOPIC, source_term="sqlite"),
            HashtagItem(tag="#sqlite", group=HashtagGroup.TOPIC, source_term="sqlite"),
        ]
        val = validate_hashtags(bad_items)
        assert val.is_valid is False
        assert any("duplicate" in e.lower() for e in val.errors)
    print("  [PASS] test_insufficient_keywords_and_validation_rules")


def test_missing_transcript_determinism_and_versioning():
    """Verify missing transcript error, deterministic output, and multi-version persistence."""
    with isolated_db():
        _, cid_no_tx = seed_clip(with_transcript=False)
        with assert_raises(ContentTranscriptNotFoundError, "no saved transcript"):
            generate_hashtags_for_clip(cid_no_tx)

        _, cid = seed_clip()
        r1 = generate_hashtags_for_clip(cid, target_platform="tiktok", candidate_category="educational")
        r2 = generate_hashtags_for_clip(cid, target_platform="tiktok", candidate_category="educational")

        assert r1.hashtags == r2.hashtags
        assert r1.hashtag_items == r2.hashtag_items
        assert r1.record.version_number == 1
        assert r2.record.version_number == 2

        repo = SQLiteContentRepository()
        versions = repo.list_content_by_clip_id(cid, target_platform=TargetPlatform.TIKTOK)
        assert len(versions) == 2
        assert versions[0].hashtags == r1.hashtags
        assert len(versions[0].hashtag_items) == len(r1.hashtag_items)
    print("  [PASS] test_missing_transcript_determinism_and_versioning")


def run_all_hashtag_tests():
    print("==================================================")
    print("STARTING PHASE 6.4 HASHTAG GENERATION TESTS")
    print("==================================================")

    test_keyword_extraction_normalization_and_stopwords()
    test_grouped_hashtags_limits_and_uniqueness()
    test_insufficient_keywords_and_validation_rules()
    test_missing_transcript_determinism_and_versioning()

    print("==================================================")
    print("ALL 4 HASHTAG GENERATION TEST GROUPS PASSED!")
    print("==================================================")


if __name__ == "__main__":
    run_all_hashtag_tests()
