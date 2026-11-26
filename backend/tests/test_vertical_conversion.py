"""
Comprehensive unit and integration tests for Phase 5, Task 5.3:
Vertical 9:16 Video Conversion.
Uses Python standard library without requiring pytest.
"""

import hashlib
import json
import subprocess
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
    get_clip_by_id,
    get_clip_variant_by_id,
    init_db,
    insert_video,
    list_clip_variants_by_clip_id,
)
from app.services.rendering_service import (
    FFmpegNotFoundError,
    FFprobeNotFoundError,
    RenderingTimeoutError,
    resolve_ffmpeg_path,
    resolve_ffprobe_path,
)
from app.services.vertical_conversion_service import (
    CorruptSourceClipError,
    InvalidDimensionsError,
    SourceClipFileNotFoundError,
    SourceClipNotFoundError,
    UnsupportedConversionModeError,
    VerticalConversionError,
    VerticalConversionMode,
    VerticalConversionResult,
    VerticalValidationError,
    build_vertical_filter_graph,
    convert_clip_to_vertical,
    validate_vertical_dimensions,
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
            raise AssertionError(f"Expected '{match_pattern}' in exception '{exc}'")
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


def generate_extracted_clip_fixture(
    filename: str,
    *,
    width: int = 640,
    height: int = 360,
    duration: float = 3.0,
    with_audio: bool = True,
    rotation_degrees: int | None = None,
) -> tuple[str, str, Path]:
    """Create a synthetic extracted clip in rendered_dir and register video + clip in SQLite."""
    ffmpeg_bin = resolve_ffmpeg_path()
    assert ffmpeg_bin is not None, "FFmpeg must be available for integration fixtures"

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

    cmd.extend([
        "-c:v", "libx264",
        "-pix_fmt", "yuv420p",
        "-preset", "ultrafast",
    ])
    if rotation_degrees is not None:
        cmd.extend(["-metadata:s:v:0", f"rotate={rotation_degrees}"])

    cmd.append(str(clip_path))
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=30.0, shell=False)
    assert res.returncode == 0, f"Failed to generate clip fixture: {res.stderr}"

    create_clip_record(
        clip_id=clip_id,
        video_id=video_id,
        candidate_id=f"cand-{clip_id[:8]}",
        start_time=0.0,
        end_time=duration,
        requested_duration=duration,
        status="COMPLETED",
    )
    from app.db.database import update_clip_record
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


# ===========================================================================
# 1. Configuration, Dimension & Filter Graph Unit Tests
# ===========================================================================

def test_default_vertical_configuration():
    """Verify default 720x1280 9:16 portrait configuration (not 1080p)."""
    assert settings.vertical_output_width == 720
    assert settings.vertical_output_height == 1280
    assert settings.vertical_default_mode == "fit"
    assert settings.vertical_fit_pad_color == "black"
    assert settings.rendering_video_codec == "libx264"
    assert settings.rendering_audio_codec == "aac"
    assert settings.rendering_pixel_format == "yuv420p"
    print("  [PASS] test_default_vertical_configuration")


def test_dimension_validation():
    """Verify valid 9:16 even dimensions pass and invalid dimensions are rejected."""
    assert validate_vertical_dimensions(720, 1280) == (720, 1280)
    assert validate_vertical_dimensions(540, 960) == (540, 960)

    with assert_raises(InvalidDimensionsError, "positive"):
        validate_vertical_dimensions(0, 1280)
    with assert_raises(InvalidDimensionsError, "positive"):
        validate_vertical_dimensions(-720, 1280)
    with assert_raises(InvalidDimensionsError, "even"):
        validate_vertical_dimensions(721, 1280)
    with assert_raises(InvalidDimensionsError, "9:16"):
        validate_vertical_dimensions(1280, 720)
    with assert_raises(InvalidDimensionsError, "integers"):
        validate_vertical_dimensions(True, 1280)  # type: ignore
    print("  [PASS] test_dimension_validation")


def test_filter_graph_preserves_aspect_ratio():
    """Verify fit and center_crop filter graphs use proportional scaling without stretching."""
    fit_vf = build_vertical_filter_graph(VerticalConversionMode.FIT, 720, 1280, pad_color="black")
    assert "force_original_aspect_ratio=decrease" in fit_vf
    assert "pad=w=720:h=1280:x=(ow-iw)/2:y=(oh-ih)/2:color=black" in fit_vf
    assert "setsar=1" in fit_vf
    assert "format=yuv420p" in fit_vf

    crop_vf = build_vertical_filter_graph(VerticalConversionMode.CENTER_CROP, 720, 1280)
    assert "force_original_aspect_ratio=increase" in crop_vf
    assert "crop=w=720:h=1280:x=(iw-ow)/2:y=(ih-oh)/2" in crop_vf
    assert "setsar=1" in crop_vf
    assert "format=yuv420p" in crop_vf

    with assert_raises(VerticalConversionError, "padding color"):
        build_vertical_filter_graph(VerticalConversionMode.FIT, 720, 1280, pad_color="black;crop=10:10")
    print("  [PASS] test_filter_graph_preserves_aspect_ratio")


# ===========================================================================
# 2. Real FFmpeg Conversion Integration Tests
# ===========================================================================

def test_fit_mode_real_conversion_and_persistence():
    """Convert a 16:9 clip with audio in FIT mode, verify 720x1280, DAR 9:16, A/V, and DB."""
    with isolated_env():
        video_id, clip_id, src_path = generate_extracted_clip_fixture(
            "src_fit.mp4", width=640, height=360, duration=3.0, with_audio=True
        )
        src_hash = sha256_file(src_path)

        result = convert_clip_to_vertical(clip_id, mode="fit")

        assert isinstance(result, VerticalConversionResult)
        assert result.status == "COMPLETED"
        assert result.conversion_mode == VerticalConversionMode.FIT
        assert result.width == 720
        assert result.height == 1280
        assert result.has_audio is True
        assert result.output_path.exists()
        assert result.output_path != src_path
        assert result.file_size > 0
        assert abs(result.duration_seconds - 3.0) <= settings.vertical_duration_tolerance_seconds

        # Original clip must remain completely unchanged
        assert sha256_file(src_path) == src_hash

        # FFprobe verification
        probe = probe_media(result.output_path)
        v_stream = next(s for s in probe["streams"] if s["codec_type"] == "video")
        a_stream = next(s for s in probe["streams"] if s["codec_type"] == "audio")
        assert v_stream["width"] == 720
        assert v_stream["height"] == 1280
        assert v_stream["pix_fmt"] == "yuv420p"
        assert v_stream.get("display_aspect_ratio") == "9:16"
        assert abs(float(v_stream["duration"]) - float(a_stream["duration"])) <= 0.25

        # Database verification (variant saved, original clip untouched)
        variant_row = get_clip_variant_by_id(result.variant_id)
        assert variant_row is not None
        assert variant_row["status"] == "COMPLETED"
        assert variant_row["conversion_mode"] == "fit"
        assert variant_row["width"] == 720 and variant_row["height"] == 1280
        assert get_clip_by_id(clip_id)["stored_filename"] == src_path.name
    print("  [PASS] test_fit_mode_real_conversion_and_persistence")


def test_center_crop_mode_real_conversion():
    """Convert the same 16:9 clip in CENTER_CROP mode and verify 720x1280 + multi-variant DB."""
    with isolated_env():
        _, clip_id, src_path = generate_extracted_clip_fixture(
            "src_crop.mp4", width=640, height=360, duration=3.0, with_audio=True
        )
        src_hash = sha256_file(src_path)

        res_fit = convert_clip_to_vertical(clip_id, mode=VerticalConversionMode.FIT)
        res_crop = convert_clip_to_vertical(clip_id, mode=VerticalConversionMode.CENTER_CROP)

        assert res_crop.status == "COMPLETED"
        assert res_crop.conversion_mode == VerticalConversionMode.CENTER_CROP
        assert res_crop.width == 720 and res_crop.height == 1280
        assert res_crop.output_path != res_fit.output_path
        assert sha256_file(src_path) == src_hash

        probe = probe_media(res_crop.output_path)
        v_stream = next(s for s in probe["streams"] if s["codec_type"] == "video")
        assert v_stream["width"] == 720
        assert v_stream["height"] == 1280
        assert v_stream["pix_fmt"] == "yuv420p"

        variants = list_clip_variants_by_clip_id(clip_id)
        assert len(variants) == 2
        assert [v["conversion_mode"] for v in variants] == ["fit", "center_crop"]

        # Cascade deletion when parent extracted clip is deleted
        assert delete_clip_by_id(clip_id) is True
        assert get_clip_variant_by_id(res_fit.variant_id) is None
        assert get_clip_variant_by_id(res_crop.variant_id) is None
    print("  [PASS] test_center_crop_mode_real_conversion")


def test_silent_video_conversion():
    """Convert a video-only clip without audio stream."""
    with isolated_env():
        _, clip_id, _ = generate_extracted_clip_fixture(
            "src_silent.mp4", width=640, height=360, duration=2.5, with_audio=False
        )
        result = convert_clip_to_vertical(clip_id, mode="fit")
        assert result.status == "COMPLETED"
        assert result.has_audio is False

        probe = probe_media(result.output_path)
        assert not any(s["codec_type"] == "audio" for s in probe["streams"])
    print("  [PASS] test_silent_video_conversion")


def test_rotation_metadata_handling():
    """Convert a clip carrying 90-degree rotation metadata and verify upright 720x1280 output."""
    with isolated_env():
        _, clip_id, _ = generate_extracted_clip_fixture(
            "src_rotated.mp4", width=640, height=360, duration=2.0, with_audio=False, rotation_degrees=90
        )
        result = convert_clip_to_vertical(clip_id, mode="fit")
        assert result.status == "COMPLETED"

        probe = probe_media(result.output_path)
        v_stream = next(s for s in probe["streams"] if s["codec_type"] == "video")
        assert v_stream["width"] == 720
        assert v_stream["height"] == 1280
        # Re-encoded output should not carry a rotation tag
        assert not v_stream.get("side_data_list")
    print("  [PASS] test_rotation_metadata_handling")


# ===========================================================================
# 3. Error Handling, Timeout & Cleanup Tests
# ===========================================================================

def test_missing_clip_and_missing_file():
    """Verify SourceClipNotFoundError and SourceClipFileNotFoundError."""
    with isolated_env():
        with assert_raises(SourceClipNotFoundError, "not found"):
            convert_clip_to_vertical("missing-clip-id")

        _, clip_id, src_path = generate_extracted_clip_fixture("ghost_clip.mp4", duration=2.0, with_audio=False)
        src_path.unlink()

        with assert_raises(SourceClipFileNotFoundError, "missing from disk"):
            convert_clip_to_vertical(clip_id)
    print("  [PASS] test_missing_clip_and_missing_file")


def test_invalid_mode_and_corrupt_input():
    """Verify UnsupportedConversionModeError and CorruptSourceClipError."""
    with isolated_env():
        _, clip_id, src_path = generate_extracted_clip_fixture("corrupt_src.mp4", duration=2.0, with_audio=False)

        with assert_raises(UnsupportedConversionModeError, "unsupported"):
            convert_clip_to_vertical(clip_id, mode="smart_face_track")

        src_path.write_bytes(b"corrupted bytes" * 20)
        with assert_raises(CorruptSourceClipError, "unable to inspect"):
            convert_clip_to_vertical(clip_id, mode="fit")
    print("  [PASS] test_invalid_mode_and_corrupt_input")


def test_missing_binaries():
    """Verify FFmpegNotFoundError and FFprobeNotFoundError."""
    with isolated_env():
        _, clip_id, _ = generate_extracted_clip_fixture("bin_check.mp4", duration=2.0, with_audio=False)

        with patch("app.services.vertical_conversion_service.is_ffmpeg_available", return_value=False):
            with assert_raises(FFmpegNotFoundError, "ffmpeg"):
                convert_clip_to_vertical(clip_id)

        with patch("app.services.vertical_conversion_service.is_ffprobe_available", return_value=False):
            with assert_raises(FFprobeNotFoundError, "ffprobe"):
                convert_clip_to_vertical(clip_id)
    print("  [PASS] test_missing_binaries")


def test_timeout_and_failed_validation_cleanup():
    """Verify timeout & validation failure clean up outputs, keep source clip, and mark FAILED."""
    with isolated_env():
        _, clip_id, src_path = generate_extracted_clip_fixture("fail_src.mp4", duration=3.0, with_audio=True)
        src_hash = sha256_file(src_path)

        # 1. Timeout simulation
        with patch(
            "app.services.vertical_conversion_service.execute_ffmpeg_command",
            side_effect=RenderingTimeoutError("FFmpeg rendering operation exceeded timeout of 1.0s."),
        ):
            with assert_raises(RenderingTimeoutError, "exceeded timeout"):
                convert_clip_to_vertical(clip_id, mode="fit", timeout=1.0)

        variants = list_clip_variants_by_clip_id(clip_id)
        assert len(variants) == 1
        assert variants[0]["status"] == "FAILED"
        assert "timeout" in (variants[0]["error_message"] or "").lower()
        assert sha256_file(src_path) == src_hash

        # 2. Failed post-render validation simulation (wrong output dimensions 640x360)
        bad_out_meta = {
            "duration_seconds": 3.0,
            "width": 640,
            "height": 360,
            "video_codec": "h264",
            "pixel_format": "yuv420p",
            "audio_codec": "aac",
            "format_name": "mov,mp4,m4a,3gp,3g2,mj2",
        }
        with patch("app.services.vertical_conversion_service.extract_video_metadata") as mock_probe:
            mock_probe.side_effect = [
                (True, bad_out_meta, None),  # source probe
                (True, bad_out_meta, None),  # output probe (not 720x1280!)
            ]
            with assert_raises(VerticalValidationError, "do not match expected 720x1280"):
                convert_clip_to_vertical(clip_id, mode="center_crop")

        variants = list_clip_variants_by_clip_id(clip_id)
        assert len(variants) == 2
        assert variants[1]["status"] == "FAILED"
        # Only the original src_path should exist in rendered_dir
        assert list(settings.rendered_dir.glob("*.mp4")) == [src_path]
        assert sha256_file(src_path) == src_hash
    print("  [PASS] test_timeout_and_failed_validation_cleanup")


# ===========================================================================
# Runner
# ===========================================================================

def run_all_vertical_tests():
    print("==================================================")
    print("STARTING VERTICAL 9:16 CONVERSION TEST SUITE")
    print("==================================================")

    test_default_vertical_configuration()
    test_dimension_validation()
    test_filter_graph_preserves_aspect_ratio()

    test_fit_mode_real_conversion_and_persistence()
    test_center_crop_mode_real_conversion()
    test_silent_video_conversion()
    test_rotation_metadata_handling()

    test_missing_clip_and_missing_file()
    test_invalid_mode_and_corrupt_input()
    test_missing_binaries()
    test_timeout_and_failed_validation_cleanup()

    print("==================================================")
    print("ALL 11 VERTICAL CONVERSION TESTS PASSED!")
    print("==================================================")


if __name__ == "__main__":
    run_all_vertical_tests()
