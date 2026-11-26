"""
Comprehensive unit and integration tests for Phase 5, Task 5.5:
Subtitle Generation & Synchronization.
Uses Python standard library without requiring pytest.
"""

import math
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
    get_subtitle_by_id,
    get_transcript_with_segments,
    init_db,
    insert_video,
    list_subtitles_by_clip_id,
    save_transcript,
    update_clip_record,
)
from app.services.subtitle_service import (
    EmptyTranscriptError,
    InvalidSegmentTimestampError,
    InvalidSubtitleFormatError,
    NoOverlappingSegmentsError,
    SubtitleClipNotFoundError,
    SubtitleFormat,
    SubtitleGenerationError,
    SubtitleGenerationResult,
    SubtitleTranscriptNotFoundError,
    build_synchronized_cues,
    format_srt_timestamp,
    format_vtt_timestamp,
    generate_subtitles_for_clip,
)


@contextmanager
def isolated_env():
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


def seed_video_clip_and_transcript(
    *,
    clip_start: float = 10.0,
    clip_end: float = 25.0,
    segments: list[dict] | None = None,
    with_transcript: bool = True,
) -> tuple[str, str, str | None]:
    """Seed a video, extracted clip, and optional synthetic transcript in SQLite."""
    video_id = str(uuid.uuid4())
    clip_id = str(uuid.uuid4())
    insert_video(
        video_id=video_id,
        original_filename="source.mp4",
        stored_filename=f"{video_id}.mp4",
        file_size=4096,
        mime_type="video/mp4",
    )
    create_clip_record(
        clip_id=clip_id,
        video_id=video_id,
        candidate_id=f"cand-{clip_id[:8]}",
        start_time=clip_start,
        end_time=clip_end,
        requested_duration=clip_end - clip_start,
        status="COMPLETED",
    )
    update_clip_record(
        clip_id=clip_id,
        status="COMPLETED",
        actual_duration=clip_end - clip_start,
        stored_filename=f"clip_{clip_id[:8]}.mp4",
        file_size=2048,
    )

    transcript_id = None
    if with_transcript:
        segs = segments if segments is not None else [
            {"segment_index": 0, "start_time": 2.0, "end_time": 8.0, "text": "Intro outside clip."},
            {"segment_index": 1, "start_time": 8.0, "end_time": 12.5, "text": "Crossing clip start cleanly."},
            {"segment_index": 2, "start_time": 13.0, "end_time": 17.0, "text": "Fully inside the clip window."},
            {"segment_index": 3, "start_time": 22.0, "end_time": 28.0, "text": "Crossing clip end boundary."},
            {"segment_index": 4, "start_time": 30.0, "end_time": 35.0, "text": "Outro outside clip."},
        ]
        full_text = " ".join(s["text"] for s in segs)
        saved = save_transcript(
            video_id=video_id,
            formatted_transcript={
                "language": "en",
                "language_probability": 0.99,
                "audio_duration": 40.0,
                "processing_duration": 1.2,
                "full_text": full_text,
                "segments": segs,
            },
        )
        transcript_id = saved["id"]

    return video_id, clip_id, transcript_id


# ===========================================================================
# 1. Timestamp Formatting & Synchronization Tests
# ===========================================================================

def test_timestamp_formatting_precision():
    """Verify SRT and WebVTT timestamp formatting including millisecond rollover safety."""
    assert format_srt_timestamp(0.0) == "00:00:00,000"
    assert format_srt_timestamp(65.432) == "00:01:05,432"
    assert format_srt_timestamp(59.9999) == "00:01:00,000"
    assert format_vtt_timestamp(0.0) == "00:00:00.000"
    assert format_vtt_timestamp(3661.25) == "01:01:01.250"
    print("  [PASS] test_timestamp_formatting_precision")


def test_boundary_crossing_and_offset_calculation():
    """Verify segments crossing start/end, fully outside, and clip-relative offsets."""
    segments = [
        {"segment_index": 0, "start_time": 2.0, "end_time": 10.0, "text": "Strictly before clip."},
        {"segment_index": 1, "start_time": 8.0, "end_time": 12.5, "text": "Crosses start."},
        {"segment_index": 2, "start_time": 13.0, "end_time": 16.5, "text": "Inside clip."},
        {"segment_index": 3, "start_time": 22.0, "end_time": 29.0, "text": "Crosses end."},
        {"segment_index": 4, "start_time": 25.0, "end_time": 30.0, "text": "Strictly after clip."},
    ]
    cues = build_synchronized_cues(segments, clip_start=10.0, clip_end=25.0)
    assert len(cues) == 3

    # 8.0..12.5 -> 0.0..2.5
    assert cues[0].start_time == 0.0
    assert cues[0].end_time == 2.5
    assert cues[0].text == "Crosses start."

    # 13.0..16.5 -> 3.0..6.5
    assert cues[1].start_time == 3.0
    assert cues[1].end_time == 6.5
    assert cues[1].text == "Inside clip."

    # 22.0..29.0 -> 12.0..15.0
    assert cues[2].start_time == 12.0
    assert cues[2].end_time == 15.0
    assert cues[2].text == "Crosses end."

    # Verify chronological ordering and strict bounds
    for i, cue in enumerate(cues):
        assert 0.0 <= cue.start_time < cue.end_time <= 15.0
        if i > 0:
            assert cue.start_time >= cues[i - 1].start_time
    print("  [PASS] test_boundary_crossing_and_offset_calculation")


def test_long_text_line_splitting_and_punctuation():
    """Verify long segments wrap cleanly without splitting words and preserve punctuation."""
    long_text = (
        "This is a very long transcript sentence that definitely exceeds thirty-eight "
        "characters per line! And it has a second sentence, with commas, that should stay readable."
    )
    segments = [{"segment_index": 0, "start_time": 0.0, "end_time": 8.0, "text": long_text}]
    cues = build_synchronized_cues(
        segments,
        clip_start=0.0,
        clip_end=8.0,
        max_chars_per_line=38,
        max_lines_per_cue=2,
        max_cue_duration=4.5,
    )
    assert len(cues) >= 2
    for cue in cues:
        assert len(cue.lines) <= 2
        for line in cue.lines:
            assert len(line) <= 38
        assert 0.0 <= cue.start_time < cue.end_time <= 8.0

    # Reconstructed text preserves all words and punctuation without mid-word breaks
    reconstructed = " ".join(" ".join(c.lines) for c in cues)
    assert reconstructed == long_text
    print("  [PASS] test_long_text_line_splitting_and_punctuation")


# ===========================================================================
# 2. SRT, WebVTT, Unicode & Persistence Integration Tests
# ===========================================================================

def test_srt_and_vtt_generation_and_persistence():
    """Generate both SRT and VTT for a clip and verify files, DB rows, and cascade delete."""
    with isolated_env() as tmp_storage:
        video_id, clip_id, transcript_id = seed_video_clip_and_transcript()
        before_transcript = get_transcript_with_segments(video_id)

        res_srt = generate_subtitles_for_clip(clip_id, subtitle_format="srt")
        res_vtt = generate_subtitles_for_clip(clip_id, subtitle_format=SubtitleFormat.VTT)

        assert isinstance(res_srt, SubtitleGenerationResult)
        assert res_srt.status == "COMPLETED"
        assert res_srt.subtitle_format == SubtitleFormat.SRT
        assert res_srt.output_path.parent == (tmp_storage / "subtitles").resolve()
        assert res_srt.output_path.exists()
        assert res_srt.cue_count == 3
        srt_text = res_srt.output_path.read_text(encoding="utf-8")
        assert "00:00:00,000 --> 00:00:02,500" in srt_text
        assert "Crossing clip start cleanly." in srt_text

        assert res_vtt.status == "COMPLETED"
        assert res_vtt.subtitle_format == SubtitleFormat.VTT
        assert res_vtt.output_path.exists()
        assert res_vtt.output_path != res_srt.output_path
        vtt_text = res_vtt.output_path.read_text(encoding="utf-8")
        assert vtt_text.startswith("WEBVTT\n\n")
        assert "00:00:00.000 --> 00:00:02.500" in vtt_text

        # DB persistence & original transcript immutability
        sub_rows = list_subtitles_by_clip_id(clip_id)
        assert len(sub_rows) == 2
        assert get_subtitle_by_id(res_srt.subtitle_id)["cue_count"] == 3
        assert get_transcript_with_segments(video_id) == before_transcript

        # Cascade delete when clip is removed
        assert delete_clip_by_id(clip_id) is True
        assert get_subtitle_by_id(res_srt.subtitle_id) is None
        assert get_subtitle_by_id(res_vtt.subtitle_id) is None
    print("  [PASS] test_srt_and_vtt_generation_and_persistence")


def test_unicode_and_multilingual_subtitles():
    """Verify UTF-8 preservation for multilingual text and emojis."""
    with isolated_env():
        segs = [
            {"segment_index": 0, "start_time": 10.0, "end_time": 13.0, "text": "¡Hola! Café résumé naïve."},
            {"segment_index": 1, "start_time": 13.5, "end_time": 17.0, "text": "日本語テスト Привет мир 🚀"},
        ]
        _, clip_id, _ = seed_video_clip_and_transcript(segments=segs)
        res = generate_subtitles_for_clip(clip_id, subtitle_format="srt")
        content = res.output_path.read_text(encoding="utf-8")
        assert "¡Hola! Café résumé naïve." in content
        assert "日本語テスト Привет мир 🚀" in content
    print("  [PASS] test_unicode_and_multilingual_subtitles")


# ===========================================================================
# 3. Error Handling & Failure Cleanup Tests
# ===========================================================================

def test_missing_clip_transcript_and_empty_cases():
    """Verify SubtitleClipNotFoundError, SubtitleTranscriptNotFoundError, EmptyTranscriptError, NoOverlappingSegmentsError."""
    with isolated_env():
        with assert_raises(SubtitleClipNotFoundError, "not found"):
            generate_subtitles_for_clip("missing-clip")

        _, clip_no_tx, _ = seed_video_clip_and_transcript(with_transcript=False)
        with assert_raises(SubtitleTranscriptNotFoundError, "no transcript"):
            generate_subtitles_for_clip(clip_no_tx)

        _, clip_empty_tx, _ = seed_video_clip_and_transcript(segments=[])
        with assert_raises(EmptyTranscriptError, "no segments"):
            generate_subtitles_for_clip(clip_empty_tx)

        _, clip_no_overlap, _ = seed_video_clip_and_transcript(
            clip_start=50.0,
            clip_end=60.0,
            segments=[{"segment_index": 0, "start_time": 0.0, "end_time": 10.0, "text": "Outside."}],
        )
        with assert_raises(NoOverlappingSegmentsError, "overlap"):
            generate_subtitles_for_clip(clip_no_overlap)
    print("  [PASS] test_missing_clip_transcript_and_empty_cases")


def test_invalid_timestamps_and_format():
    """Verify InvalidSegmentTimestampError and InvalidSubtitleFormatError."""
    with isolated_env():
        _, clip_id, _ = seed_video_clip_and_transcript()
        with assert_raises(InvalidSubtitleFormatError, "unsupported"):
            generate_subtitles_for_clip(clip_id, subtitle_format="ass")

        with assert_raises(InvalidSegmentTimestampError, "invalid"):
            build_synchronized_cues(
                [{"segment_index": 0, "start_time": -1.0, "end_time": 2.0, "text": "Bad"}],
                clip_start=0.0,
                clip_end=5.0,
            )

        with assert_raises(InvalidSegmentTimestampError, "invalid"):
            build_synchronized_cues(
                [{"segment_index": 0, "start_time": 5.0, "end_time": 5.0, "text": "Zero"}],
                clip_start=0.0,
                clip_end=10.0,
            )

        with assert_raises(InvalidSegmentTimestampError, "invalid"):
            build_synchronized_cues(
                [{"segment_index": 0, "start_time": math.nan, "end_time": 5.0, "text": "NaN"}],
                clip_start=0.0,
                clip_end=10.0,
            )
    print("  [PASS] test_invalid_timestamps_and_format")


def test_file_write_failure_cleanup():
    """Verify failed file write marks DB FAILED, cleans up temp files, and leaves transcript intact."""
    with isolated_env() as tmp_storage:
        video_id, clip_id, _ = seed_video_clip_and_transcript()
        before_tx = get_transcript_with_segments(video_id)

        with patch.object(Path, "write_text", side_effect=OSError("Simulated disk full")):
            with assert_raises(SubtitleGenerationError, "failed to write"):
                generate_subtitles_for_clip(clip_id, subtitle_format="srt")

        rows = list_subtitles_by_clip_id(clip_id)
        assert len(rows) == 1
        assert rows[0]["status"] == "FAILED"
        assert "oserror" in (rows[0]["error_message"] or "").lower()
        assert list((tmp_storage / "subtitles").glob("*")) == []
        assert get_transcript_with_segments(video_id) == before_tx
    print("  [PASS] test_file_write_failure_cleanup")


# ===========================================================================
# Runner
# ===========================================================================

def run_all_subtitle_tests():
    print("==================================================")
    print("STARTING SUBTITLE GENERATION TEST SUITE")
    print("==================================================")

    test_timestamp_formatting_precision()
    test_boundary_crossing_and_offset_calculation()
    test_long_text_line_splitting_and_punctuation()

    test_srt_and_vtt_generation_and_persistence()
    test_unicode_and_multilingual_subtitles()

    test_missing_clip_transcript_and_empty_cases()
    test_invalid_timestamps_and_format()
    test_file_write_failure_cleanup()

    print("==================================================")
    print("ALL 8 SUBTITLE GENERATION TESTS PASSED!")
    print("==================================================")


if __name__ == "__main__":
    run_all_subtitle_tests()
