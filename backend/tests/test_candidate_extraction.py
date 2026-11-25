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
from app.db.database import init_db, insert_video, save_transcript
from app.services.moment_detection import (
    MomentCategory,
    TranscriptCandidateExtractor,
    extract_candidates_from_segments,
    extract_candidates_from_video,
    prepare_transcript_context_windows,
)


@contextmanager
def isolated_db():
    with tempfile.TemporaryDirectory() as tmp_dir:
        with patch.object(settings, "storage_dir", Path(tmp_dir)):
            init_db()
            yield


def test_multiple_candidates_timestamps_and_no_fabrication():
    print("\n--- 1. Testing Multiple Candidates, Timestamps, Text & No Fabricated Fields ---")
    segments = [
        {"segment_index": 0, "start_time": 0.0, "end_time": 9.0, "text": " First thought starts here"},
        {"segment_index": 1, "start_time": 9.0, "end_time": 18.5, "text": " and finishes cleanly."},
        {"segment_index": 2, "start_time": 18.5, "end_time": 26.0, "text": " Trailing fragment"},
        {"segment_index": 3, "start_time": 26.0, "end_time": 34.0, "text": " Second clip starts here."},
        {"segment_index": 4, "start_time": 34.0, "end_time": 45.0, "text": " And continues with more detail!"},
        {"segment_index": 5, "start_time": 45.0, "end_time": 53.0, "text": " Final wrap up."},
    ]
    candidates = extract_candidates_from_segments("vid-multi", segments)
    assert len(candidates) >= 2, f"Expected >= 2 candidates, got {len(candidates)}"

    for idx, cand in enumerate(candidates):
        assert settings.moment_min_duration_seconds <= cand.duration <= settings.moment_max_duration_seconds
        assert cand.category == MomentCategory.UNKNOWN
        assert cand.hook_text is None
        assert cand.engagement_score is None
        assert cand.quality_score is None
        assert cand.candidate_id
        assert cand.created_at is not None
        assert cand.detection_metadata["extraction_method"] == "deterministic_transcript_window"
        if idx > 0:
            assert cand.start_time >= candidates[idx - 1].start_time

    # Sentence-boundary preference: for start 0.0, 0.0..18.5 (18.5s, ends with '.')
    # should be preferred over 0.0..26.0 (26.0s, no sentence ending)
    assert candidates[0].start_time == 0.0
    assert candidates[0].end_time == 18.5
    assert candidates[0].transcript_text == "First thought starts here and finishes cleanly."
    print("  [PASS] Multiple candidates, sentence preference, exact timestamps, and no fabrication verified")


def test_empty_and_short_transcripts():
    print("\n--- 2. Testing Empty & Too-Short Transcripts ---")
    assert extract_candidates_from_segments("vid-empty", []) == []

    short_segments = [
        {"segment_index": 0, "start_time": 0.0, "end_time": 6.0, "text": " Too short."},
        {"segment_index": 1, "start_time": 6.0, "end_time": 12.0, "text": " Still under 15s."},
    ]
    assert extract_candidates_from_segments("vid-short", short_segments) == []
    print("  [PASS] Empty and short transcripts return [] gracefully")


def test_invalid_timestamps_ordering_and_duplicates():
    print("\n--- 3. Testing Invalid Timestamps, Out-of-Order & Duplicate Segments ---")
    # Reversed / invalid timestamps
    for bad in [
        [{"segment_index": 0, "start_time": -1.0, "end_time": 16.0, "text": "Neg."}],
        [{"segment_index": 0, "start_time": 20.0, "end_time": 10.0, "text": "Rev."}],
    ]:
        try:
            extract_candidates_from_segments("vid-bad", bad)
            assert False, f"Expected error for {bad}"
        except (ValueError, ValidationError):
            pass

    # Out-of-order segments
    try:
        extract_candidates_from_segments(
            "vid-order",
            [
                {"segment_index": 0, "start_time": 10.0, "end_time": 20.0, "text": "Later."},
                {"segment_index": 1, "start_time": 0.0, "end_time": 8.0, "text": "Earlier."},
            ],
        )
        assert False, "Expected ValueError for out-of-order segments"
    except ValueError:
        pass

    # Duplicate segments deduplicated cleanly
    dup_segments = [
        {"segment_index": 0, "start_time": 0.0, "end_time": 16.0, "text": " Same segment."},
        {"segment_index": 1, "start_time": 0.0, "end_time": 16.0, "text": " Same segment."},
    ]
    cands = extract_candidates_from_segments("vid-dup", dup_segments)
    assert len(cands) == 1
    assert cands[0].transcript_text == "Same segment."
    print("  [PASS] Invalid timestamps, out-of-order rejection, and deduplication verified")


def test_db_integration_and_context_window_extractor():
    print("\n--- 4. Testing DB Integration, Missing Video/Transcript & Context Window Extractor ---")
    with isolated_db():
        # Missing video
        try:
            extract_candidates_from_video("missing-video-id")
            assert False, "Expected LookupError for missing video"
        except LookupError:
            pass

        # Video without transcript
        vid = str(uuid.uuid4())
        insert_video(vid, "sample.mp4", f"{vid}.mp4", 1024, "video/mp4")
        try:
            extract_candidates_from_video(vid)
            assert False, "Expected LookupError for missing transcript"
        except LookupError:
            pass

        # Save transcript and extract via both DB helper and TranscriptCandidateExtractor
        save_transcript(
            vid,
            {
                "language": "en",
                "language_probability": 0.99,
                "audio_duration": 40.0,
                "processing_duration": 0.5,
                "full_text": "Part A. Part B. Part C.",
                "segments": [
                    {"segment_index": 0, "start_time": 0.0, "end_time": 16.5, "text": " Part A."},
                    {"segment_index": 1, "start_time": 16.5, "end_time": 34.0, "text": " Part B."},
                    {"segment_index": 2, "start_time": 34.0, "end_time": 40.0, "text": " Part C."},
                ],
            },
        )

        cands_db = extract_candidates_from_video(vid)
        assert len(cands_db) == 2
        assert cands_db[0].video_id == vid
        assert cands_db[0].start_time == 0.0 and cands_db[0].end_time == 16.5
        assert cands_db[1].start_time == 16.5 and cands_db[1].end_time == 40.0

        windows = prepare_transcript_context_windows(vid, window_seconds=20.0, overlap_segments=1)
        extractor = TranscriptCandidateExtractor()
        cands_win = extractor.extract_candidates(windows)
        assert len(cands_win) == 2
        assert [(c.start_time, c.end_time) for c in cands_win] == [(0.0, 16.5), (16.5, 40.0)]
    print("  [PASS] DB extraction, missing lookups, and TranscriptCandidateExtractor verified")


def run_all_tests():
    print("==================================================")
    print("STARTING CANDIDATE EXTRACTION TESTS (TASK 4.2)")
    print("==================================================")
    test_multiple_candidates_timestamps_and_no_fabrication()
    test_empty_and_short_transcripts()
    test_invalid_timestamps_ordering_and_duplicates()
    test_db_integration_and_context_window_extractor()
    print("==================================================")
    print("ALL 4 CANDIDATE EXTRACTION TEST GROUPS PASSED!")
    print("==================================================")


if __name__ == "__main__":
    run_all_tests()
