"""
Comprehensive unit and integration tests for Phase 5, Task 5.4:
Smart Cropping & Subject Framing.
Uses Python standard library without requiring pytest.
"""

import hashlib
import json
import math
import sqlite3
import subprocess
import sys
import tempfile
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import List
from unittest.mock import patch

import numpy as np

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import settings
from app.db.database import (
    create_clip_record,
    get_clip_variant_by_id,
    init_db,
    insert_video,
    update_clip_record,
)
from app.services.rendering_service import (
    RenderingTimeoutError,
    resolve_ffmpeg_path,
    resolve_ffprobe_path,
)
from app.services.smart_crop_service import (
    OpenCVHaarSubjectDetector,
    SmartCropPlan,
    SubjectBox,
    analyze_clip_for_smart_crop,
    clamp_crop_origin,
    compute_crop_dimensions,
    select_primary_subject,
    smooth_and_interpolate_keyframes,
)
from app.services.vertical_conversion_service import (
    VerticalConversionMode,
    convert_clip_to_vertical,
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


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()


def generate_clip_fixture(
    filename: str,
    *,
    width: int = 640,
    height: int = 360,
    duration: float = 3.0,
    with_audio: bool = True,
) -> tuple[str, str, Path]:
    """Generate a synthetic extracted clip in rendered_dir and register video + clip in SQLite."""
    ffmpeg_bin = resolve_ffmpeg_path()
    assert ffmpeg_bin is not None, "FFmpeg must be available"

    video_id = str(uuid.uuid4())
    clip_id = str(uuid.uuid4())
    insert_video(
        video_id=video_id,
        original_filename="master.mp4",
        stored_filename=f"{video_id}.mp4",
        file_size=1024,
        mime_type="video/mp4",
    )

    clip_path = settings.rendered_dir / filename
    clip_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        str(ffmpeg_bin),
        "-y",
        "-f", "lavfi",
        "-i", f"testsrc=size={width}x{height}:rate=25:duration={duration}",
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
    cmd.extend(["-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "ultrafast", str(clip_path)])
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=30.0, shell=False)
    assert res.returncode == 0, f"Fixture creation failed: {res.stderr}"

    create_clip_record(
        clip_id=clip_id,
        video_id=video_id,
        candidate_id=f"cand-{clip_id[:8]}",
        start_time=0.0,
        end_time=duration,
        requested_duration=duration,
        status="COMPLETED",
    )
    update_clip_record(
        clip_id=clip_id,
        status="COMPLETED",
        actual_duration=duration,
        stored_filename=clip_path.name,
        file_size=clip_path.stat().st_size,
    )
    return video_id, clip_id, clip_path


def probe_media(path: Path) -> dict:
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


class SequenceMockDetector:
    """Mock SubjectDetector returning a scripted sequence of SubjectBox lists."""

    name = "mock_subject_detector"

    def __init__(self, sequence: List[List[SubjectBox]], available: bool = True) -> None:
        self._sequence = sequence
        self._available = available
        self.calls = 0

    def is_available(self) -> bool:
        return self._available

    def detect_subjects(self, frame_rgb: np.ndarray) -> List[SubjectBox]:
        idx = min(self.calls, len(self._sequence) - 1) if self._sequence else 0
        self.calls += 1
        return self._sequence[idx] if self._sequence else []


# ===========================================================================
# 1. Geometry, Clamping, Subject Selection & Smoothing Unit Tests
# ===========================================================================

def test_crop_coordinate_clamping():
    """Verify crop coordinates stay strictly inside valid source bounds."""
    crop_w, crop_h = compute_crop_dimensions(640, 360, 720, 1280)
    assert crop_h == 360
    assert crop_w == 202  # even 9:16 width inside 640x360

    # Negative coordinates clamped to 0
    assert clamp_crop_origin(-50.0, -20.0, 640, 360, crop_w, crop_h) == (0.0, 0.0)
    # Oversized coordinates clamped to max_x = 640 - 202 = 438
    assert clamp_crop_origin(900.0, 200.0, 640, 360, crop_w, crop_h) == (438.0, 0.0)
    print("  [PASS] test_crop_coordinate_clamping")


def test_multiple_subjects_primary_selection():
    """Verify primary subject selection favors temporal continuity and size."""
    box_left = SubjectBox(x=60, y=80, width=80, height=80)
    box_right = SubjectBox(x=480, y=80, width=85, height=85)

    # With previous center on the left, left subject should stay selected despite tiny size diff
    selected = select_primary_subject([box_left, box_right], prev_center=(105.0, 120.0), source_width=640, source_height=360)
    assert selected == box_left

    # With no previous center, larger/more central box wins
    box_small_edge = SubjectBox(x=10, y=10, width=30, height=30)
    box_large_center = SubjectBox(x=260, y=120, width=100, height=100)
    assert select_primary_subject([box_small_edge, box_large_center], None, 640, 360) == box_large_center
    print("  [PASS] test_multiple_subjects_primary_selection")


def test_crop_smoothing_and_vertical_motion():
    """Verify EMA + max_step_pixels prevents sudden jumps and tracks vertical motion."""
    # Tall source 360x720 -> crop_w=360, crop_h=640 -> vertical pan range [0, 80]
    crop_w, crop_h = compute_crop_dimensions(360, 720, 720, 1280)
    assert (crop_w, crop_h) == (360, 640)

    # Subject jumps abruptly from top (cy=50 -> y=0) to bottom (cy=700 -> y=80)
    samples = [
        (0.0, (180.0, 50.0)),
        (0.5, None),  # gap interpolated
        (1.0, (180.0, 700.0)),
        (1.5, (180.0, 700.0)),
    ]
    kfs = smooth_and_interpolate_keyframes(
        samples, 360, 720, crop_w, crop_h, smoothing_alpha=0.5, max_step_pixels=20.0
    )
    assert len(kfs) == 4
    assert kfs[0].y == 0.0
    # Step-clamped: cannot jump more than 20px per interval
    for i in range(1, len(kfs)):
        assert abs(kfs[i].y - kfs[i - 1].y) <= 20.0 + 1e-6
        assert 0.0 <= kfs[i].y <= 80.0
    assert kfs[-1].y > kfs[0].y
    print("  [PASS] test_crop_smoothing_and_vertical_motion")


def test_frame_sampling_limits():
    """Verify sample_interval_seconds and max_sampled_frames cap decoded frames."""
    with isolated_env():
        _, _, src_path = generate_clip_fixture("sampling_limit.mp4", duration=3.0, with_audio=False)
        detector = SequenceMockDetector([[SubjectBox(x=280, y=100, width=80, height=80)]])

        plan = analyze_clip_for_smart_crop(
            src_path,
            720,
            1280,
            detector=detector,
            sample_interval_seconds=0.5,
            max_sampled_frames=4,
        )
        assert plan.fallback_occurred is False
        assert plan.sampled_frames == 4
        assert detector.calls == 4
    print("  [PASS] test_frame_sampling_limits")


# ===========================================================================
# 2. Smart Crop Real FFmpeg Integration & Regression Tests
# ===========================================================================

def test_fit_and_center_crop_regressions():
    """Verify Fit and Center Crop modes remain unchanged."""
    with isolated_env():
        _, clip_id, src_path = generate_clip_fixture("reg_src.mp4", duration=2.5, with_audio=True)
        res_fit = convert_clip_to_vertical(clip_id, mode="fit")
        res_crop = convert_clip_to_vertical(clip_id, mode="center_crop")

        assert res_fit.requested_mode == VerticalConversionMode.FIT
        assert res_fit.actual_mode == VerticalConversionMode.FIT
        assert res_fit.fallback_occurred is False
        assert (res_fit.width, res_fit.height) == (720, 1280)

        assert res_crop.requested_mode == VerticalConversionMode.CENTER_CROP
        assert res_crop.actual_mode == VerticalConversionMode.CENTER_CROP
        assert res_crop.fallback_occurred is False
        assert (res_crop.width, res_crop.height) == (720, 1280)
    print("  [PASS] test_fit_and_center_crop_regressions")


def test_smart_crop_horizontal_moving_subject_real_ffmpeg():
    """
    Run real FFmpeg smart_crop with a subject moving horizontally left -> right.
    Verifies 720x1280, 9:16 DAR, audio preservation, original immutability,
    smooth horizontal tracking, and DB metadata persistence.
    """
    with isolated_env():
        _, clip_id, src_path = generate_clip_fixture("moving_subj.mp4", width=640, height=360, duration=3.0, with_audio=True)
        src_hash = sha256_file(src_path)

        # Subject moves horizontally across 6 sampled frames
        seq = [
            [SubjectBox(x=60, y=100, width=80, height=80)],
            [SubjectBox(x=150, y=100, width=80, height=80)],
            [SubjectBox(x=240, y=100, width=80, height=80)],
            [SubjectBox(x=340, y=100, width=80, height=80)],
            [SubjectBox(x=440, y=100, width=80, height=80)],
            [SubjectBox(x=500, y=100, width=80, height=80)],
        ]
        detector = SequenceMockDetector(seq)

        result = convert_clip_to_vertical(clip_id, mode="smart_crop", detector=detector)

        assert result.status == "COMPLETED"
        assert result.requested_mode == VerticalConversionMode.SMART_CROP
        assert result.actual_mode == VerticalConversionMode.SMART_CROP
        assert result.fallback_occurred is False
        assert result.detection_method == "mock_subject_detector"
        assert result.sampled_frames >= 5
        assert result.successful_detections == result.sampled_frames
        assert result.width == 720 and result.height == 1280
        assert result.has_audio is True
        assert sha256_file(src_path) == src_hash

        # Verify smooth horizontal progression in keyframes
        kfs = result.tracking_metadata["keyframes"]
        assert kfs[-1]["x"] > kfs[0]["x"]

        # Verify real output streams with FFprobe
        probe = probe_media(result.output_path)
        v_stream = next(s for s in probe["streams"] if s["codec_type"] == "video")
        a_stream = next(s for s in probe["streams"] if s["codec_type"] == "audio")
        assert v_stream["width"] == 720 and v_stream["height"] == 1280
        assert v_stream["pix_fmt"] == "yuv420p"
        assert abs(float(v_stream["duration"]) - float(a_stream["duration"])) <= 0.25

        # Verify SQLite persistence
        row = get_clip_variant_by_id(result.variant_id)
        assert row is not None
        assert row["requested_mode"] == "smart_crop"
        assert row["actual_mode"] == "smart_crop"
        assert row["fallback_occurred"] == 0
        assert row["tracking_metadata"] is not None
    print("  [PASS] test_smart_crop_horizontal_moving_subject_real_ffmpeg")


def test_smart_crop_no_subject_falls_back_to_center_crop():
    """Verify explicit fallback to center_crop when no subjects are detected."""
    with isolated_env():
        _, clip_id, _ = generate_clip_fixture("no_subj.mp4", duration=2.0, with_audio=False)
        empty_detector = SequenceMockDetector([[]])

        result = convert_clip_to_vertical(clip_id, mode="smart_crop", detector=empty_detector)
        assert result.status == "COMPLETED"
        assert result.requested_mode == VerticalConversionMode.SMART_CROP
        assert result.actual_mode == VerticalConversionMode.CENTER_CROP
        assert result.fallback_occurred is True
        assert "no subjects detected" in (result.fallback_reason or "").lower()
        assert result.successful_detections == 0
        assert result.width == 720 and result.height == 1280

        row = get_clip_variant_by_id(result.variant_id)
        assert row["fallback_occurred"] == 1
        assert row["actual_mode"] == "center_crop"
    print("  [PASS] test_smart_crop_no_subject_falls_back_to_center_crop")


def test_smart_crop_unavailable_dependency_falls_back():
    """Verify explicit fallback when OpenCV detection dependency is unavailable."""
    with isolated_env():
        _, clip_id, _ = generate_clip_fixture("no_dep.mp4", duration=2.0, with_audio=False)

        with patch.object(OpenCVHaarSubjectDetector, "is_available", return_value=False):
            result = convert_clip_to_vertical(clip_id, mode="smart_crop")

        assert result.status == "COMPLETED"
        assert result.requested_mode == VerticalConversionMode.SMART_CROP
        assert result.actual_mode == VerticalConversionMode.CENTER_CROP
        assert result.fallback_occurred is True
        assert result.detection_method == "none"
        assert "unavailable" in (result.fallback_reason or "").lower()
    print("  [PASS] test_smart_crop_unavailable_dependency_falls_back")


def test_smart_crop_failure_cleans_up_and_preserves_source():
    """Verify rendering timeout during smart_crop cleans up artifacts and preserves source."""
    with isolated_env():
        _, clip_id, src_path = generate_clip_fixture("fail_sc.mp4", duration=2.0, with_audio=False)
        src_hash = sha256_file(src_path)
        detector = SequenceMockDetector([[SubjectBox(x=200, y=100, width=80, height=80)]])

        with patch(
            "app.services.vertical_conversion_service.execute_ffmpeg_command",
            side_effect=RenderingTimeoutError("FFmpeg rendering operation exceeded timeout of 1.0s."),
        ):
            with assert_raises(RenderingTimeoutError, "exceeded timeout"):
                convert_clip_to_vertical(clip_id, mode="smart_crop", detector=detector, timeout=1.0)

        assert sha256_file(src_path) == src_hash
        assert list(settings.rendered_dir.glob("*.mp4")) == [src_path]
    print("  [PASS] test_smart_crop_failure_cleans_up_and_preserves_source")


def test_idempotent_clip_variants_migration():
    """Verify init_db() safely migrates an older Task 5.3 clip_variants table to support smart_crop."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_storage = Path(tmp_dir).resolve()
        with patch.object(settings, "storage_dir", tmp_storage):
            settings.init_storage()
            # Simulate an older Task 5.3 database without smart_crop or tracking columns
            conn = sqlite3.connect(settings.db_path)
            conn.executescript(
                """
                CREATE TABLE videos (id TEXT PRIMARY KEY, original_filename TEXT, stored_filename TEXT, file_size INTEGER, mime_type TEXT, status TEXT DEFAULT 'UPLOADED', created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP);
                CREATE TABLE clips (id TEXT PRIMARY KEY, video_id TEXT REFERENCES videos(id) ON DELETE CASCADE, candidate_id TEXT, start_time REAL, end_time REAL, requested_duration REAL, status TEXT DEFAULT 'COMPLETED', created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP);
                CREATE TABLE clip_variants (
                    id TEXT PRIMARY KEY,
                    source_clip_id TEXT NOT NULL REFERENCES clips(id) ON DELETE CASCADE,
                    video_id TEXT NOT NULL REFERENCES videos(id) ON DELETE CASCADE,
                    conversion_mode TEXT NOT NULL CHECK (conversion_mode IN ('fit', 'center_crop')),
                    output_filename TEXT,
                    width INTEGER NOT NULL,
                    height INTEGER NOT NULL,
                    file_size INTEGER,
                    duration_seconds REAL,
                    status TEXT NOT NULL DEFAULT 'PENDING',
                    error_message TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
                INSERT INTO videos (id, original_filename, stored_filename, file_size, mime_type) VALUES ('v1', 'a.mp4', 'v1.mp4', 100, 'video/mp4');
                INSERT INTO clips (id, video_id, candidate_id, start_time, end_time, requested_duration) VALUES ('c1', 'v1', 'cand1', 0.0, 2.0, 2.0);
                INSERT INTO clip_variants (id, source_clip_id, video_id, conversion_mode, output_filename, width, height, status)
                VALUES ('var1', 'c1', 'v1', 'fit', 'old.mp4', 720, 1280, 'COMPLETED');
                """
            )
            conn.commit()
            conn.close()

            # Run init_db() twice to verify idempotency and preservation
            init_db()
            init_db()

            row = get_clip_variant_by_id("var1")
            assert row is not None
            assert row["conversion_mode"] == "fit"
            assert row["actual_mode"] == "fit"
            assert row["output_filename"] == "old.mp4"
    print("  [PASS] test_idempotent_clip_variants_migration")


# ===========================================================================
# Runner
# ===========================================================================

def run_all_smart_crop_tests():
    print("==================================================")
    print("STARTING SMART CROPPING & FRAMING TEST SUITE")
    print("==================================================")

    test_crop_coordinate_clamping()
    test_multiple_subjects_primary_selection()
    test_crop_smoothing_and_vertical_motion()
    test_frame_sampling_limits()

    test_fit_and_center_crop_regressions()
    test_smart_crop_horizontal_moving_subject_real_ffmpeg()
    test_smart_crop_no_subject_falls_back_to_center_crop()
    test_smart_crop_unavailable_dependency_falls_back()
    test_smart_crop_failure_cleans_up_and_preserves_source()
    test_idempotent_clip_variants_migration()

    print("==================================================")
    print("ALL 10 SMART CROPPING TESTS PASSED SUCCESSFULLY!")
    print("==================================================")


if __name__ == "__main__":
    run_all_smart_crop_tests()
