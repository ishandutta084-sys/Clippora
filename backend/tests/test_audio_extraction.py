import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import settings
from app.services.audio_service import (
    extract_audio_from_video,
    is_ffmpeg_available,
    verify_audio_file,
)

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"
SAMPLE_WITH_AUDIO = FIXTURES_DIR / "sample_with_audio.mp4"
SAMPLE_NO_AUDIO = FIXTURES_DIR / "sample_no_audio.mp4"


def calculate_sha256(path: Path) -> str:
    """Compute SHA-256 of a file to confirm it remains unchanged."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()


@contextmanager
def isolated_storage():
    """Temporarily point settings.storage_dir to an isolated temp directory."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_storage = Path(tmp_dir)
        with patch.object(settings, "storage_dir", tmp_storage):
            settings.init_storage()
            yield tmp_storage


def copy_fixture_to_videos(fixture_path: Path, filename: str | None = None) -> Path:
    """Copy a test fixture into the active isolated videos_dir."""
    dest = settings.videos_dir / (filename or fixture_path.name)
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(fixture_path, dest)
    return dest


def test_valid_video_audio_extraction():
    print("\n--- 1. Testing Valid Video with Audio Extraction ---")
    with isolated_storage():
        video_in_storage = copy_fixture_to_videos(SAMPLE_WITH_AUDIO, "clip_valid.mp4")
        orig_hash = calculate_sha256(video_in_storage)
        orig_size = video_in_storage.stat().st_size

        success, audio_path, err = extract_audio_from_video(
            video_path=video_in_storage,
            timeout=30.0,
        )

        assert success is True, f"Extraction failed: {err}"
        assert audio_path is not None, "Audio path must be returned"
        assert audio_path.exists(), "Extracted audio file must exist"
        assert audio_path.suffix.lower() == ".wav", "Output must be .wav"
        assert audio_path.parent == settings.audio_dir.resolve(), "Audio must be in settings.audio_dir"

        # Verify output format with FFprobe (WAV, pcm_s16le, mono, 16000 Hz)
        is_valid, verify_err = verify_audio_file(audio_path)
        assert is_valid is True, f"WAV format verification failed: {verify_err}"

        # Confirm original video was not modified
        assert calculate_sha256(video_in_storage) == orig_hash, "Original video content was modified!"
        assert video_in_storage.stat().st_size == orig_size, "Original video size changed!"
        print("  [PASS] Extracted valid 16kHz mono pcm_s16le WAV and confirmed original video untouched")


def test_duplicate_extraction_and_non_overwrite():
    print("\n--- 2. Testing Duplicate Extraction Avoidance & Non-Overwrite ---")
    with isolated_storage():
        video_in_storage = copy_fixture_to_videos(SAMPLE_WITH_AUDIO, "clip_cached.mp4")

        success, audio_path, err = extract_audio_from_video(
            video_path=video_in_storage,
            timeout=30.0,
        )
        assert success is True and audio_path is not None, f"Initial extraction failed: {err}"

        # Second extraction without overwrite should reuse cached file without calling FFmpeg
        real_run = subprocess.run
        called_cmds = []

        def spy_run(*args, **kwargs):
            called_cmds.append(args[0])
            return real_run(*args, **kwargs)

        with patch("subprocess.run", side_effect=spy_run):
            success2, audio_path2, err2 = extract_audio_from_video(
                video_path=video_in_storage,
                timeout=30.0,
                overwrite=False,
            )
            assert success2 is True, f"Second extraction failed: {err2}"
            assert audio_path2 == audio_path
            for cmd in called_cmds:
                assert Path(cmd[0]).stem.lower() != "ffmpeg", "FFmpeg should not be called for cached audio"

        # If an invalid file already exists at an explicit output_path with overwrite=False, do not overwrite it
        existing_bad = settings.audio_dir / "existing_keep.wav"
        existing_bad.write_bytes(b"keep_existing_bytes")
        success3, audio_path3, err3 = extract_audio_from_video(
            video_path=video_in_storage,
            output_path=existing_bad,
            timeout=30.0,
            overwrite=False,
        )
        assert success3 is True and audio_path3 is not None, f"Non-overwrite extraction failed: {err3}"
        assert audio_path3 != existing_bad, "Must allocate a new unique filename instead of overwriting"
        assert existing_bad.read_bytes() == b"keep_existing_bytes", "Existing file must remain untouched"
        print("  [PASS] Duplicate extraction avoided and existing files not overwritten")


def test_video_without_audio():
    print("\n--- 3. Testing Video Without Audio Stream ---")
    with isolated_storage():
        video_no_audio = copy_fixture_to_videos(SAMPLE_NO_AUDIO)
        orig_hash = calculate_sha256(video_no_audio)
        success, audio_path, err = extract_audio_from_video(video_path=video_no_audio)

        assert success is False, "Should fail when extracting from video without audio"
        assert audio_path is None
        assert err is not None and "no audio stream" in err.lower()
        assert calculate_sha256(video_no_audio) == orig_hash
        print("  [PASS] Video without audio gracefully rejected with informative error")


def test_corrupt_video():
    print("\n--- 4. Testing Corrupt Video Handling ---")
    with isolated_storage():
        corrupt_path = settings.videos_dir / "corrupt_video.mp4"
        corrupt_path.write_bytes(b"corrupted_header_data_not_an_mp4")

        success, audio_path, err = extract_audio_from_video(video_path=corrupt_path)
        assert success is False
        assert audio_path is None
        assert err is not None
        print("  [PASS] Corrupt video file handled gracefully")


def test_missing_input_file():
    print("\n--- 5. Testing Missing Input File ---")
    with isolated_storage():
        missing_path = settings.videos_dir / "non_existent_video_123.mp4"
        success, audio_path, err = extract_audio_from_video(video_path=missing_path)

        assert success is False
        assert audio_path is None
        assert err is not None and "does not exist" in err.lower()
        print("  [PASS] Non-existent video file safely rejected")


def test_invalid_input_path_and_traversal():
    print("\n--- 6. Testing Invalid Input Path & Path Traversal ---")
    with isolated_storage():
        # 1) Path outside configured videos_dir (e.g. fixture directly)
        success1, audio1, err1 = extract_audio_from_video(video_path=SAMPLE_WITH_AUDIO)
        assert success1 is False
        assert audio1 is None
        assert err1 is not None and "outside the configured video storage directory" in err1.lower()

        # 2) Path traversal attempt escaping videos_dir
        outside_file = settings.storage_dir / "outside_secret.mp4"
        shutil.copy2(SAMPLE_WITH_AUDIO, outside_file)
        traversal_path = settings.videos_dir / ".." / "outside_secret.mp4"
        success2, audio2, err2 = extract_audio_from_video(video_path=traversal_path)
        assert success2 is False
        assert audio2 is None
        assert err2 is not None and "outside the configured video storage directory" in err2.lower()

        # 3) Output path traversal attempt escaping audio_dir
        valid_video = copy_fixture_to_videos(SAMPLE_WITH_AUDIO)
        bad_output = settings.audio_dir / ".." / "escaped.wav"
        success3, audio3, err3 = extract_audio_from_video(
            video_path=valid_video,
            output_path=bad_output,
        )
        assert success3 is False
        assert audio3 is None
        assert err3 is not None and "outside the configured audio storage directory" in err3.lower()
        print("  [PASS] Path traversal and external paths rejected")


def test_missing_ffmpeg_simulation():
    print("\n--- 7. Testing Missing FFmpeg Executable Simulation ---")
    with isolated_storage():
        valid_video = copy_fixture_to_videos(SAMPLE_WITH_AUDIO)
        with patch("app.services.audio_service.is_ffmpeg_available", return_value=False):
            success, audio_path, err = extract_audio_from_video(video_path=valid_video)
            assert success is False
            assert audio_path is None
            assert err is not None and "FFmpeg executable not found" in err
        print("  [PASS] Missing FFmpeg environment handled with clear error")


def test_ffmpeg_timeout_simulation():
    print("\n--- 8. Testing FFmpeg Subprocess Timeout & Cleanup ---")
    with isolated_storage():
        valid_video = copy_fixture_to_videos(SAMPLE_WITH_AUDIO)
        dest_path = settings.audio_dir / "timeout_test.wav"

        real_run = subprocess.run

        def mock_timeout_run(*args, **kwargs):
            cmd = args[0]
            if Path(cmd[0]).stem.lower() == "ffmpeg":
                raise subprocess.TimeoutExpired(cmd=["ffmpeg"], timeout=2.0)
            return real_run(*args, **kwargs)

        with patch("subprocess.run", side_effect=mock_timeout_run):
            success, audio_path, err = extract_audio_from_video(
                video_path=valid_video,
                output_path=dest_path,
                timeout=2.0,
                overwrite=True,
            )
            assert success is False
            assert audio_path is None
            assert err is not None and "timed out" in err.lower()
            assert not dest_path.exists()
            temp_files = list(settings.audio_dir.glob(".tmp_*timeout_test.wav"))
            assert len(temp_files) == 0, "Partial temporary files must be cleaned up on timeout"
        print("  [PASS] Timeout handled cleanly and partial files removed")


def test_failed_extraction_cleanup():
    print("\n--- 9. Testing Failed Extraction Partial File Cleanup ---")
    with isolated_storage():
        valid_video = copy_fixture_to_videos(SAMPLE_WITH_AUDIO)
        dest_path = settings.audio_dir / "failed_test.wav"

        real_run = subprocess.run

        def mock_fail_subproc(*args, **kwargs):
            cmd = args[0]
            if Path(cmd[0]).stem.lower() == "ffmpeg":
                temp_out = Path(cmd[-1])
                temp_out.write_bytes(b"partial dummy data")
                return subprocess.CompletedProcess(
                    args=cmd,
                    returncode=1,
                    stderr=f"Simulated FFmpeg fatal error on {valid_video}",
                )
            return real_run(*args, **kwargs)

        with patch("subprocess.run", side_effect=mock_fail_subproc):
            success, audio_path, err = extract_audio_from_video(
                video_path=valid_video,
                output_path=dest_path,
                timeout=10.0,
                overwrite=True,
            )
            assert success is False
            assert audio_path is None
            assert err is not None and "FFmpeg audio extraction failed" in err
            assert str(valid_video) not in err, "Sensitive filesystem path must not leak in error"
            assert not dest_path.exists()
            temp_files = list(settings.audio_dir.glob(".tmp_*failed_test.wav"))
            assert len(temp_files) == 0, "Partial file must be unlinked on failure"
        print("  [PASS] Partial files removed and paths sanitized on extraction failure")


def test_audio_format_verification_logic():
    print("\n--- 10. Testing Audio Format Verification Logic ---")
    with isolated_storage():
        bad_wav = settings.audio_dir / "bad_header.wav"
        bad_wav.write_bytes(b"not_a_valid_wav_header")
        is_valid, err = verify_audio_file(bad_wav)
        assert is_valid is False and err is not None

        empty_wav = settings.audio_dir / "empty.wav"
        empty_wav.write_bytes(b"")
        is_valid, err = verify_audio_file(empty_wav)
        assert is_valid is False and err is not None and "empty" in err.lower()

        # Verify rejection of wrong channel count / sample rate / codec
        dummy_wav = settings.audio_dir / "stereo_44k.wav"
        dummy_wav.write_bytes(b"RIFF0000WAVEfmt ")
        wrong_format_json = json.dumps({
            "format": {"format_name": "wav"},
            "streams": [{
                "codec_type": "audio",
                "codec_name": "pcm_s16le",
                "channels": 2,
                "sample_rate": "44100",
            }],
        })
        with patch("subprocess.run", return_value=subprocess.CompletedProcess(args=["ffprobe"], returncode=0, stdout=wrong_format_json, stderr="")):
            is_valid, err = verify_audio_file(dummy_wav)
            assert is_valid is False and err is not None and "channel count" in err.lower()
        print("  [PASS] Invalid, empty, and non-conforming WAV files rejected by verify_audio_file")


def run_all_audio_tests():
    print("==================================================")
    print("STARTING FFmpeg AUDIO EXTRACTION TEST SUITE")
    print("==================================================")
    assert is_ffmpeg_available(), "FFmpeg must be installed for integration tests"
    test_valid_video_audio_extraction()
    test_duplicate_extraction_and_non_overwrite()
    test_video_without_audio()
    test_corrupt_video()
    test_missing_input_file()
    test_invalid_input_path_and_traversal()
    test_missing_ffmpeg_simulation()
    test_ffmpeg_timeout_simulation()
    test_failed_extraction_cleanup()
    test_audio_format_verification_logic()
    print("==================================================")
    print("ALL 10 AUDIO EXTRACTION TESTS PASSED SUCCESSFULLY!")
    print("==================================================")


if __name__ == "__main__":
    run_all_audio_tests()
