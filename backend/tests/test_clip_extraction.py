"""
Comprehensive unit and integration tests for Phase 5, Task 5.2:
Timestamp-Based Clip Extraction.
Uses Python standard library without requiring pytest.
"""

import hashlib
import json
import math
import shutil
import subprocess
import sys
import tempfile
import uuid
from collections import namedtuple
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import settings
from app.db.database import (
    delete_video_by_id,
    get_clip_by_id,
    init_db,
    insert_video,
    list_clips_by_video_id,
)
from app.services.clip_extraction_service import (
    ClipExtractionError,
    ClipExtractionResult,
    ClipValidationError,
    CorruptSourceVideoError,
    InsufficientDiskSpaceError,
    InvalidTimestampError,
    SourceFileNotFoundError,
    SourceVideoNotFoundError,
    extract_clip,
    extract_clip_for_candidate,
    validate_extracted_clip,
)
from app.services.moment_detection.models import MomentCandidate
from app.services.rendering_service import (
    FFmpegNotFoundError,
    FFprobeNotFoundError,
    RenderingTimeoutError,
    resolve_ffmpeg_path,
    resolve_ffprobe_path,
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
    """Assert that the block raises expected_exception (optionally matching substring)."""
    try:
        yield
    except expected_exception as exc:
        if match_pattern and match_pattern.lower() not in str(exc).lower():
            raise AssertionError(
                f"Expected '{match_pattern}' in exception '{exc}'"
            )
        return
    except Exception as exc:
        raise AssertionError(
            f"Expected {expected_exception.__name__}, got {type(exc).__name__}: {exc}"
        )
    raise AssertionError(f"Expected {expected_exception.__name__}, but nothing was raised.")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()


def generate_synthetic_mp4(
    dest: Path,
    duration: float = 10.0,
    with_audio: bool = True,
) -> Path:
    """Generate a synthetic MP4 file in dest using local FFmpeg."""
    ffmpeg_bin = resolve_ffmpeg_path()
    assert ffmpeg_bin is not None, "FFmpeg must be available for integration fixtures"

    dest.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        str(ffmpeg_bin),
        "-y",
        "-f", "lavfi",
        "-i", f"testsrc=size=320x240:rate=25:duration={duration}",
    ]
    if with_audio:
        cmd.extend([
            "-f", "lavfi",
            "-i", f"sine=frequency=440:sample_rate=44100:duration={duration}",
            "-c:a", "aac",
            "-shortest",
        ])
    else:
        cmd.append("-an")

    cmd.extend([
        "-c:v", "libx264",
        "-pix_fmt", "yuv420p",
        "-preset", "ultrafast",
        str(dest),
    ])
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=30.0, shell=False)
    assert res.returncode == 0, f"Failed to create synthetic MP4: {res.stderr}"
    return dest


def register_video_in_db(video_path: Path, video_id: str | None = None) -> str:
    vid = video_id or str(uuid.uuid4())
    insert_video(
        video_id=vid,
        original_filename=video_path.name,
        stored_filename=video_path.name,
        file_size=video_path.stat().st_size,
        mime_type="video/mp4",
    )
    return vid


def probe_streams(path: Path) -> dict:
    ffprobe_bin = resolve_ffprobe_path()
    assert ffprobe_bin is not None
    res = subprocess.run(
        [str(ffprobe_bin), "-v", "quiet", "-print_format", "json", "-show_format", "-show_streams", str(path)],
        capture_output=True,
        text=True,
        timeout=15.0,
        shell=False,
    )
    assert res.returncode == 0
    return json.loads(res.stdout)


# ===========================================================================
# 1. Real Extraction, A/V Sync, Multi-Clip & Immutability Tests
# ===========================================================================

def test_successful_clip_extraction_and_av_sync():
    """Extract a clip from a 10s synthetic video+audio source and verify A/V sync & DB persistence."""
    with isolated_env():
        src_path = settings.videos_dir / "source_av.mp4"
        generate_synthetic_mp4(src_path, duration=10.0, with_audio=True)
        src_hash_before = sha256_file(src_path)
        video_id = register_video_in_db(src_path)
        cand_id = str(uuid.uuid4())

        result = extract_clip(
            video_id=video_id,
            candidate_id=cand_id,
            start_time=2.0,
            end_time=5.5,
        )

        assert isinstance(result, ClipExtractionResult)
        assert result.status == "COMPLETED"
        assert result.video_id == video_id
        assert result.candidate_id == cand_id
        assert result.start_time == 2.0
        assert result.end_time == 5.5
        assert result.requested_duration == 3.5
        assert abs(result.actual_duration - 3.5) <= settings.clip_extraction_duration_tolerance_seconds
        assert result.has_audio is True
        assert result.output_path.exists()
        assert result.output_path.parent == settings.rendered_dir.resolve()
        assert result.file_size > 0

        # Verify source video untouched
        assert sha256_file(src_path) == src_hash_before

        # Verify A/V stream durations via FFprobe
        probe = probe_streams(result.output_path)
        v_stream = next(s for s in probe["streams"] if s["codec_type"] == "video")
        a_stream = next(s for s in probe["streams"] if s["codec_type"] == "audio")
        v_dur = float(v_stream["duration"])
        a_dur = float(a_stream["duration"])
        assert abs(v_dur - a_dur) <= 0.25, f"A/V drift too large: video={v_dur}, audio={a_dur}"

        # Verify SQLite persistence
        db_row = get_clip_by_id(result.clip_id)
        assert db_row is not None
        assert db_row["status"] == "COMPLETED"
        assert db_row["stored_filename"] == result.stored_filename
        assert db_row["file_size"] == result.file_size
        assert db_row["error_message"] is None
    print("  [PASS] test_successful_clip_extraction_and_av_sync")


def test_multiple_separate_clips_from_one_video():
    """Extract two separate clips from the same source video without collisions."""
    with isolated_env():
        src_path = settings.videos_dir / "multi_src.mp4"
        generate_synthetic_mp4(src_path, duration=10.0, with_audio=True)
        video_id = register_video_in_db(src_path)

        clip1 = extract_clip(video_id, "cand-1", 0.5, 3.5)
        clip2 = extract_clip(video_id, "cand-2", 5.0, 8.5)

        assert clip1.clip_id != clip2.clip_id
        assert clip1.output_path != clip2.output_path
        assert clip1.output_path.exists() and clip2.output_path.exists()

        rows = list_clips_by_video_id(video_id)
        assert len(rows) == 2
        assert [r["candidate_id"] for r in rows] == ["cand-1", "cand-2"]

        # Verify cascade deletion when video is deleted
        assert delete_video_by_id(video_id) is True
        assert get_clip_by_id(clip1.clip_id) is None
        assert get_clip_by_id(clip2.clip_id) is None
    print("  [PASS] test_multiple_separate_clips_from_one_video")


def test_extract_clip_without_audio_stream():
    """Extract a clip from a video-only source and confirm no audio stream is required or created."""
    with isolated_env():
        src_path = settings.videos_dir / "silent_src.mp4"
        generate_synthetic_mp4(src_path, duration=8.0, with_audio=False)
        video_id = register_video_in_db(src_path)

        result = extract_clip(video_id, "cand-silent", 1.0, 4.5)
        assert result.status == "COMPLETED"
        assert result.has_audio is False
        assert abs(result.actual_duration - 3.5) <= settings.clip_extraction_duration_tolerance_seconds

        probe = probe_streams(result.output_path)
        assert not any(s["codec_type"] == "audio" for s in probe["streams"])
    print("  [PASS] test_extract_clip_without_audio_stream")


def test_extract_clip_for_candidate_model():
    """Verify convenience wrapper accepting a Phase 4 MomentCandidate."""
    with isolated_env():
        src_path = settings.videos_dir / "cand_src.mp4"
        generate_synthetic_mp4(src_path, duration=20.0, with_audio=True)
        video_id = register_video_in_db(src_path)

        candidate = MomentCandidate(
            candidate_id="cand-phase4-1",
            video_id=video_id,
            start_time=2.0,
            end_time=17.0,
            duration=15.0,
            transcript_text="This is a valid fifteen second moment candidate.",
        )
        result = extract_clip_for_candidate(candidate)
        assert result.status == "COMPLETED"
        assert result.candidate_id == "cand-phase4-1"
        assert abs(result.actual_duration - 15.0) <= settings.clip_extraction_duration_tolerance_seconds
    print("  [PASS] test_extract_clip_for_candidate_model")


# ===========================================================================
# 2. Validation & Error Handling Tests
# ===========================================================================

def test_invalid_timestamps_and_candidate_rejected():
    """Verify rejection of negative, inverted, NaN, out-of-bounds timestamps & blank candidate ID."""
    with isolated_env():
        src_path = settings.videos_dir / "ts_src.mp4"
        generate_synthetic_mp4(src_path, duration=6.0, with_audio=False)
        video_id = register_video_in_db(src_path)

        with assert_raises(ClipExtractionError, "Candidate ID"):
            extract_clip(video_id, "   ", 1.0, 3.0)

        with assert_raises(InvalidTimestampError, "negative"):
            extract_clip(video_id, "c1", -1.0, 3.0)

        with assert_raises(InvalidTimestampError, "greater than start"):
            extract_clip(video_id, "c2", 3.0, 3.0)

        with assert_raises(InvalidTimestampError, "greater than start"):
            extract_clip(video_id, "c3", 4.0, 2.0)

        with assert_raises(InvalidTimestampError, "finite"):
            extract_clip(video_id, "c4", math.nan, 2.0)

        with assert_raises(InvalidTimestampError, "exceeds video duration"):
            extract_clip(video_id, "c5", 1.0, 9.5)

        with assert_raises(InvalidTimestampError, "meets or exceeds"):
            extract_clip(video_id, "c6", 7.0, 8.0)

        # None of these pre-validation failures should leave partial clips
        assert len(list(settings.rendered_dir.glob("*"))) == 0
    print("  [PASS] test_invalid_timestamps_and_candidate_rejected")


def test_missing_source_video_and_missing_file():
    """Verify SourceVideoNotFoundError and SourceFileNotFoundError."""
    with isolated_env():
        with assert_raises(SourceVideoNotFoundError, "not found"):
            extract_clip("non-existent-video", "c1", 0.0, 2.0)

        ghost_vid = register_video_in_db(
            # Create temporarily just to register size, then remove
            generate_synthetic_mp4(settings.videos_dir / "ghost.mp4", duration=3.0, with_audio=False)
        )
        (settings.videos_dir / "ghost.mp4").unlink()

        with assert_raises(SourceFileNotFoundError, "missing from disk"):
            extract_clip(ghost_vid, "c2", 0.0, 2.0)
    print("  [PASS] test_missing_source_video_and_missing_file")


def test_corrupt_source_video_rejected():
    """Verify CorruptSourceVideoError on invalid/corrupt MP4 bytes."""
    with isolated_env():
        corrupt_path = settings.videos_dir / "corrupt.mp4"
        corrupt_path.write_bytes(b"not a real mp4 file at all" * 20)
        video_id = register_video_in_db(corrupt_path)

        with assert_raises(CorruptSourceVideoError, "unable to inspect"):
            extract_clip(video_id, "c-corrupt", 0.0, 2.0)
    print("  [PASS] test_corrupt_source_video_rejected")


def test_missing_ffmpeg_and_ffprobe():
    """Verify FFmpegNotFoundError and FFprobeNotFoundError."""
    with isolated_env():
        src_path = settings.videos_dir / "bin_src.mp4"
        generate_synthetic_mp4(src_path, duration=4.0, with_audio=False)
        video_id = register_video_in_db(src_path)

        with patch("app.services.clip_extraction_service.is_ffmpeg_available", return_value=False):
            with assert_raises(FFmpegNotFoundError, "ffmpeg"):
                extract_clip(video_id, "c1", 0.0, 2.0)

        with patch("app.services.clip_extraction_service.is_ffprobe_available", return_value=False):
            with assert_raises(FFprobeNotFoundError, "ffprobe"):
                extract_clip(video_id, "c2", 0.0, 2.0)
    print("  [PASS] test_missing_ffmpeg_and_ffprobe")


def test_ffmpeg_timeout_cleans_up_and_marks_failed():
    """Verify RenderingTimeoutError marks DB record FAILED and cleans up artifacts."""
    with isolated_env():
        src_path = settings.videos_dir / "timeout_src.mp4"
        generate_synthetic_mp4(src_path, duration=5.0, with_audio=False)
        video_id = register_video_in_db(src_path)

        with patch(
            "app.services.clip_extraction_service.execute_ffmpeg_command",
            side_effect=RenderingTimeoutError("FFmpeg rendering operation exceeded timeout of 1.0s."),
        ):
            with assert_raises(RenderingTimeoutError, "exceeded timeout"):
                extract_clip(video_id, "cand-timeout", 0.0, 2.0, timeout=1.0)

        rows = list_clips_by_video_id(video_id)
        assert len(rows) == 1
        assert rows[0]["status"] == "FAILED"
        assert "timeout" in (rows[0]["error_message"] or "").lower()
        assert len(list(settings.rendered_dir.glob("*"))) == 0
    print("  [PASS] test_ffmpeg_timeout_cleans_up_and_marks_failed")


def test_insufficient_disk_space_rejected():
    """Verify InsufficientDiskSpaceError when free space is below configured threshold."""
    with isolated_env():
        src_path = settings.videos_dir / "disk_src.mp4"
        generate_synthetic_mp4(src_path, duration=5.0, with_audio=False)
        video_id = register_video_in_db(src_path)

        DiskUsage = namedtuple("DiskUsage", ["total", "used", "free"])
        with patch("shutil.disk_usage", return_value=DiskUsage(total=1000, used=999, free=1024)):
            with assert_raises(InsufficientDiskSpaceError, "insufficient disk space"):
                extract_clip(video_id, "cand-disk", 0.0, 2.0)
    print("  [PASS] test_insufficient_disk_space_rejected")


def test_output_validation_failure_cleans_up_and_marks_failed():
    """Verify that failing post-render FFprobe validation removes the output and marks DB FAILED."""
    with isolated_env():
        src_path = settings.videos_dir / "val_src.mp4"
        generate_synthetic_mp4(src_path, duration=6.0, with_audio=True)
        video_id = register_video_in_db(src_path)

        # Force validation failure by simulating a clip with wrong duration (0.2s vs 4.0s requested)
        bad_meta = {
            "duration_seconds": 0.2,
            "width": 320,
            "height": 240,
            "video_codec": "h264",
            "audio_codec": "aac",
            "format_name": "mov,mp4,m4a,3gp,3g2,mj2",
        }
        with patch("app.services.clip_extraction_service.extract_video_metadata") as mock_probe:
            # First call probes source video (succeeds); second call probes output clip (bad duration)
            mock_probe.side_effect = [
                (True, {**bad_meta, "duration_seconds": 6.0}, None),
                (True, bad_meta, None),
            ]
            with assert_raises(ClipValidationError, "deviates from requested"):
                extract_clip(video_id, "cand-bad-dur", 1.0, 5.0)

        rows = list_clips_by_video_id(video_id)
        assert len(rows) == 1
        assert rows[0]["status"] == "FAILED"
        assert "deviates" in (rows[0]["error_message"] or "").lower()
        # Incomplete rendered clip must be deleted
        assert len(list(settings.rendered_dir.glob("*.mp4"))) == 0
    print("  [PASS] test_output_validation_failure_cleans_up_and_marks_failed")


def test_validate_extracted_clip_edge_cases():
    """Verify validate_extracted_clip rejects empty files, missing audio, and invalid containers."""
    with isolated_env():
        empty_clip = settings.rendered_dir / "empty.mp4"
        empty_clip.write_bytes(b"")
        with assert_raises(ClipValidationError, "empty"):
            validate_extracted_clip(empty_clip, requested_duration=3.0, expect_audio=False)

        non_empty = settings.rendered_dir / "bad_container.mp4"
        non_empty.write_bytes(b"12345")
        with patch(
            "app.services.clip_extraction_service.extract_video_metadata",
            return_value=(True, {"format_name": "avi", "video_codec": "h264", "width": 320, "height": 240, "duration_seconds": 3.0}, None),
        ):
            with assert_raises(ClipValidationError, "not valid mp4"):
                validate_extracted_clip(non_empty, requested_duration=3.0, expect_audio=False)

        with patch(
            "app.services.clip_extraction_service.extract_video_metadata",
            return_value=(True, {"format_name": "mp4", "video_codec": "h264", "width": 320, "height": 240, "audio_codec": None, "duration_seconds": 3.0}, None),
        ):
            with assert_raises(ClipValidationError, "missing expected audio"):
                validate_extracted_clip(non_empty, requested_duration=3.0, expect_audio=True)
    print("  [PASS] test_validate_extracted_clip_edge_cases")


# ===========================================================================
# Runner
# ===========================================================================

def run_all_clip_extraction_tests():
    print("==================================================")
    print("STARTING TIMESTAMP CLIP EXTRACTION TEST SUITE")
    print("==================================================")

    test_successful_clip_extraction_and_av_sync()
    test_multiple_separate_clips_from_one_video()
    test_extract_clip_without_audio_stream()
    test_extract_clip_for_candidate_model()

    test_invalid_timestamps_and_candidate_rejected()
    test_missing_source_video_and_missing_file()
    test_corrupt_source_video_rejected()
    test_missing_ffmpeg_and_ffprobe()
    test_ffmpeg_timeout_cleans_up_and_marks_failed()
    test_insufficient_disk_space_rejected()
    test_output_validation_failure_cleans_up_and_marks_failed()
    test_validate_extracted_clip_edge_cases()

    print("==================================================")
    print("ALL 12 CLIP EXTRACTION TESTS PASSED SUCCESSFULLY!")
    print("==================================================")


if __name__ == "__main__":
    run_all_clip_extraction_tests()
