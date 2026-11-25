"""
Comprehensive unit and integration tests for Phase 5, Task 5.1:
FFmpeg Rendering Foundation.
Uses Python standard library without requiring pytest.
"""

import os
import shutil
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import MagicMock, patch

# Ensure backend root is on sys.path
BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import settings
from app.services.rendering_service import (
    FFmpegNotFoundError,
    FFprobeNotFoundError,
    RenderingError,
    RenderingExecutionError,
    RenderingExecutionResult,
    RenderingSecurityError,
    RenderingTimeoutError,
    cleanup_rendered_file,
    cleanup_stranded_temporary_artifacts,
    execute_ffmpeg_command,
    generate_rendered_filename,
    get_ffmpeg_version,
    get_ffprobe_version,
    is_ffmpeg_available,
    is_ffprobe_available,
    resolve_ffmpeg_path,
    resolve_ffprobe_path,
    sanitize_rendering_error,
    validate_rendering_environment,
)


@contextmanager
def isolated_storage():
    """Temporarily point settings.storage_dir to an isolated temporary directory."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_storage = Path(tmp_dir).resolve()
        with patch.object(settings, "storage_dir", tmp_storage):
            settings.init_storage()
            yield tmp_storage


@contextmanager
def assert_raises(expected_exception, match_pattern=None):
    """Context manager asserting that a specific exception is raised."""
    try:
        yield
    except expected_exception as exc:
        if match_pattern and match_pattern not in str(exc):
            raise AssertionError(
                f"Expected pattern '{match_pattern}' in exception message, but got: '{exc}'"
            )
        return
    except Exception as exc:
        raise AssertionError(
            f"Expected {expected_exception.__name__}, but caught {type(exc).__name__}: {exc}"
        )
    raise AssertionError(f"Expected {expected_exception.__name__} but no exception was raised.")


# ===========================================================================
# 1. Configuration & Default Values
# ===========================================================================

def test_rendering_configuration_defaults():
    """Verify that all Phase 5 rendering settings possess the expected defaults."""
    assert settings.rendering_timeout_seconds == 60.0
    assert settings.rendering_video_codec == "libx264"
    assert settings.rendering_audio_codec == "aac"
    assert settings.rendering_pixel_format == "yuv420p"
    assert settings.rendering_preset == "medium"
    assert settings.rendering_container == "mp4"

    # Verify rendered_dir property
    assert settings.rendered_dir == settings.storage_dir / "rendered"
    print("  [PASS] test_rendering_configuration_defaults")


def test_init_storage_creates_rendered_directory():
    """Verify that init_storage() ensures settings.rendered_dir exists on disk."""
    with isolated_storage() as tmp_storage:
        rendered_dir = tmp_storage / "rendered"
        assert rendered_dir.exists()
        assert rendered_dir.is_dir()
    print("  [PASS] test_init_storage_creates_rendered_directory")


# ===========================================================================
# 2. Binary Resolution & Version Detection
# ===========================================================================

def test_real_binary_resolution():
    """Verify that FFmpeg and FFprobe are properly resolved in the active environment."""
    ffmpeg_path = resolve_ffmpeg_path()
    ffprobe_path = resolve_ffprobe_path()

    assert ffmpeg_path is not None, "FFmpeg binary must be resolved"
    assert ffmpeg_path.exists()
    assert is_ffmpeg_available() is True

    assert ffprobe_path is not None, "FFprobe binary must be resolved"
    assert ffprobe_path.exists()
    assert is_ffprobe_available() is True
    print("  [PASS] test_real_binary_resolution")


def test_custom_binary_path_override():
    """Verify that settings.ffmpeg_path overrides PATH when provided."""
    with tempfile.NamedTemporaryFile(suffix=".exe", delete=False) as f:
        dummy_bin = Path(f.name).resolve()

    try:
        with patch.object(settings, "ffmpeg_path", dummy_bin):
            resolved = resolve_ffmpeg_path()
            assert resolved == dummy_bin
    finally:
        dummy_bin.unlink(missing_ok=True)
    print("  [PASS] test_custom_binary_path_override")


def test_missing_custom_binary_falls_back_to_which():
    """Verify that a non-existent custom path logs warning and falls back to PATH."""
    non_existent = Path("C:/invalid/path/to/ffmpeg.exe")
    with patch.object(settings, "ffmpeg_path", non_existent):
        with patch("shutil.which", return_value="C:/system/ffmpeg.exe"):
            resolved = resolve_ffmpeg_path()
            assert resolved == Path("C:/system/ffmpeg.exe").resolve()
    print("  [PASS] test_missing_custom_binary_falls_back_to_which")


def test_real_version_parsing():
    """Verify real FFmpeg and FFprobe version extraction returns valid non-empty strings."""
    ffmpeg_ver = get_ffmpeg_version()
    ffprobe_ver = get_ffprobe_version()

    assert ffmpeg_ver is not None
    assert len(ffmpeg_ver) > 0
    assert "ffmpeg" not in ffmpeg_ver.lower()  # Should be the version number itself

    assert ffprobe_ver is not None
    assert len(ffprobe_ver) > 0
    assert "ffprobe" not in ffprobe_ver.lower()
    print("  [PASS] test_real_version_parsing")


def test_mocked_version_parsing_patterns():
    """Verify regex version parser with various standard and git FFmpeg outputs."""
    with patch("app.services.rendering_service.resolve_ffmpeg_path", return_value=Path("/bin/ffmpeg")):
        # Standard release output
        mock_proc = MagicMock(returncode=0, stdout="ffmpeg version 6.1.1-full_build Copyright (c) 2000-2023...")
        with patch("subprocess.run", return_value=mock_proc):
            assert get_ffmpeg_version() == "6.1.1-full_build"

        # Git snapshot output
        mock_proc = MagicMock(returncode=0, stdout="ffmpeg version N-112345-g1a2b3c Copyright (c) 2000-2024...")
        with patch("subprocess.run", return_value=mock_proc):
            assert get_ffmpeg_version() == "N-112345-g1a2b3c"

        # Non-zero returncode
        mock_proc = MagicMock(returncode=1, stdout="Error")
        with patch("subprocess.run", return_value=mock_proc):
            assert get_ffmpeg_version() is None
    print("  [PASS] test_mocked_version_parsing_patterns")


def test_validate_rendering_environment_success():
    """Verify that validate_rendering_environment returns a ready status in the local environment."""
    status = validate_rendering_environment()
    assert isinstance(status, dict)
    assert status["ffmpeg_available"] is True
    assert status["ffprobe_available"] is True
    assert status["ready"] is True
    assert len(status["errors"]) == 0
    assert Path(status["rendered_dir"]).exists()
    print("  [PASS] test_validate_rendering_environment_success")


def test_validate_rendering_environment_missing_binary():
    """Verify that validate_rendering_environment reports missing binary errors gracefully."""
    with patch("app.services.rendering_service.resolve_ffmpeg_path", return_value=None):
        status = validate_rendering_environment()
        assert status["ffmpeg_available"] is False
        assert status["ready"] is False
        assert any("FFmpeg executable not found" in err for err in status["errors"])
    print("  [PASS] test_validate_rendering_environment_missing_binary")


# ===========================================================================
# 3. Error Sanitization & Path Security
# ===========================================================================

def test_sanitize_rendering_error_strips_paths_and_banners():
    """Verify that stderr sanitization removes banner lines and replaces filesystem paths."""
    raw_stderr = (
        "ffmpeg version 9.0.1 Copyright (c) 2000-2026\n"
        "built with gcc 16.1.0\n"
        "configuration: --enable-gpl\n"
        "libavutil 58. 2.100 / 58. 2.100\n"
        "C:\\Users\\User\\Projects\\Clippora\\backend\\storage\\videos\\test.mp4: Invalid data found\n"
        "Error opening input file C:\\Users\\User\\Projects\\Clippora\\backend\\storage\\videos\\test.mp4\n"
    )
    sanitized = sanitize_rendering_error(raw_stderr)
    assert "ffmpeg version" not in sanitized
    assert "built with" not in sanitized
    assert "configuration:" not in sanitized
    assert "C:\\Users" not in sanitized
    assert "<file_path>" in sanitized
    print("  [PASS] test_sanitize_rendering_error_strips_paths_and_banners")


def test_sanitize_rendering_error_known_paths():
    """Verify that known paths explicitly passed to the sanitizer are sanitized."""
    p1 = Path("/var/data/custom_file.mp4")
    raw = "Failed to process /var/data/custom_file.mp4 due to codec mismatch."
    sanitized = sanitize_rendering_error(raw, known_paths=[p1])
    assert "/var/data" not in sanitized
    assert "<file_path>" in sanitized
    print("  [PASS] test_sanitize_rendering_error_known_paths")


def test_sanitize_rendering_error_empty():
    """Verify fallback text on empty stderr input."""
    assert sanitize_rendering_error("") == "Unknown error during FFmpeg execution."
    print("  [PASS] test_sanitize_rendering_error_empty")


# ===========================================================================
# 4. Security & Argument Validation
# ===========================================================================

def test_execute_ffmpeg_command_rejects_non_list_args():
    """Verify that non-list arguments raise RenderingSecurityError."""
    with isolated_storage() as tmp_storage:
        out = tmp_storage / "rendered" / "test.mp4"
        with assert_raises(RenderingSecurityError, "list of strings"):
            execute_ffmpeg_command("ffmpeg -i in.mp4 out.mp4", output_path=out)  # type: ignore
    print("  [PASS] test_execute_ffmpeg_command_rejects_non_list_args")


def test_execute_ffmpeg_command_rejects_null_bytes():
    """Verify that null bytes in arguments raise RenderingSecurityError."""
    with isolated_storage() as tmp_storage:
        out = tmp_storage / "rendered" / "test.mp4"
        with assert_raises(RenderingSecurityError, "null byte"):
            execute_ffmpeg_command(["-i", "test\x00.mp4", str(out)], output_path=out)
    print("  [PASS] test_execute_ffmpeg_command_rejects_null_bytes")


def test_execute_ffmpeg_command_rejects_path_traversal_outside_storage():
    """Verify that an output path outside settings.storage_dir is rejected."""
    with isolated_storage():
        outside = Path("C:/Windows/System32/clip.mp4") if os.name == "nt" else Path("/etc/clip.mp4")
        with assert_raises(RenderingSecurityError, "escapes managed storage"):
            execute_ffmpeg_command(["-f", "lavfi", "-i", "color=c=black:d=1"], output_path=outside)
    print("  [PASS] test_execute_ffmpeg_command_rejects_path_traversal_outside_storage")


def test_execute_ffmpeg_command_rejects_output_in_videos_directory():
    """Verify that targeting settings.videos_dir is blocked to safeguard master uploads."""
    with isolated_storage() as tmp_storage:
        target_in_videos = tmp_storage / "videos" / "master_overwrite.mp4"
        with assert_raises(RenderingSecurityError, "source videos directory"):
            execute_ffmpeg_command(["-f", "lavfi", "-i", "color=c=black:d=1"], output_path=target_in_videos)
    print("  [PASS] test_execute_ffmpeg_command_rejects_output_in_videos_directory")


def test_execute_ffmpeg_command_rejects_output_same_as_input():
    """Verify that targeting an input video path as output is blocked."""
    with isolated_storage() as tmp_storage:
        source_vid = tmp_storage / "uploads" / "source.mp4"
        source_vid.write_bytes(b"dummy video data")

        with assert_raises(RenderingSecurityError, "collisions with input"):
            execute_ffmpeg_command(
                ["-i", str(source_vid)],
                output_path=source_vid,
                input_paths=[source_vid],
            )
    print("  [PASS] test_execute_ffmpeg_command_rejects_output_same_as_input")


def test_execute_ffmpeg_command_checks_missing_input_file():
    """Verify that non-existent input files raise FileNotFoundError."""
    with isolated_storage() as tmp_storage:
        out = tmp_storage / "rendered" / "out.mp4"
        missing_input = tmp_storage / "videos" / "ghost.mp4"
        with assert_raises(FileNotFoundError, "ghost.mp4"):
            execute_ffmpeg_command(["-i", str(missing_input)], output_path=out, input_paths=[missing_input])
    print("  [PASS] test_execute_ffmpeg_command_checks_missing_input_file")


def test_execute_ffmpeg_command_prevents_accidental_overwrite():
    """Verify that if overwrite=False and target exists, FileExistsError is raised."""
    with isolated_storage() as tmp_storage:
        out = tmp_storage / "rendered" / "existing.mp4"
        out.write_bytes(b"existing rendered clip")

        with assert_raises(FileExistsError, "already exists"):
            execute_ffmpeg_command(["-f", "lavfi", "-i", "color"], output_path=out, overwrite=False)
    print("  [PASS] test_execute_ffmpeg_command_prevents_accidental_overwrite")


# ===========================================================================
# 5. Atomic File Creation, Timeout & Failure Handling
# ===========================================================================

def test_execute_ffmpeg_command_timeout_cleans_up_temp_file():
    """Verify that a TimeoutExpired exception raises RenderingTimeoutError and unlinks the temp file."""
    with isolated_storage() as tmp_storage:
        out = tmp_storage / "rendered" / "timed_out.mp4"

        def simulate_timeout(*args, **kwargs):
            # args[0] is the command list passed to subprocess.run
            # The temp file path is the last argument
            actual_temp = Path(args[0][-1])
            actual_temp.write_bytes(b"partial video fragment")
            assert actual_temp.exists()
            raise subprocess.TimeoutExpired(cmd=args[0], timeout=1.0)

        with patch("subprocess.run", side_effect=simulate_timeout):
            with assert_raises(RenderingTimeoutError, "exceeded timeout"):
                execute_ffmpeg_command(["-i", "dummy"], output_path=out, timeout=1.0)

        # Confirm target does not exist and the temp file was unlinked
        assert not out.exists()
        assert len(list((tmp_storage / "rendered").glob(".tmp_*"))) == 0
    print("  [PASS] test_execute_ffmpeg_command_timeout_cleans_up_temp_file")


def test_execute_ffmpeg_command_failure_cleans_up_temp_file():
    """Verify that a non-zero exit code raises RenderingExecutionError and unlinks the temp file."""
    with isolated_storage() as tmp_storage:
        out = tmp_storage / "rendered" / "failed.mp4"

        def simulate_failure(*args, **kwargs):
            actual_temp = Path(args[0][-1])
            actual_temp.write_bytes(b"corrupted partial fragment")
            assert actual_temp.exists()
            return MagicMock(
                returncode=1,
                stdout="",
                stderr="Invalid argument passed to encoder",
            )

        with patch("subprocess.run", side_effect=simulate_failure):
            with assert_raises(RenderingExecutionError, "code 1"):
                execute_ffmpeg_command(["-invalid", "flag"], output_path=out)

        # Confirm no temp files left behind
        assert not out.exists()
        assert len(list((tmp_storage / "rendered").glob(".tmp_*"))) == 0
    print("  [PASS] test_execute_ffmpeg_command_failure_cleans_up_temp_file")


def test_execute_ffmpeg_command_empty_output_raises_error():
    """Verify that an execution producing 0-byte output raises RenderingExecutionError."""
    with isolated_storage() as tmp_storage:
        out = tmp_storage / "rendered" / "empty.mp4"

        mock_proc = MagicMock(returncode=0, stdout="", stderr="")

        with patch("subprocess.run", return_value=mock_proc):
            with assert_raises(RenderingExecutionError, "empty or missing"):
                execute_ffmpeg_command(["-f", "lavfi", "-i", "color"], output_path=out)

        assert not out.exists()
    print("  [PASS] test_execute_ffmpeg_command_empty_output_raises_error")


def test_execute_ffmpeg_command_missing_ffmpeg():
    """Verify that missing FFmpeg binary raises FFmpegNotFoundError."""
    with isolated_storage() as tmp_storage:
        out = tmp_storage / "rendered" / "out.mp4"
        with patch("app.services.rendering_service.resolve_ffmpeg_path", return_value=None):
            with assert_raises(FFmpegNotFoundError, "executable not found"):
                execute_ffmpeg_command(["-f", "lavfi"], output_path=out)
    print("  [PASS] test_execute_ffmpeg_command_missing_ffmpeg")


# ===========================================================================
# 6. Filename Generation & Stranded Artifact Cleanup
# ===========================================================================

def test_generate_rendered_filename():
    """Verify generation of UUID-based collision-resistant filenames."""
    with isolated_storage() as tmp_storage:
        p1 = generate_rendered_filename(prefix="clip")
        p2 = generate_rendered_filename(prefix="clip")

        assert p1 != p2
        assert p1.parent == tmp_storage / "rendered"
        assert p1.name.startswith("clip_")
        assert p1.suffix == ".mp4"

        # Custom prefix and extension
        p3 = generate_rendered_filename(prefix="short_preview", extension="mov")
        assert p3.name.startswith("short_preview_")
        assert p3.suffix == ".mov"
    print("  [PASS] test_generate_rendered_filename")


def test_cleanup_rendered_file():
    """Verify safe deletion of rendered clips within managed storage."""
    with isolated_storage() as tmp_storage:
        clip = tmp_storage / "rendered" / "test_clip.mp4"
        clip.write_bytes(b"dummy rendered bytes")
        assert clip.exists()

        assert cleanup_rendered_file(clip) is True
        assert not clip.exists()

        # Non-existent file returns False
        assert cleanup_rendered_file(clip) is False

        # File outside storage returns False without error
        outside = Path("C:/outside/clip.mp4") if os.name == "nt" else Path("/outside/clip.mp4")
        assert cleanup_rendered_file(outside) is False
    print("  [PASS] test_cleanup_rendered_file")


def test_cleanup_stranded_temporary_artifacts():
    """Verify cleanup of orphaned .tmp_* files older than max_age_seconds."""
    with isolated_storage() as tmp_storage:
        rendered_dir = tmp_storage / "rendered"

        # Create an old temp file
        old_temp = rendered_dir / ".tmp_old_abc_clip.mp4"
        old_temp.write_bytes(b"old partial file")
        # Set mtime to 2 hours ago
        two_hours_ago = time.time() - 7200
        os.utime(old_temp, (two_hours_ago, two_hours_ago))

        # Create a fresh temp file (5 seconds ago)
        fresh_temp = rendered_dir / ".tmp_fresh_xyz_clip.mp4"
        fresh_temp.write_bytes(b"fresh partial file")

        # Create a non-temp file
        regular_file = rendered_dir / "valid_clip.mp4"
        regular_file.write_bytes(b"valid clip file")

        # Run cleanup with 3600s threshold
        cleaned = cleanup_stranded_temporary_artifacts(max_age_seconds=3600.0, target_dir=rendered_dir)
        assert cleaned == 1

        assert not old_temp.exists()
        assert fresh_temp.exists()
        assert regular_file.exists()
    print("  [PASS] test_cleanup_stranded_temporary_artifacts")


# ===========================================================================
# 7. Real Subprocess Execution Integration
# ===========================================================================

def test_real_ffmpeg_rendering_execution():
    """
    Execute real FFmpeg through execute_ffmpeg_command using a 1-second synthetic color stream.
    Validates:
    - Argument substitution and list passing
    - Temporary file creation and atomic rename
    - Successful execution without partial artifacts
    - Overwrite support
    """
    with isolated_storage() as tmp_storage:
        out_file = generate_rendered_filename(prefix="real_test")

        # Command to render a 1-second 320x240 black video clip
        args = [
            "-y",
            "-f", "lavfi",
            "-i", "color=c=blue:s=320x240:d=1.0:r=25",
            "-c:v", settings.rendering_video_codec,
            "-pix_fmt", settings.rendering_pixel_format,
            "-preset", settings.rendering_preset,
            str(out_file),
        ]

        result = execute_ffmpeg_command(
            args=args,
            output_path=out_file,
            timeout=15.0,
        )

        assert isinstance(result, RenderingExecutionResult)
        assert result.returncode == 0
        assert result.output_path == out_file
        assert out_file.exists()
        assert out_file.stat().st_size > 0

        # Verify no .tmp_* files lingering in rendered directory
        assert len(list((tmp_storage / "rendered").glob(".tmp_*"))) == 0

        # Test overwrite capability
        overwrite_result = execute_ffmpeg_command(
            args=args,
            output_path=out_file,
            timeout=15.0,
            overwrite=True,
        )
        assert overwrite_result.returncode == 0
        assert out_file.exists()
    print("  [PASS] test_real_ffmpeg_rendering_execution")


# ===========================================================================
# Test Suite Runner
# ===========================================================================

def run_all_rendering_tests():
    print("==================================================")
    print("STARTING FFMPEG RENDERING FOUNDATION TEST SUITE")
    print("==================================================")

    test_rendering_configuration_defaults()
    test_init_storage_creates_rendered_directory()

    test_real_binary_resolution()
    test_custom_binary_path_override()
    test_missing_custom_binary_falls_back_to_which()
    test_real_version_parsing()
    test_mocked_version_parsing_patterns()
    test_validate_rendering_environment_success()
    test_validate_rendering_environment_missing_binary()

    test_sanitize_rendering_error_strips_paths_and_banners()
    test_sanitize_rendering_error_known_paths()
    test_sanitize_rendering_error_empty()

    test_execute_ffmpeg_command_rejects_non_list_args()
    test_execute_ffmpeg_command_rejects_null_bytes()
    test_execute_ffmpeg_command_rejects_path_traversal_outside_storage()
    test_execute_ffmpeg_command_rejects_output_in_videos_directory()
    test_execute_ffmpeg_command_rejects_output_same_as_input()
    test_execute_ffmpeg_command_checks_missing_input_file()
    test_execute_ffmpeg_command_prevents_accidental_overwrite()

    test_execute_ffmpeg_command_timeout_cleans_up_temp_file()
    test_execute_ffmpeg_command_failure_cleans_up_temp_file()
    test_execute_ffmpeg_command_empty_output_raises_error()
    test_execute_ffmpeg_command_missing_ffmpeg()

    test_generate_rendered_filename()
    test_cleanup_rendered_file()
    test_cleanup_stranded_temporary_artifacts()

    test_real_ffmpeg_rendering_execution()

    print("==================================================")
    print("ALL 25 RENDERING FOUNDATION TESTS PASSED SUCCESSFULLY!")
    print("==================================================")


if __name__ == "__main__":
    run_all_rendering_tests()
