import math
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
    delete_transcript_by_video_id,
    delete_video_by_id,
    get_transcript_by_video_id,
    get_transcript_segments,
    get_transcript_with_segments,
    get_video_by_id,
    init_db,
    insert_video,
    save_transcript,
)
from app.services.transcript_formatter import (
    TranscriptValidationError,
    format_and_validate_transcript,
)
from app.services.transcription_service import (
    TranscriptMetadata,
    TranscriptSegment,
    TranscriptionResult,
)


@contextmanager
def isolated_db():
    """Temporarily point settings.storage_dir to an isolated temp directory."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_storage = Path(tmp_dir)
        with patch.object(settings, "storage_dir", tmp_storage):
            init_db()
            yield settings.db_path


def _sample_transcription_result() -> TranscriptionResult:
    return TranscriptionResult(
        metadata=TranscriptMetadata(
            detected_language="en",
            language_probability=0.97,
            audio_duration=5.5,
            processing_duration=0.42,
        ),
        segments=[
            TranscriptSegment(
                start=0.0,
                end=2.15,
                text=" Hello, world!",
                avg_logprob=-0.19,
                no_speech_prob=0.01,
            ),
            TranscriptSegment(
                start=2.15,
                end=5.2,
                text=" Welcome to Clippora.",
                avg_logprob=-0.24,
                no_speech_prob=0.03,
            ),
        ],
        has_speech=True,
    )


def test_formatting_and_full_text_generation():
    print("\n--- 1. Testing Transcript Formatting & Full-Text Generation ---")
    raw = _sample_transcription_result()
    formatted = format_and_validate_transcript(raw)

    assert formatted.language == "en"
    assert formatted.language_probability == 0.97
    assert formatted.audio_duration == 5.5
    assert formatted.processing_duration == 0.42
    assert formatted.full_text == "Hello, world! Welcome to Clippora."
    assert len(formatted.segments) == 2
    assert formatted.segments[0].segment_index == 0
    assert formatted.segments[0].text == " Hello, world!"
    assert formatted.segments[0].start_time == 0.0
    assert formatted.segments[0].end_time == 2.15
    assert formatted.segments[1].segment_index == 1
    assert formatted.segments[1].text == " Welcome to Clippora."
    print("  [PASS] Formatting, full_text joining, and verbatim text/timestamps verified")


def test_empty_transcript_formatting():
    print("\n--- 2. Testing Empty Transcript Formatting ---")
    empty_raw = TranscriptionResult(
        metadata=TranscriptMetadata(
            detected_language="en",
            language_probability=0.5,
            audio_duration=3.0,
            processing_duration=0.1,
        ),
        segments=[],
        has_speech=False,
    )
    formatted = format_and_validate_transcript(empty_raw)
    assert formatted.full_text == ""
    assert formatted.segments == []
    print("  [PASS] Empty transcript handled without inventing speech")


def test_invalid_timestamps_and_ordering():
    print("\n--- 3. Testing Invalid Timestamps & Segment Ordering ---")
    bad_cases = [
        # Negative start_time
        [{"start": -0.1, "end": 1.0, "text": "neg"}],
        # end_time == start_time
        [{"start": 1.0, "end": 1.0, "text": "zero len"}],
        # end_time < start_time
        [{"start": 2.0, "end": 1.5, "text": "backwards"}],
        # NaN timestamp
        [{"start": math.nan, "end": 1.0, "text": "nan"}],
        # Out-of-order segments
        [
            {"start": 2.0, "end": 3.0, "text": "second"},
            {"start": 1.0, "end": 1.5, "text": "first"},
        ],
    ]
    for segs in bad_cases:
        payload = {
            "metadata": {
                "detected_language": "en",
                "language_probability": 0.9,
                "audio_duration": 5.0,
                "processing_duration": 0.2,
            },
            "segments": segs,
        }
        try:
            format_and_validate_transcript(payload)
            assert False, f"Expected TranscriptValidationError for {segs}"
        except TranscriptValidationError:
            pass
    print("  [PASS] Invalid timestamps and out-of-order segments rejected")


def test_save_retrieve_and_numeric_types():
    print("\n--- 4. Testing Save, Retrieve & Numeric DB Types ---")
    with isolated_db() as db_path:
        video_id = str(uuid.uuid4())
        insert_video(video_id, "demo.mp4", f"{video_id}.mp4", 1024, "video/mp4")

        formatted = format_and_validate_transcript(_sample_transcription_result())
        saved = save_transcript(video_id, formatted)

        assert saved["video_id"] == video_id
        assert saved["language"] == "en"
        assert saved["full_text"] == "Hello, world! Welcome to Clippora."
        assert isinstance(saved["audio_duration"], float)

        meta = get_transcript_by_video_id(video_id)
        assert meta is not None and meta["id"] == saved["id"]

        segs = get_transcript_segments(saved["id"])
        assert len(segs) == 2
        assert [s["segment_index"] for s in segs] == [0, 1]
        assert isinstance(segs[0]["start_time"], float)
        assert isinstance(segs[0]["end_time"], float)

        full = get_transcript_with_segments(video_id)
        assert full is not None and len(full["segments"]) == 2
        print("  [PASS] Transcript and numeric segments saved and retrieved in order")


def test_retranscription_replaces_previous():
    print("\n--- 5. Testing Re-Transcription Replacement ---")
    with isolated_db() as db_path:
        video_id = str(uuid.uuid4())
        insert_video(video_id, "demo.mp4", f"{video_id}.mp4", 1024, "video/mp4")

        first = format_and_validate_transcript(_sample_transcription_result())
        save_transcript(video_id, first)

        second_raw = TranscriptionResult(
            metadata=TranscriptMetadata("fr", 0.99, 4.0, 0.3),
            segments=[TranscriptSegment(0.5, 3.5, " Bonjour!", -0.1, 0.01)],
            has_speech=True,
        )
        second = format_and_validate_transcript(second_raw)
        save_transcript(video_id, second)

        conn = sqlite3.connect(db_path)
        count = conn.execute("SELECT COUNT(*) FROM transcripts WHERE video_id = ?;", (video_id,)).fetchone()[0]
        conn.close()
        assert count == 1, "Re-transcription must not create duplicate transcript rows"

        loaded = get_transcript_with_segments(video_id)
        assert loaded is not None
        assert loaded["language"] == "fr"
        assert loaded["full_text"] == "Bonjour!"
        assert len(loaded["segments"]) == 1
        assert loaded["segments"][0]["text"] == " Bonjour!"
        print("  [PASS] Re-transcription cleanly replaced previous transcript and segments")


def test_transaction_rollback_and_unknown_video():
    print("\n--- 6. Testing Transaction Rollback & Unknown Video ID ---")
    with isolated_db() as db_path:
        # Unknown video ID
        formatted = format_and_validate_transcript(_sample_transcription_result())
        try:
            save_transcript("non-existent-video-id", formatted)
            assert False, "Expected LookupError for unknown video_id"
        except LookupError:
            pass

        # Transaction rollback when segment insert violates CHECK (end_time > start_time)
        video_id = str(uuid.uuid4())
        insert_video(video_id, "demo.mp4", f"{video_id}.mp4", 1024, "video/mp4")
        bad_payload = {
            "language": "en",
            "language_probability": 0.9,
            "audio_duration": 2.0,
            "processing_duration": 0.1,
            "full_text": "bad",
            "segments": [
                {
                    "segment_index": 0,
                    "start_time": 2.0,
                    "end_time": 1.0,  # Violates CHECK(end_time > start_time)
                    "text": "invalid",
                }
            ],
        }
        try:
            save_transcript(video_id, bad_payload)
            assert False, "Expected sqlite3.IntegrityError"
        except sqlite3.IntegrityError:
            pass

        assert get_transcript_by_video_id(video_id) is None, "Rollback must leave no partial transcript"
        print("  [PASS] Unknown video ID rejected and failed transaction rolled back cleanly")


def test_cascade_deletion():
    print("\n--- 7. Testing Cascade Deletion Behavior ---")
    with isolated_db() as db_path:
        v1 = str(uuid.uuid4())
        v2 = str(uuid.uuid4())
        insert_video(v1, "v1.mp4", f"{v1}.mp4", 100, "video/mp4")
        insert_video(v2, "v2.mp4", f"{v2}.mp4", 100, "video/mp4")

        formatted = format_and_validate_transcript(_sample_transcription_result())
        t1 = save_transcript(v1, formatted)
        t2 = save_transcript(v2, formatted)

        # Delete transcript directly
        assert delete_transcript_by_video_id(v1) is True
        assert get_transcript_by_video_id(v1) is None
        assert get_transcript_segments(t1["id"]) == []

        # Delete parent video -> must cascade to transcript & segments
        assert delete_video_by_id(v2) is True
        assert get_transcript_by_video_id(v2) is None
        assert get_transcript_segments(t2["id"]) == []
        print("  [PASS] Cascade deletion verified for both video and transcript deletion")


def test_phase2_migration_and_repeated_init():
    print("\n--- 8. Testing Phase 2 DB Migration & Repeated Initialization ---")
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_storage = Path(tmp_dir)
        with patch.object(settings, "storage_dir", tmp_storage):
            settings.init_storage()
            # Create a Phase 2-only database with an existing video record
            conn = sqlite3.connect(settings.db_path)
            conn.execute(
                """
                CREATE TABLE videos (
                    id TEXT PRIMARY KEY,
                    original_filename TEXT NOT NULL,
                    stored_filename TEXT NOT NULL,
                    file_size INTEGER NOT NULL,
                    mime_type TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'UPLOADED',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
                """
            )
            legacy_id = str(uuid.uuid4())
            conn.execute(
                "INSERT INTO videos (id, original_filename, stored_filename, file_size, mime_type) VALUES (?, ?, ?, ?, ?);",
                (legacy_id, "legacy.mp4", f"{legacy_id}.mp4", 5000, "video/mp4"),
            )
            conn.commit()
            conn.close()

            # Run init_db() twice to verify idempotency and non-destructive migration
            init_db()
            init_db()

            legacy_video = get_video_by_id(legacy_id)
            assert legacy_video is not None
            assert legacy_video["original_filename"] == "legacy.mp4"

            # Verify we can now save a transcript for the migrated Phase 2 video
            formatted = format_and_validate_transcript(_sample_transcription_result())
            saved = save_transcript(legacy_id, formatted)
            assert saved["video_id"] == legacy_id
            print("  [PASS] Phase 2 DB migrated safely and repeated init_db() is idempotent")


def run_all_tests():
    print("==================================================")
    print("STARTING TRANSCRIPT FORMATTING & PERSISTENCE TESTS")
    print("==================================================")
    test_formatting_and_full_text_generation()
    test_empty_transcript_formatting()
    test_invalid_timestamps_and_ordering()
    test_save_retrieve_and_numeric_types()
    test_retranscription_replaces_previous()
    test_transaction_rollback_and_unknown_video()
    test_cascade_deletion()
    test_phase2_migration_and_repeated_init()
    print("==================================================")
    print("ALL 8 TRANSCRIPT PERSISTENCE TESTS PASSED!")
    print("==================================================")


if __name__ == "__main__":
    run_all_tests()
