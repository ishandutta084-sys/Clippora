"""
Comprehensive unit and persistence tests for Phase 6, Task 6.2:
Title & Hook Generation.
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
    ContentGenerationInput,
    ContentTranscriptNotFoundError,
    HookOriginType,
    HookVariation,
    SQLiteContentRepository,
    TargetPlatform,
    TitleStyle,
    TitleVariation,
    generate_titles_and_hooks_for_clip,
    validate_titles_and_hooks,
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


def seed_clip(
    *,
    with_transcript: bool = True,
    candidate_id: str | None = "cand-1",
    segments: list[dict] | None = None,
) -> tuple[str, str]:
    vid = str(uuid.uuid4())
    cid = str(uuid.uuid4())
    insert_video(vid, "source.mp4", f"{vid}.mp4", 4096, "video/mp4")
    # Insert clip (using empty candidate_id if testing missing candidate)
    create_clip_record(cid, vid, candidate_id or "", 10.0, 28.0, 18.0, status="COMPLETED")
    if with_transcript:
        segs = segments or [
            {"segment_index": 0, "start_time": 10.0, "end_time": 16.0, "text": "Did you know local caching cuts SQLite latency in half?"},
            {"segment_index": 1, "start_time": 16.0, "end_time": 22.0, "text": "Here is how it works step by step in production."},
            {"segment_index": 2, "start_time": 22.0, "end_time": 28.0, "text": "And that simple change keeps CPU usage low."},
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


def test_multiple_title_variations_styles_and_limits():
    """Verify up to 3 grounded title variations, distinct styles, and configurable length limits."""
    with isolated_db():
        _, cid = seed_clip()
        res = generate_titles_and_hooks_for_clip(
            cid,
            target_platform="youtube_shorts",
            candidate_category="educational",
            spoken_hook_text="Did you know local caching cuts SQLite latency in half?",
        )
        assert 1 <= len(res.titles) <= 3
        styles = [t.style for t in res.titles]
        assert len(set(styles)) == len(styles)
        for tv in res.titles:
            assert 0 < len(tv.title) <= settings.content_max_title_length

        # Custom tighter title limit
        with patch.object(settings, "content_max_title_length", 45):
            tight = generate_titles_and_hooks_for_clip(cid, persist=False)
            for tv in tight.titles:
                assert len(tv.title) <= 45

        # Minimal single-sentence clip returns fewer variations rather than forcing all styles
        _, cid_short = seed_clip(segments=[
            {"segment_index": 0, "start_time": 10.0, "end_time": 15.0, "text": "We tested the audio pipeline today."},
        ])
        res_short = generate_titles_and_hooks_for_clip(cid_short, persist=False)
        assert len(res_short.titles) == 1
        assert res_short.titles[0].style == TitleStyle.BOLD_STATEMENT
    print("  [PASS] test_multiple_title_variations_styles_and_limits")


def test_spoken_and_editorial_hooks_strictly_separated():
    """Verify spoken hooks match exact transcript + timestamps, and editorial hooks are labeled."""
    with isolated_db():
        _, cid = seed_clip()
        res = generate_titles_and_hooks_for_clip(cid, candidate_category="educational", persist=False)
        assert 1 <= len(res.hooks) <= 3

        spoken = [h for h in res.hooks if h.hook_type == HookOriginType.SPOKEN]
        editorial = [h for h in res.hooks if h.hook_type == HookOriginType.EDITORIAL]

        assert len(spoken) >= 1
        assert len(editorial) == 1

        for sh in spoken:
            assert sh.is_spoken is True
            assert sh.is_ai_generated is False
            assert sh.label == "Exact transcript excerpt"
            assert sh.source_start_time is not None and sh.source_end_time is not None
            assert sh.source_end_time > sh.source_start_time
            assert sh.text in "Did you know local caching cuts SQLite latency in half? Here is how it works step by step in production. And that simple change keeps CPU usage low."

        eh = editorial[0]
        assert eh.is_spoken is False
        assert eh.is_ai_generated is True
        assert "not spoken" in eh.label.lower()
        assert eh.source_start_time is None and eh.source_end_time is None
    print("  [PASS] test_spoken_and_editorial_hooks_strictly_separated")


def test_validation_rejects_fabricated_spoken_hooks_duplicates_and_clickbait():
    """Verify validation catches fabricated dialogue, duplicates, bad timestamps, and clickbait."""
    ctx = ContentGenerationInput(
        video_id="v1",
        clip_id="c1",
        target_platform=TargetPlatform.TIKTOK,
        clip_start_time=0.0,
        clip_end_time=15.0,
        clip_duration=15.0,
        clip_transcript_text="Local caching improves database read speed.",
        full_transcript_id="tx1",
    )

    # Duplicate titles + unsupported clickbait
    val_bad_title = validate_titles_and_hooks(
        titles=[
            TitleVariation(title="100% guaranteed overnight millionaire secret", style=TitleStyle.CURIOSITY),
            TitleVariation(title="100% guaranteed overnight millionaire secret", style=TitleStyle.BOLD_STATEMENT),
        ],
        hooks=[
            HookVariation(
                text="Fabricated quote never said by speaker",
                hook_type=HookOriginType.SPOKEN,
                is_spoken=True,
                is_ai_generated=False,
                label="Exact transcript excerpt",
                source_start_time=5.0,
                source_end_time=2.0,  # invalid!
            )
        ],
        context=ctx,
    )
    assert val_bad_title.is_valid is False
    assert any("unsupported clickbait" in e.lower() for e in val_bad_title.errors)
    assert any("duplicate title" in e.lower() for e in val_bad_title.errors)
    assert any("not an exact excerpt" in e.lower() for e in val_bad_title.errors)
    assert any("invalid source timestamps" in e.lower() for e in val_bad_title.errors)
    print("  [PASS] test_validation_rejects_fabricated_spoken_hooks_duplicates_and_clickbait")


def test_missing_transcript_missing_candidate_and_determinism():
    """Verify error handling on missing transcript/candidate and deterministic repeatability."""
    with isolated_db():
        _, cid_no_tx = seed_clip(with_transcript=False)
        with assert_raises(ContentTranscriptNotFoundError, "no saved transcript"):
            generate_titles_and_hooks_for_clip(cid_no_tx)

        _, cid_no_cand = seed_clip(with_transcript=True, candidate_id="")
        with assert_raises(ContentGenerationError, "no associated candidate_id"):
            generate_titles_and_hooks_for_clip(cid_no_cand, require_candidate=True)

        # Deterministic repeatability & multi-version persistence
        _, cid = seed_clip()
        r1 = generate_titles_and_hooks_for_clip(cid, target_platform="instagram_reels", candidate_category="educational")
        r2 = generate_titles_and_hooks_for_clip(cid, target_platform="instagram_reels", candidate_category="educational")

        assert r1.titles == r2.titles
        assert r1.hooks == r2.hooks
        assert r1.record is not None and r2.record is not None
        assert r1.record.version_number == 1
        assert r2.record.version_number == 2
        assert r1.record.caption == "" and r1.record.description == "" and r1.record.hashtags == []
        assert len(r1.record.title_variations) == len(r1.titles)
        assert len(r1.record.hook_variations) == len(r1.hooks)

        repo = SQLiteContentRepository()
        assert len(repo.list_content_by_clip_id(cid)) == 2
    print("  [PASS] test_missing_transcript_missing_candidate_and_determinism")


def run_all_title_hook_tests():
    print("==================================================")
    print("STARTING PHASE 6.2 TITLE & HOOK GENERATION TESTS")
    print("==================================================")

    test_multiple_title_variations_styles_and_limits()
    test_spoken_and_editorial_hooks_strictly_separated()
    test_validation_rejects_fabricated_spoken_hooks_duplicates_and_clickbait()
    test_missing_transcript_missing_candidate_and_determinism()

    print("==================================================")
    print("ALL 4 TITLE & HOOK GENERATION TEST GROUPS PASSED!")
    print("==================================================")


if __name__ == "__main__":
    run_all_title_hook_tests()
