"""
Bounded Parallel Chunked Transcription Orchestrator (Phase 8.2B).

Splits long WAV files into overlapping chunks, transcribes them using a bounded
ThreadPoolExecutor reusing the singleton Faster-Whisper model, tracks real
chunk-level progress, supports safe cancellation, cleans up temporary chunk
files, and merges results into a single global TranscriptionResult.
"""

from concurrent.futures import Future, ThreadPoolExecutor, as_completed
from dataclasses import asdict, dataclass
import logging
from pathlib import Path
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Union

from app.core.config import settings
from app.services.transcription.audio_chunker import (
    AudioChunk,
    AudioChunkingCancelledError,
    cleanup_chunk_dir,
    get_audio_duration_seconds,
    split_audio_into_chunks,
)
from app.services.transcription.model_manager import get_whisper_model_manager
from app.services.transcription.profiles import resolve_transcription_profile
from app.services.transcription.transcript_merger import (
    ChunkTranscriptionOutput,
    merge_chunk_transcripts,
)
from app.services.transcription_service import (
    ModelInitializationError,
    TranscriptionError,
    TranscriptionExecutionError,
    TranscriptionResult,
    transcribe_audio_file,
    validate_audio_input,
    validate_language_code,
)

logger = logging.getLogger(__name__)


class TranscriptionCancelledError(TranscriptionError):
    """Raised when a chunked transcription job is cancelled."""


@dataclass(frozen=True)
class ChunkProgressSnapshot:
    """Real-time chunk-level transcription progress."""

    total_chunks: int
    completed_chunks: int
    failed_chunks: int
    active_chunks: List[int]
    percentage: int
    status: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def transcribe_audio_chunked(
    audio_path: Union[str, Path],
    job_id: str,
    *,
    language: Optional[str] = None,
    chunk_duration: Optional[float] = None,
    overlap: Optional[float] = None,
    concurrency: Optional[int] = None,
    cancel_event: Optional[threading.Event] = None,
    progress_callback: Optional[Callable[[ChunkProgressSnapshot], None]] = None,
    on_chunks_planned: Optional[Callable[[int], None]] = None,
    on_chunk_completed: Optional[Callable[[ChunkTranscriptionOutput], None]] = None,
    priority_chunk_0_output: Optional[ChunkTranscriptionOutput] = None,
) -> tuple[TranscriptionResult, ChunkProgressSnapshot]:
    """
    Transcribe a validated 16 kHz mono WAV file using chunked bounded parallelism.

    - Reuses the singleton WhisperModel across all chunks (loads once before fan-out).
    - Fails the job if any required chunk fails (never returns an incomplete transcript as complete).
    - Cleans up the job-specific temporary chunk directory in all outcomes.
    """
    resolved_audio = validate_audio_input(audio_path)
    effective_language = validate_language_code(
        language if language is not None else settings.whisper_language
    )
    eff_chunk_dur = (
        chunk_duration
        if chunk_duration is not None
        else settings.transcription_chunk_duration_seconds
    )
    eff_overlap = (
        overlap
        if overlap is not None
        else settings.transcription_chunk_overlap_seconds
    )
    profile = resolve_transcription_profile(
        settings.transcription_profile,
        fallback_model_size=settings.whisper_model_size,
        fallback_compute_type=settings.whisper_compute_type,
        fallback_beam_size=settings.whisper_beam_size,
        fallback_best_of=settings.whisper_best_of,
        fallback_vad_filter=settings.whisper_vad_filter,
        fallback_condition_on_previous_text=settings.whisper_condition_on_previous_text,
        fallback_cpu_threads=settings.whisper_cpu_threads,
        fallback_chunk_concurrency=settings.transcription_chunk_concurrency,
    )
    eff_concurrency = max(
        1,
        concurrency
        if concurrency is not None
        else profile.chunk_concurrency,
    )

    total_audio_dur = get_audio_duration_seconds(resolved_audio)

    # Pre-load the singleton model once before spawning chunk worker threads
    try:
        get_whisper_model_manager().get_model()
    except Exception as exc:
        raise ModelInitializationError(str(exc) or "Failed to initialize Whisper model.") from exc

    if cancel_event is not None and cancel_event.is_set():
        raise TranscriptionCancelledError("Transcription cancelled before chunking.")

    t_start = time.perf_counter()
    job_chunk_dir: Optional[Path] = None

    try:
        job_chunk_dir, chunks = split_audio_into_chunks(
            audio_path=resolved_audio,
            job_id=job_id,
            total_duration=total_audio_dur,
            chunk_duration=eff_chunk_dur,
            overlap=eff_overlap,
            cancel_event=cancel_event,
        )

        total_chunks = len(chunks)
        if on_chunks_planned is not None:
            try:
                on_chunks_planned(total_chunks)
            except Exception:
                pass
        state_lock = threading.Lock()
        completed_count = 0
        failed_count = 0
        active_indices: set[int] = set()
        outputs: List[ChunkTranscriptionOutput] = []
        chunk_errors: List[str] = []

        def _emit_progress(status_str: str) -> ChunkProgressSnapshot:
            with state_lock:
                pct = int((completed_count / max(1, total_chunks)) * 100)
                snap = ChunkProgressSnapshot(
                    total_chunks=total_chunks,
                    completed_chunks=completed_count,
                    failed_chunks=failed_count,
                    active_chunks=sorted(active_indices),
                    percentage=pct,
                    status=status_str,
                )
            if progress_callback is not None:
                try:
                    progress_callback(snap)
                except Exception:
                    pass
            return snap

        _emit_progress("processing")

        def _run_chunk(chunk: AudioChunk) -> ChunkTranscriptionOutput:
            if cancel_event is not None and cancel_event.is_set():
                raise TranscriptionCancelledError("Transcription cancelled.")
            with state_lock:
                active_indices.add(chunk.chunk_index)
            _emit_progress("processing")
            try:
                res = transcribe_audio_file(
                    audio_path=chunk.file_path,
                    language=effective_language,
                    raise_on_empty=False,
                )
                return ChunkTranscriptionOutput(
                    chunk_index=chunk.chunk_index,
                    chunk_start=chunk.start_time,
                    chunk_end=chunk.end_time,
                    result=res,
                )
            finally:
                with state_lock:
                    active_indices.discard(chunk.chunk_index)

        remaining_chunks: List[AudioChunk] = list(chunks)

        # Phase 9.2: Prioritize Chunk 0 (reuse if pre-transcribed, otherwise run first)
        if remaining_chunks and remaining_chunks[0].chunk_index == 0:
            chunk_0 = remaining_chunks.pop(0)
            if priority_chunk_0_output is not None:
                with state_lock:
                    outputs.append(priority_chunk_0_output)
                    completed_count += 1
                _emit_progress("processing")
            else:
                try:
                    out0 = _run_chunk(chunk_0)
                    with state_lock:
                        outputs.append(out0)
                        completed_count += 1
                    if on_chunk_completed is not None:
                        try:
                            on_chunk_completed(out0)
                        except Exception:
                            logger.exception("on_chunk_completed callback error for job %s", job_id)
                    _emit_progress("processing")
                except TranscriptionCancelledError:
                    _emit_progress("cancelled")
                    raise
                except Exception as exc:
                    with state_lock:
                        failed_count += 1
                        chunk_errors.append(f"chunk {chunk_0.chunk_index}: {exc}")
                    _emit_progress("processing")

        workers = min(eff_concurrency, max(1, len(remaining_chunks)))
        if remaining_chunks:
            with ThreadPoolExecutor(
                max_workers=workers,
                thread_name_prefix=f"clippora-chunk-{job_id[:8]}",
            ) as executor:
                future_map: Dict[Future[ChunkTranscriptionOutput], AudioChunk] = {
                    executor.submit(_run_chunk, ch): ch for ch in remaining_chunks
                }
                for fut in as_completed(future_map):
                    ch = future_map[fut]
                    if cancel_event is not None and cancel_event.is_set():
                        for pending in future_map:
                            pending.cancel()
                        _emit_progress("cancelled")
                        raise TranscriptionCancelledError("Transcription cancelled during processing.")
                    try:
                        out = fut.result()
                        with state_lock:
                            outputs.append(out)
                            completed_count += 1
                        if on_chunk_completed is not None:
                            try:
                                on_chunk_completed(out)
                            except Exception:
                                logger.exception("on_chunk_completed callback error for job %s", job_id)
                        _emit_progress("processing")
                    except TranscriptionCancelledError:
                        _emit_progress("cancelled")
                        raise
                    except Exception as exc:
                        with state_lock:
                            failed_count += 1
                            chunk_errors.append(f"chunk {ch.chunk_index}: {exc}")
                        _emit_progress("processing")

        if failed_count > 0 or len(outputs) != total_chunks:
            final_snap = _emit_progress("failed")
            logger.warning(
                "Chunked transcription job %s incomplete: %d/%d failed (%s)",
                job_id,
                failed_count,
                total_chunks,
                "; ".join(chunk_errors[:3]),
            )
            raise TranscriptionExecutionError(
                f"Chunked transcription failed ({failed_count}/{total_chunks} chunks failed): "
                + "; ".join(chunk_errors[:2])
            )

        total_proc = time.perf_counter() - t_start
        merged = merge_chunk_transcripts(
            outputs,
            total_processing_duration=total_proc,
        )
        final_snap = _emit_progress("completed")
        logger.info(
            "Chunked transcription completed: job_id=%s chunks=%d concurrency=%d duration=%.2fs",
            job_id,
            total_chunks,
            workers,
            total_proc,
        )
        return merged, final_snap

    except AudioChunkingCancelledError as exc:
        raise TranscriptionCancelledError(str(exc)) from exc
    finally:
        cleanup_chunk_dir(job_chunk_dir)
