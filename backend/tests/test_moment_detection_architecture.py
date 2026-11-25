import math
import sys
import tempfile
import uuid
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

from pydantic import ValidationError

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import settings
from app.db.database import get_transcript_with_segments, init_db, insert_video, save_transcript
from app.services.moment_detection import (
    MomentCandidate,
    MomentCategory,
    build_context_windows_from_segments,
    prepare_transcript_context_windows,
)


@contextmanager
def isolated_db():
    with tempfile.TemporaryDirectory() as tmp_dir:
        with patch.object(settings, "storage_dir", Path(tmp_dir)):
            init_db()
            yield


def test_configuration_defaults():
    print("\n--- 1. Testing Moment Detection Configuration Defaults ---")
    assert settings.moment_min_duration_seconds == 15.0
    assert settings.moment_max_duration_seconds == 30.0
    assert 0.0 <= settings.moment_min_quality_score <= 1.0
    assert settings.moment_max_candidates_per_video >= 1
    assert settings.moment_context_window_seconds > 0.0
    assert settings.moment_context_overlap_segments >= 0
    print("  [PASS] Moment detection configuration defaults verified")


def test_moment_candidate_validation():
    print("\n--- 2. Testing MomentCandidate Timestamps, Duration & Category Validation ---")
    valid = MomentCandidate(
        video_id="vid-1",
        start_time=5.0,
        end_time=25.0,
        duration=20.0,
        transcript_text="Here is a great storytelling moment.",
        category=MomentCategory.STORYTELLING,
        hook_text="Wait until you hear this.",
        engagement_score=0.85,
        quality_score=0.9,
        detection_metadata={"source": "unit_test"},
    )
    assert valid.category == MomentCategory.STORYTELLING
    assert valid.duration == 20.0

    # Invalid timestamps (negative start, end <= start, NaN)
    for bad_kwargs in [
        {"start_time": -1.0, "end_time": 10.0, "duration": 11.0},
        {"start_time": 10.0, "end_time": 10.0, "duration": 0.0},
        {"start_time": 15.0, "end_time": 10.0, "duration": 5.0},
        {"start_time": math.nan, "end_time": 10.0, "duration": 10.0},
        # Duration mismatch
        {"start_time": 0.0, "end_time": 20.0, "duration": 15.0},
        # Invalid category
        {"start_time": 0.0, "end_time": 20.0, "duration": 20.0, "category": "invalid_cat"},
    ]:
        try:
            MomentCandidate(
                video_id="vid-1",
                transcript_text="Valid text.",
                **bad_kwargs,
            )
            assert False, f"Expected ValidationError for {bad_kwargs}"
        except ValidationError:
            pass
    print("  [PASS] Timestamps, duration consistency, and category enum validated")


def test_context_window_preparation_and_immutability():
    print("\n--- 3. Testing Context Window Preparation, Ordering & Empty Transcripts ---")
    with isolated_db():
        # Empty / missing transcript
        assert prepare_transcript_context_windows("missing-vid") == []
        assert build_context_windows_from_segments("v", "t", []) == []

        # Out-of-order segments rejected
        try:
            build_context_windows_from_segments(
                "v",
                "t",
                [
                    {"segment_index": 0, "start_time": 10.0, "end_time": 15.0, "text": "Second."},
                    {"segment_index": 1, "start_time": 2.0, "end_time": 5.0, "text": "First."},
                ],
            )
            assert False, "Expected ValueError for non-chronological segments"
        except ValueError:
            pass

        # Real DB round-trip: save transcript, prepare context windows, verify original untouched
        vid = str(uuid.uuid4())
        insert_video(vid, "talk.mp4", f"{vid}.mp4", 2048, "video/mp4")
        saved = save_transcript(
            vid,
            {
                "language": "en",
                "language_probability": 0.98,
                "audio_duration": 65.0,
                "processing_duration": 1.2,
                "full_text": "Part one. Part two. Part three. Part four.",
                "segments": [
                    {"segment_index": 0, "start_time": 0.0, "end_time": 18.0, "text": " Part one."},
                    {"segment_index": 1, "start_time": 18.0, "end_time": 36.0, "text": " Part two."},
                    {"segment_index": 2, "start_time": 36.0, "end_time": 52.0, "text": " Part three."},
                    {"segment_index": 3, "start_time": 52.0, "end_time": 65.0, "text": " Part four."},
                ],
            },
        )

        windows = prepare_transcript_context_windows(vid, window_seconds=35.0, overlap_segments=1)
        assert len(windows) >= 2
        assert windows[0].start_time == 0.0
        assert windows[0].segments[0].start_time == 0.0
        assert windows[0].segments[0].end_time == 18.0
        assert windows[0].segments[0].text == " Part one."
        assert windows[-1].end_time == 65.0

        # Confirm saved transcript in DB was not modified
        reloaded = get_transcript_with_segments(vid)
        assert reloaded is not None and reloaded["id"] == saved["id"]
        assert len(reloaded["segments"]) == 4
        assert reloaded["segments"][0]["text"] == " Part one."
    print("  [PASS] Context windows, chronological ordering, timestamp preservation, and DB immutability verified")


def run_all_tests():
    print("==================================================")
    print("STARTING MOMENT DETECTION ARCHITECTURE TESTS (4.1)")
    print("==================================================")
    test_configuration_defaults()
    test_moment_candidate_validation()
    test_context_window_preparation_and_immutability()
    print("==================================================")
    print("ALL 3 MOMENT ARCHITECTURE TEST GROUPS PASSED!")
    print("==================================================")


if __name__ == "__main__":
    run_all_tests()
