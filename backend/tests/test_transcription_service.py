import math
import shutil
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import settings
from app.services.audio_service import extract_audio_from_video
from app.services.transcription.model_manager import get_whisper_model_manager
from app.services.transcription_service import (
    AudioValidationError,
    EmptyTranscriptError,
    ModelInitializationError,
    TranscriptionExecutionError,
    UnsupportedLanguageError,
    transcribe_audio_file,
)

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"
SAMPLE_WITH_AUDIO = FIXTURES_DIR / "sample_with_audio.mp4"


@dataclass
class FakeSegment:
    start: float
    end: float
    text: str
    avg_logprob: float
    no_speech_prob: float


@contextmanager
def isolated_audio_fixture():
    """Create an isolated storage dir with a real extracted 16kHz mono WAV fixture."""
    manager = get_whisper_model_manager()
    manager.unload_model()
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_storage = Path(tmp_dir)
        with patch.object(settings, "storage_dir", tmp_storage):
            settings.init_storage()
            video_dest = settings.videos_dir / "sample.mp4"
            shutil.copy2(SAMPLE_WITH_AUDIO, video_dest)
            ok, audio_path, err = extract_audio_from_video(video_dest, timeout=30.0)
            assert ok and audio_path is not None, f"Fixture audio extraction failed: {err}"
            yield audio_path
    manager.unload_model()


def _make_fake_model(segments_factory, language="en", language_probability=0.98, duration=1.5):
    model = MagicMock()

    def fake_transcribe(*args, **kwargs):
        info = SimpleNamespace(
            language=kwargs.get("language") or language,
            language_probability=1.0 if kwargs.get("language") else language_probability,
            duration=duration,
        )
        return segments_factory(), info

    model.transcribe.side_effect = fake_transcribe
    return model


def test_lazy_initialization_and_reuse():
    print("\n--- 1. Testing Lazy Model Initialization & Instance Reuse ---")
    with isolated_audio_fixture() as audio_path:
        manager = get_whisper_model_manager()
        assert manager.is_loaded is False, "Model must not be loaded before first transcription"

        fake_model = _make_fake_model(
            lambda: iter([FakeSegment(0.0, 1.2, " Hello Clippora.", -0.21, 0.02)])
        )
        constructor_mock = MagicMock(return_value=fake_model)

        with patch("faster_whisper.WhisperModel", constructor_mock):
            res1 = transcribe_audio_file(audio_path)
            assert manager.is_loaded is True
            assert constructor_mock.call_count == 1
            # Verify CPU INT8 configuration
            call_kwargs = constructor_mock.call_args.kwargs
            assert call_kwargs["model_size_or_path"] == settings.whisper_model_size
            assert call_kwargs["device"] == "cpu"
            assert call_kwargs["compute_type"] == "int8"

            # Second request must reuse the same model instance
            res2 = transcribe_audio_file(audio_path)
            assert constructor_mock.call_count == 1, "Model should be reused, not reloaded"
            assert res1.segments == res2.segments
        print("  [PASS] Lazy loading and singleton model reuse verified (CPU INT8)")


def test_initialization_race_protection():
    print("\n--- 2. Testing Concurrent Initialization Race Protection ---")
    with isolated_audio_fixture() as audio_path:
        fake_model = _make_fake_model(
            lambda: iter([FakeSegment(0.0, 0.8, " Concurrent test.", -0.15, 0.01)])
        )
        init_calls = 0
        init_count_lock = threading.Lock()

        def slow_constructor(**kwargs):
            nonlocal init_calls
            time.sleep(0.05)
            with init_count_lock:
                init_calls += 1
            return fake_model

        with patch("faster_whisper.WhisperModel", side_effect=slow_constructor):
            with ThreadPoolExecutor(max_workers=6) as pool:
                results = list(pool.map(lambda _: transcribe_audio_file(audio_path), range(6)))

        assert len(results) == 6
        assert init_calls == 1, f"Expected exactly 1 model init under contention, got {init_calls}"
        print("  [PASS] Race protection verified across 6 concurrent callers (1 model init)")


def test_successful_transcription_and_timestamp_preservation():
    print("\n--- 3. Testing Successful Transcription, Timestamps & Processing Duration ---")
    with isolated_audio_fixture() as audio_path:
        expected_segments = [
            FakeSegment(0.12, 1.45, "  First segment verbatim.", -0.18, 0.03),
            FakeSegment(1.45, 2.98, " Second segment verbatim.", -0.25, 0.05),
        ]

        def slow_generator():
            for seg in expected_segments:
                time.sleep(0.02)
                yield seg

        fake_model = _make_fake_model(slow_generator, language="fr", language_probability=0.94, duration=3.0)

        with patch("faster_whisper.WhisperModel", return_value=fake_model):
            result = transcribe_audio_file(audio_path)

        assert result.has_speech is True
        assert result.metadata.detected_language == "fr"
        assert result.metadata.language_probability == 0.94
        assert result.metadata.audio_duration == 3.0
        assert result.metadata.processing_duration >= 0.03, "Processing duration must reflect generator consumption"
        assert len(result.segments) == 2

        # Exact timestamp and text preservation
        assert result.segments[0].start == 0.12
        assert result.segments[0].end == 1.45
        assert result.segments[0].text == "  First segment verbatim."
        assert result.segments[0].avg_logprob == -0.18
        assert result.segments[0].no_speech_prob == 0.03

        as_dict = result.to_dict()
        assert as_dict["metadata"]["detected_language"] == "fr"
        assert len(as_dict["segments"]) == 2
        print("  [PASS] Structured output, timestamps, and processing duration verified")


def test_language_detection_and_override():
    print("\n--- 4. Testing Auto Language Detection & Explicit Override ---")
    with isolated_audio_fixture() as audio_path:
        fake_model = _make_fake_model(
            lambda: iter([FakeSegment(0.0, 1.0, " Hola mundo.", -0.2, 0.01)]),
            language="en",
            language_probability=0.91,
        )

        with patch("faster_whisper.WhisperModel", return_value=fake_model):
            # Default: auto-detect (language=None)
            res_auto = transcribe_audio_file(audio_path)
            assert fake_model.transcribe.call_args.kwargs["language"] is None
            assert res_auto.metadata.detected_language == "en"

            # Explicit override
            res_es = transcribe_audio_file(audio_path, language="ES")
            assert fake_model.transcribe.call_args.kwargs["language"] == "es"
            assert res_es.metadata.detected_language == "es"

            # Unsupported language
            try:
                transcribe_audio_file(audio_path, language="klingon")
                assert False, "Unsupported language should raise UnsupportedLanguageError"
            except UnsupportedLanguageError:
                pass
        print("  [PASS] Auto-detection, explicit override, and unsupported language rejection verified")


def test_empty_transcript_handling():
    print("\n--- 5. Testing Empty Transcript Handling ---")
    with isolated_audio_fixture() as audio_path:
        fake_model = _make_fake_model(lambda: iter([]), language="en", language_probability=0.5, duration=2.0)

        with patch("faster_whisper.WhisperModel", return_value=fake_model):
            res = transcribe_audio_file(audio_path)
            assert res.has_speech is False
            assert res.segments == []
            assert res.metadata.audio_duration == 2.0

            try:
                transcribe_audio_file(audio_path, raise_on_empty=True)
                assert False, "Expected EmptyTranscriptError when raise_on_empty=True"
            except EmptyTranscriptError:
                pass
        print("  [PASS] Empty transcript handled gracefully and strict mode verified")


def test_audio_input_errors():
    print("\n--- 6. Testing Missing & Invalid Audio Input Errors ---")
    with isolated_audio_fixture() as audio_path:
        # Missing WAV
        missing = settings.audio_dir / "missing_audio.wav"
        try:
            transcribe_audio_file(missing)
            assert False, "Expected AudioValidationError for missing file"
        except AudioValidationError as e:
            assert "does not exist" in str(e).lower()

        # Path outside audio_dir
        outside = settings.videos_dir / "sample.mp4"
        try:
            transcribe_audio_file(outside)
            assert False, "Expected AudioValidationError for path outside audio_dir"
        except AudioValidationError as e:
            assert "outside" in str(e).lower()

        # Invalid WAV content
        corrupt_wav = settings.audio_dir / "corrupt.wav"
        corrupt_wav.write_bytes(b"not_a_wav_file")
        try:
            transcribe_audio_file(corrupt_wav)
            assert False, "Expected AudioValidationError for invalid WAV"
        except AudioValidationError as e:
            assert "invalid audio format" in str(e).lower()
            assert str(corrupt_wav) not in str(e), "Must not leak filesystem paths"
        print("  [PASS] Missing, external, and invalid WAV inputs rejected safely")


def test_model_init_and_execution_failures():
    print("\n--- 7. Testing Model Initialization & Transcription Failures ---")
    with isolated_audio_fixture() as audio_path:
        # Model download/init failure
        with patch("faster_whisper.WhisperModel", side_effect=RuntimeError("Download timeout at C:\\secret\\path")):
            try:
                transcribe_audio_file(audio_path)
                assert False, "Expected ModelInitializationError"
            except ModelInitializationError as e:
                assert "C:\\secret" not in str(e), "Internal path must be sanitized"

        # Runtime transcription failure
        failing_model = MagicMock()
        failing_model.transcribe.side_effect = RuntimeError("CTranslate2 decode error on /secret/file.wav")
        with patch("faster_whisper.WhisperModel", return_value=failing_model):
            try:
                transcribe_audio_file(audio_path)
                assert False, "Expected TranscriptionExecutionError"
            except TranscriptionExecutionError as e:
                assert "/secret/file.wav" not in str(e), "Internal path must be sanitized"
        print("  [PASS] Model init and runtime failures handled with sanitized errors")


def test_invalid_segment_timestamps():
    print("\n--- 8. Testing Invalid Segment Timestamps ---")
    with isolated_audio_fixture() as audio_path:
        for bad_seg in [
            FakeSegment(2.0, 1.0, "Backwards", -0.1, 0.0),
            FakeSegment(-0.5, 1.0, "Negative start", -0.1, 0.0),
            FakeSegment(math.nan, 1.0, "NaN start", -0.1, 0.0),
        ]:
            get_whisper_model_manager().unload_model()
            bad_model = _make_fake_model(lambda s=bad_seg: iter([s]))
            with patch("faster_whisper.WhisperModel", return_value=bad_model):
                try:
                    transcribe_audio_file(audio_path)
                    assert False, f"Expected TranscriptionExecutionError for {bad_seg}"
                except TranscriptionExecutionError as e:
                    assert "invalid segment timestamps" in str(e).lower()
        print("  [PASS] Invalid segment timestamps rejected")


def run_all_tests():
    print("==================================================")
    print("STARTING FASTER-WHISPER TRANSCRIPTION SERVICE TESTS")
    print("==================================================")
    test_lazy_initialization_and_reuse()
    test_initialization_race_protection()
    test_successful_transcription_and_timestamp_preservation()
    test_language_detection_and_override()
    test_empty_transcript_handling()
    test_audio_input_errors()
    test_model_init_and_execution_failures()
    test_invalid_segment_timestamps()
    print("==================================================")
    print("ALL 8 TRANSCRIPTION SERVICE TESTS PASSED!")
    print("==================================================")


if __name__ == "__main__":
    run_all_tests()
