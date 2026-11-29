"""
Automated Tests for Phase 8.2B: Chunked & Parallel Transcription.

Covers:
1. Audio chunk creation
2. Correct chunk timestamps
3. Chunk overlap
4. Timestamp offset conversion
5. Duplicate transcript boundary removal (while preserving legitimate repeats)
6. Chronological transcript merging
7. Bounded concurrency & singleton model reuse
8. Individual chunk failure handling
9. Cancellation
10. Temporary file cleanup
"""

import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from unittest.mock import MagicMock, patch

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

_tmp_dir = tempfile.mkdtemp(prefix="clippora_chunk_tests_")
os.environ["STORAGE_DIR"] = _tmp_dir

from app.core.config import settings  # noqa: E402
from app.services.transcription.audio_chunker import (  # noqa: E402
    compute_chunk_windows,
    get_audio_duration_seconds,
    split_audio_into_chunks,
)
from app.services.transcription.chunked_transcriber import (  # noqa: E402
    ChunkProgressSnapshot,
    TranscriptionCancelledError,
    transcribe_audio_chunked,
)
from app.services.transcription.transcript_merger import (  # noqa: E402
    ChunkTranscriptionOutput,
    merge_chunk_transcripts,
)
from app.services.transcription_service import (  # noqa: E402
    TranscriptMetadata,
    TranscriptSegment,
    TranscriptionExecutionError,
    TranscriptionResult,
)


def _make_wav(dest: Path, duration_sec: float) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-f", "lavfi", "-i", f"sine=frequency=440:duration={duration_sec}",
            "-acodec", "pcm_s16le", "-ac", "1", "-ar", "16000",
            str(dest),
        ],
        check=True,
    )


def test_chunk_windows_and_overlap() -> None:
    # 10 min (600s) with 300s chunks and 3s overlap -> 2 chunks
    w10 = compute_chunk_windows(600.0, chunk_duration=300.0, overlap=3.0)
    assert len(w10) == 2
    assert w10[0] == (0, 0.0, 303.0, 0.0, 3.0)
    assert w10[1] == (1, 300.0, 600.0, 3.0, 0.0)

    # 2 hours (7200s) -> 24 chunks
    w120 = compute_chunk_windows(7200.0, chunk_duration=300.0, overlap=3.0)
    assert len(w120) == 24
    assert w120[0][1] == 0.0 and w120[0][2] == 303.0
    assert w120[-1][1] == 6900.0 and w120[-1][2] == 7200.0
    print("  [PASS] test_chunk_windows_and_overlap")


def test_audio_chunk_creation_and_cleanup() -> None:
    settings.init_storage()
    wav = settings.audio_dir / "test_split_25s.wav"
    _make_wav(wav, 25.0)
    job_dir, chunks = split_audio_into_chunks(
        wav, job_id="split1", total_duration=25.0, chunk_duration=10.0, overlap=2.0
    )
    assert len(chunks) == 3
    assert chunks[0].start_time == 0.0 and chunks[0].end_time == 12.0
    assert chunks[1].start_time == 10.0 and chunks[1].end_time == 22.0
    assert chunks[2].start_time == 20.0 and chunks[2].end_time == 25.0
    for ch in chunks:
        assert ch.file_path.is_file()
        assert get_audio_duration_seconds(ch.file_path) > 4.0

    from app.services.transcription.audio_chunker import cleanup_chunk_dir
    cleanup_chunk_dir(job_dir)
    assert not job_dir.exists()
    wav.unlink(missing_ok=True)
    print("  [PASS] test_audio_chunk_creation_and_cleanup")


def test_transcript_merge_offsets_dedup_and_repeats() -> None:
    c0 = ChunkTranscriptionOutput(
        chunk_index=0,
        chunk_start=0.0,
        chunk_end=12.0,
        result=TranscriptionResult(
            metadata=TranscriptMetadata("en", 0.98, 12.0, 1.0),
            segments=[
                TranscriptSegment(1.0, 4.0, "Hello everyone welcome", -0.2, 0.01),
                TranscriptSegment(9.5, 11.8, "This is the key point", -0.2, 0.01),
            ],
            has_speech=True,
        ),
    )
    c1 = ChunkTranscriptionOutput(
        chunk_index=1,
        chunk_start=10.0,
        chunk_end=22.0,
        result=TranscriptionResult(
            metadata=TranscriptMetadata("en", 0.99, 12.0, 1.0),
            segments=[
                # Duplicate from overlap [10.0, 12.0]
                TranscriptSegment(0.0, 1.9, "This is the key point", -0.2, 0.01),
                # Legitimate repeated phrase later in video (outside overlap)
                TranscriptSegment(5.0, 8.0, "This is the key point", -0.2, 0.01),
            ],
            has_speech=True,
        ),
    )
    merged = merge_chunk_transcripts([c1, c0])  # out-of-order input to test sorting
    assert merged.has_speech is True
    assert merged.metadata.detected_language == "en"
    assert merged.metadata.audio_duration == 22.0
    texts = [s.text for s in merged.segments]
    assert texts == [
        "Hello everyone welcome",
        "This is the key point",
        "This is the key point",  # legitimate later repeat preserved!
    ]
    assert merged.segments[0].start == 1.0
    assert merged.segments[1].start == 9.5
    assert merged.segments[2].start == 15.0 and merged.segments[2].end == 18.0
    for i in range(1, len(merged.segments)):
        assert merged.segments[i].start >= merged.segments[i - 1].end
    print("  [PASS] test_transcript_merge_offsets_dedup_and_repeats")


def test_bounded_concurrency_progress_and_cleanup() -> None:
    settings.init_storage()
    wav = settings.audio_dir / "test_conc_25s.wav"
    _make_wav(wav, 25.0)

    active_now = 0
    max_active_seen = 0
    lock = threading.Lock()
    snapshots: list[ChunkProgressSnapshot] = []

    def fake_transcribe(audio_path, language=None, raise_on_empty=False, **kwargs):
        nonlocal active_now, max_active_seen
        with lock:
            active_now += 1
            max_active_seen = max(max_active_seen, active_now)
        time.sleep(0.05)
        with lock:
            active_now -= 1
        return TranscriptionResult(
            metadata=TranscriptMetadata("en", 0.95, 10.0, 0.05),
            segments=[TranscriptSegment(0.5, 2.5, f"speech from {Path(audio_path).name}", -0.2, 0.01)],
            has_speech=True,
        )

    mock_mgr = MagicMock()
    mock_mgr.get_model.return_value = object()

    with patch("app.services.transcription.chunked_transcriber.get_whisper_model_manager", return_value=mock_mgr), \
         patch("app.services.transcription.chunked_transcriber.transcribe_audio_file", side_effect=fake_transcribe):
        res, final_snap = transcribe_audio_chunked(
            wav,
            job_id="conc1",
            chunk_duration=10.0,
            overlap=2.0,
            concurrency=2,
            progress_callback=snapshots.append,
        )

    assert mock_mgr.get_model.call_count == 1  # Singleton loaded once, not per chunk!
    assert max_active_seen <= 2
    assert final_snap.total_chunks == 3
    assert final_snap.completed_chunks == 3
    assert final_snap.failed_chunks == 0
    assert final_snap.percentage == 100
    assert final_snap.status == "completed"
    assert len(res.segments) == 3
    # Verify temp chunk dir cleaned up
    leftover = [p for p in settings.audio_dir.iterdir() if p.is_dir() and "conc1" in p.name]
    assert leftover == []
    wav.unlink(missing_ok=True)
    print("  [PASS] test_bounded_concurrency_progress_and_cleanup")


def test_chunk_failure_and_cancellation() -> None:
    settings.init_storage()
    wav = settings.audio_dir / "test_fail_25s.wav"
    _make_wav(wav, 25.0)
    mock_mgr = MagicMock()
    mock_mgr.get_model.return_value = object()

    def failing_transcribe(audio_path, **kwargs):
        if "chunk_0001" in str(audio_path):
            raise RuntimeError("Simulated chunk decode failure")
        return TranscriptionResult(
            metadata=TranscriptMetadata("en", 0.95, 10.0, 0.05),
            segments=[],
            has_speech=False,
        )

    with patch("app.services.transcription.chunked_transcriber.get_whisper_model_manager", return_value=mock_mgr), \
         patch("app.services.transcription.chunked_transcriber.transcribe_audio_file", side_effect=failing_transcribe):
        raised = False
        try:
            transcribe_audio_chunked(wav, job_id="fail1", chunk_duration=10.0, overlap=2.0, concurrency=2)
        except TranscriptionExecutionError:
            raised = True
        assert raised, "Expected TranscriptionExecutionError when a chunk fails"

    leftover_fail = [p for p in settings.audio_dir.iterdir() if p.is_dir() and "fail1" in p.name]
    assert leftover_fail == []

    # Cancellation test
    cancel_evt = threading.Event()
    cancel_evt.set()
    with patch("app.services.transcription.chunked_transcriber.get_whisper_model_manager", return_value=mock_mgr):
        cancelled = False
        try:
            transcribe_audio_chunked(wav, job_id="canc1", chunk_duration=10.0, overlap=2.0, cancel_event=cancel_evt)
        except TranscriptionCancelledError:
            cancelled = True
        assert cancelled, "Expected TranscriptionCancelledError"

    leftover_canc = [p for p in settings.audio_dir.iterdir() if p.is_dir() and "canc1" in p.name]
    assert leftover_canc == []
    wav.unlink(missing_ok=True)
    print("  [PASS] test_chunk_failure_and_cancellation")


def main() -> None:
    print("=" * 60)
    print("STARTING PHASE 8.2B CHUNKED TRANSCRIPTION TEST SUITE")
    print("=" * 60)
    try:
        test_chunk_windows_and_overlap()
        test_audio_chunk_creation_and_cleanup()
        test_transcript_merge_offsets_dedup_and_repeats()
        test_bounded_concurrency_progress_and_cleanup()
        test_chunk_failure_and_cancellation()
        print("=" * 60)
        print("ALL PHASE 8.2B CHUNKED TRANSCRIPTION TESTS PASSED!")
        print("=" * 60)
    finally:
        shutil.rmtree(_tmp_dir, ignore_errors=True)


if __name__ == "__main__":
    main()
