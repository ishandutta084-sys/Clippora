import sys
import shutil
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import settings
from app.services.video_metadata import is_ffprobe_available
from app.services.thumbnail_service import is_ffmpeg_available
from app.services.transcription import (
    WhisperModelManager,
    get_whisper_model_manager,
    is_faster_whisper_available,
    extract_audio_for_transcription,
    transcribe_audio,
    format_transcript,
)


def test_python_and_tooling_environment():
    print("\n--- 1. Testing Python & Tooling Environment ---")
    major, minor, micro = sys.version_info[:3]
    print(f"  Python Version: {major}.{minor}.{micro}")
    assert sys.version_info >= (3, 10), "Python 3.10+ required"
    print("  ✓ Python version verified (3.10+)")

    ffmpeg_ok = is_ffmpeg_available()
    ffprobe_ok = is_ffprobe_available()
    print(f"  FFmpeg Available: {ffmpeg_ok} ({shutil.which('ffmpeg')})")
    print(f"  FFprobe Available: {ffprobe_ok} ({shutil.which('ffprobe')})")
    assert ffmpeg_ok, "FFmpeg must be installed and accessible in PATH"
    assert ffprobe_ok, "FFprobe must be installed and accessible in PATH"
    print("  ✓ FFmpeg and FFprobe binary availability confirmed")


def test_whisper_configuration():
    print("\n--- 2. Testing Whisper Configuration Parameters ---")
    assert settings.whisper_model_size == "small", f"Expected small, got {settings.whisper_model_size}"
    assert settings.whisper_device == "cpu", f"Expected cpu, got {settings.whisper_device}"
    assert settings.whisper_compute_type == "int8", f"Expected int8, got {settings.whisper_compute_type}"
    assert settings.whisper_language is None, f"Expected None (auto-detect), got {settings.whisper_language}"
    assert settings.whisper_beam_size == 5, f"Expected 5, got {settings.whisper_beam_size}"
    assert settings.whisper_vad_filter is True, f"Expected True, got {settings.whisper_vad_filter}"
    print("  ✓ All 6 Whisper configuration parameters verified with expected defaults")


def test_model_manager_lifecycle():
    print("\n--- 3. Testing Whisper Model Manager Lifecycle (Lazy / Singleton) ---")
    mgr1 = get_whisper_model_manager()
    mgr2 = get_whisper_model_manager()
    assert mgr1 is mgr2, "WhisperModelManager must be a singleton"
    print("  ✓ Singleton pattern verified (same instance returned)")

    # Must be uninitialized (lazy loading)
    assert not mgr1.is_loaded, "Model must not be loaded during startup or instantiation"
    print("  ✓ Lazy initialization confirmed (no model weights loaded in memory)")


def test_architecture_stubs():
    print("\n--- 4. Testing Transcription Service Stubs ---")
    # Verify audio extraction is operational and rejects non-existent input safely
    success, audio_path, err = extract_audio_for_transcription(Path("dummy.mp4"), Path("dummy.wav"))
    assert success is False
    assert "does not exist" in err

    try:
        format_transcript([], None)
        assert False, "Stub should raise NotImplementedError"
    except NotImplementedError as e:
        assert "Task 3.2" in str(e) or "Task 3" in str(e)
    print("  ✓ Modular service stubs established for future Phase 3 implementation")


def run_all_tests():
    print("==================================================")
    print("STARTING TRANSCRIPTION FOUNDATION (TASK 3.1) TESTS")
    print("==================================================")
    test_python_and_tooling_environment()
    test_whisper_configuration()
    test_model_manager_lifecycle()
    test_architecture_stubs()
    print("==================================================")
    print("ALL TRANSCRIPTION FOUNDATION TESTS PASSED!")
    print("==================================================")


if __name__ == "__main__":
    run_all_tests()
