"""
Automated Tests for Phase 8.2C: Transcription Engine Optimization & Profiles.

Covers:
- Configuration profiles (fast, balanced, accurate, custom, invalid)
- Safe CPU thread clamping against os.cpu_count()
- Lazy singleton model reuse under concurrent access
- unload_model() full state reset & initialization error reporting
- Silent audio produces zero fabricated transcript segments
- Compatibility with chunked transcription & API contracts
"""

import os
import shutil
import subprocess
import sys
import tempfile
import threading
from pathlib import Path
from unittest.mock import MagicMock, patch

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

_tmp_dir = tempfile.mkdtemp(prefix="clippora_prof_tests_")
os.environ["STORAGE_DIR"] = _tmp_dir

from app.core.config import settings  # noqa: E402
from app.services.transcription.model_manager import get_whisper_model_manager  # noqa: E402
from app.services.transcription.profiles import (  # noqa: E402
    TranscriptionProfileName,
    detect_recommended_profile,
    resolve_transcription_profile,
)
from app.services.transcription_service import transcribe_audio_file  # noqa: E402


def test_profile_resolution_and_clamping() -> None:
    fast = resolve_transcription_profile("fast")
    assert fast.name == TranscriptionProfileName.FAST
    assert fast.model_size == "tiny"
    assert fast.compute_type == "int8"

    bal = resolve_transcription_profile("balanced")
    assert bal.name == TranscriptionProfileName.BALANCED
    assert bal.model_size == "base"
    assert bal.beam_size == 1
    assert bal.vad_filter is True
    assert bal.condition_on_previous_text is True

    acc = resolve_transcription_profile("accurate")
    assert acc.name == TranscriptionProfileName.ACCURATE
    assert acc.model_size == "small"
    assert acc.beam_size == 2
    assert acc.best_of == 2

    cust = resolve_transcription_profile(
        "custom",
        fallback_model_size="base",
        fallback_cpu_threads=999,
        fallback_chunk_concurrency=2,
    )
    assert cust.name == TranscriptionProfileName.CUSTOM
    cpus = max(1, os.cpu_count() or 4)
    assert cust.cpu_threads * cust.chunk_concurrency <= cpus

    assert detect_recommended_profile() == TranscriptionProfileName.BALANCED

    raised = False
    try:
        resolve_transcription_profile("nonexistent")
    except ValueError:
        raised = True
    assert raised
    print("  [PASS] test_profile_resolution_and_clamping")


def test_concurrent_singleton_model_reuse_and_unload() -> None:
    mgr = get_whisper_model_manager()
    mgr.unload_model()
    assert not mgr.is_loaded

    init_count = 0
    init_lock = threading.Lock()

    class FakeWhisperModel:
        def __init__(self, **kwargs):
            nonlocal init_count
            with init_lock:
                init_count += 1

    with patch("faster_whisper.WhisperModel", side_effect=FakeWhisperModel):
        results = []
        errors = []

        def _worker():
            try:
                results.append(mgr.get_model())
            except Exception as exc:
                errors.append(exc)

        threads = [threading.Thread(target=_worker) for _ in range(6)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert not errors
        assert len(results) == 6
        assert init_count == 1
        assert all(r is results[0] for r in results)
        assert mgr.is_loaded

    mgr.unload_model()
    assert not mgr.is_loaded
    assert mgr._loaded_cpu_threads is None
    print("  [PASS] test_concurrent_singleton_model_reuse_and_unload")


def test_model_init_failure_reporting() -> None:
    mgr = get_whisper_model_manager()
    mgr.unload_model()

    with patch("faster_whisper.WhisperModel", side_effect=RuntimeError("Simulated download timeout")):
        msg = ""
        try:
            mgr.get_model()
        except RuntimeError as exc:
            msg = str(exc)
        assert "Failed to download Faster-Whisper model" in msg
    mgr.unload_model()
    print("  [PASS] test_model_init_failure_reporting")


def test_silent_audio_no_fabricated_speech() -> None:
    settings.init_storage()
    cached_models = BACKEND_ROOT / "storage" / "models"
    if cached_models.exists():
        shutil.copytree(cached_models, settings.storage_dir / "models", dirs_exist_ok=True)

    silent_wav = settings.audio_dir / "silent_5s.wav"
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-f", "lavfi", "-i", "anullsrc=r=16000:cl=mono",
            "-t", "5", "-acodec", "pcm_s16le", str(silent_wav),
        ],
        check=True,
    )
    res = transcribe_audio_file(silent_wav, raise_on_empty=False)
    assert res.has_speech is False
    assert len(res.segments) == 0
    silent_wav.unlink(missing_ok=True)
    get_whisper_model_manager().unload_model()
    print("  [PASS] test_silent_audio_no_fabricated_speech")


def test_profile_settings_forwarded_to_transcribe_and_chunked() -> None:
    from types import SimpleNamespace
    from app.services.transcription.chunked_transcriber import transcribe_audio_chunked

    settings.init_storage()
    wav = settings.audio_dir / "tone_12s.wav"
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-f", "lavfi", "-i", "sine=frequency=440:duration=12",
            "-acodec", "pcm_s16le", "-ac", "1", "-ar", "16000", str(wav),
        ],
        check=True,
    )

    recorded_transcribe_kwargs = []
    fake_model = MagicMock()

    def fake_transcribe(*args, **kwargs):
        recorded_transcribe_kwargs.append(kwargs)
        info = SimpleNamespace(language="en", language_probability=0.99, duration=6.0)
        return iter([SimpleNamespace(start=0.0, end=1.0, text=" Hello.", avg_logprob=-0.1, no_speech_prob=0.01)]), info

    fake_model.transcribe.side_effect = fake_transcribe
    mgr = get_whisper_model_manager()
    mgr.unload_model()

    orig_profile = settings.transcription_profile
    try:
        settings.transcription_profile = "accurate"
        with patch("faster_whisper.WhisperModel", return_value=fake_model) as ctor_mock:
            res, snap = transcribe_audio_chunked(
                wav, job_id="prof_chunk_1", chunk_duration=6.0, overlap=1.0
            )
            assert snap.total_chunks == 2
            assert snap.completed_chunks == 2
            assert snap.failed_chunks == 0
            assert ctor_mock.call_count == 1
            assert ctor_mock.call_args.kwargs["model_size_or_path"] == "small"
            assert ctor_mock.call_args.kwargs["compute_type"] == "int8"
            assert len(recorded_transcribe_kwargs) == 2
            for kw in recorded_transcribe_kwargs:
                assert kw["beam_size"] == 2
                assert kw["best_of"] == 2
                assert kw["vad_filter"] is True
                assert kw["condition_on_previous_text"] is True
    finally:
        settings.transcription_profile = orig_profile
        mgr.unload_model()
        wav.unlink(missing_ok=True)
    print("  [PASS] test_profile_settings_forwarded_to_transcribe_and_chunked")


def main() -> None:
    print("=" * 60)
    print("STARTING PHASE 8.2C TRANSCRIPTION OPTIMIZATION TESTS")
    print("=" * 60)
    try:
        test_profile_resolution_and_clamping()
        test_concurrent_singleton_model_reuse_and_unload()
        test_model_init_failure_reporting()
        test_silent_audio_no_fabricated_speech()
        test_profile_settings_forwarded_to_transcribe_and_chunked()
        print("=" * 60)
        print("ALL PHASE 8.2C TRANSCRIPTION OPTIMIZATION TESTS PASSED!")
        print("=" * 60)
    finally:
        shutil.rmtree(_tmp_dir, ignore_errors=True)


if __name__ == "__main__":
    main()
