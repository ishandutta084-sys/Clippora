"""
Audio Chunking Service for Long-Video Transcription (Phase 8.2B).

Splits 16 kHz mono pcm_s16le WAV files into fixed-duration overlapping chunks
using FFmpeg disk-to-disk seeking so multi-hour audio is never loaded into RAM.
"""

from dataclasses import dataclass
import json
import logging
from pathlib import Path
import shutil
import subprocess
import threading
from typing import List, Optional, Tuple
import uuid

from app.core.config import settings
from app.services.audio_service import sanitize_ffmpeg_error, verify_audio_file

logger = logging.getLogger(__name__)


class AudioChunkingError(Exception):
    """Raised when audio chunking fails or is cancelled."""


class AudioChunkingCancelledError(AudioChunkingError):
    """Raised when chunking is aborted due to job cancellation."""


@dataclass(frozen=True)
class AudioChunk:
    """Metadata and file location for a single extracted audio chunk."""

    chunk_index: int
    file_path: Path
    start_time: float
    end_time: float
    overlap_leading: float
    overlap_trailing: float

    @property
    def duration(self) -> float:
        return round(max(0.0, self.end_time - self.start_time), 4)


def get_audio_duration_seconds(audio_path: Path, timeout: float = 15.0) -> float:
    """Probe total audio duration in seconds via FFprobe."""
    ffprobe_bin = shutil.which("ffprobe")
    if not ffprobe_bin:
        raise AudioChunkingError("FFprobe executable not found in PATH.")

    cmd = [
        ffprobe_bin,
        "-v", "quiet",
        "-print_format", "json",
        "-show_format",
        str(audio_path),
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, shell=False)
        if proc.returncode != 0:
            raise AudioChunkingError(
                f"FFprobe failed inspecting audio duration: {sanitize_ffmpeg_error(proc.stderr, [audio_path])}"
            )
        data = json.loads(proc.stdout)
        dur = float(data.get("format", {}).get("duration", 0.0) or 0.0)
        if dur <= 0.0:
            raise AudioChunkingError("Audio duration is zero or invalid.")
        return dur
    except AudioChunkingError:
        raise
    except Exception as exc:
        raise AudioChunkingError(f"Failed to determine audio duration: {exc}") from exc


def compute_chunk_windows(
    total_duration: float,
    chunk_duration: float = 300.0,
    overlap: float = 3.0,
) -> List[Tuple[int, float, float, float, float]]:
    """
    Compute deterministic (chunk_index, start_time, end_time, overlap_leading, overlap_trailing)
    windows covering [0, total_duration].

    Adjacent chunks overlap by `overlap` seconds at [k * chunk_duration, k * chunk_duration + overlap].
    """
    if total_duration <= 0.0:
        raise ValueError("total_duration must be positive.")
    if chunk_duration <= 0.0:
        raise ValueError("chunk_duration must be positive.")
    if overlap < 0.0 or overlap >= chunk_duration:
        raise ValueError("overlap must be >= 0 and < chunk_duration.")

    if total_duration <= chunk_duration + overlap:
        return [(0, 0.0, round(total_duration, 4), 0.0, 0.0)]

    windows: List[Tuple[int, float, float, float, float]] = []
    idx = 0
    cursor = 0.0

    while cursor < total_duration:
        raw_end = cursor + chunk_duration + overlap
        # If remaining audio after this chunk's core would be <= overlap, extend this chunk to the end
        if total_duration - (cursor + chunk_duration) <= overlap:
            end_t = total_duration
            trailing = 0.0
        else:
            end_t = min(total_duration, raw_end)
            trailing = overlap if end_t < total_duration else 0.0

        leading = overlap if idx > 0 else 0.0
        windows.append((idx, round(cursor, 4), round(end_t, 4), round(leading, 4), round(trailing, 4)))

        if end_t >= total_duration:
            break
        cursor += chunk_duration
        idx += 1

    return windows


def cleanup_chunk_dir(job_dir: Optional[Path]) -> None:
    """Safely remove a job-specific temporary chunk directory inside settings.audio_dir."""
    if job_dir is None:
        return
    try:
        allowed_audio_dir = settings.audio_dir.resolve()
        resolved = job_dir.resolve()
        if resolved != allowed_audio_dir and resolved.is_relative_to(allowed_audio_dir):
            shutil.rmtree(resolved, ignore_errors=True)
    except Exception as exc:
        logger.debug("Chunk directory cleanup skipped: %s", exc)


def split_audio_into_chunks(
    audio_path: Path,
    job_id: str,
    *,
    total_duration: Optional[float] = None,
    chunk_duration: Optional[float] = None,
    overlap: Optional[float] = None,
    cancel_event: Optional[threading.Event] = None,
) -> Tuple[Path, List[AudioChunk]]:
    """
    Split a validated 16 kHz mono WAV file into overlapping chunk WAVs inside a
    job-specific directory under `settings.audio_dir`.

    Returns:
        (job_chunk_dir, list_of_AudioChunk)
    """
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        raise AudioChunkingError("FFmpeg executable not found in PATH.")

    allowed_audio_dir = settings.audio_dir.resolve()
    resolved_audio = audio_path.resolve(strict=True)
    if not resolved_audio.is_relative_to(allowed_audio_dir):
        raise AudioChunkingError("Source audio path is outside configured audio storage.")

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
    eff_duration = (
        total_duration
        if total_duration is not None and total_duration > 0.0
        else get_audio_duration_seconds(resolved_audio)
    )

    windows = compute_chunk_windows(
        total_duration=eff_duration,
        chunk_duration=eff_chunk_dur,
        overlap=eff_overlap,
    )

    job_dir = (allowed_audio_dir / f"chunks_{job_id}_{uuid.uuid4().hex[:8]}").resolve()
    job_dir.mkdir(parents=True, exist_ok=True)

    chunks: List[AudioChunk] = []
    try:
        for idx, start_t, end_t, lead, trail in windows:
            if cancel_event is not None and cancel_event.is_set():
                raise AudioChunkingCancelledError("Audio chunking cancelled.")

            dur_t = round(end_t - start_t, 4)
            chunk_path = job_dir / f"chunk_{idx:04d}.wav"
            cmd = [
                ffmpeg_bin,
                "-nostdin",
                "-y",
                "-v", "error",
                "-ss", f"{start_t:.4f}",
                "-i", str(resolved_audio),
                "-t", f"{dur_t:.4f}",
                "-acodec", "pcm_s16le",
                "-ac", "1",
                "-ar", "16000",
                "-f", "wav",
                str(chunk_path),
            ]
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=max(30.0, settings.ffmpeg_audio_timeout_seconds),
                shell=False,
            )
            if proc.returncode != 0 or not chunk_path.is_file():
                err = sanitize_ffmpeg_error(proc.stderr, [resolved_audio, chunk_path])
                raise AudioChunkingError(f"Failed creating audio chunk {idx}: {err}")

            valid, v_err = verify_audio_file(chunk_path, timeout=10.0)
            if not valid:
                raise AudioChunkingError(f"Audio chunk {idx} failed WAV verification: {v_err}")

            chunks.append(
                AudioChunk(
                    chunk_index=idx,
                    file_path=chunk_path,
                    start_time=start_t,
                    end_time=end_t,
                    overlap_leading=lead,
                    overlap_trailing=trail,
                )
            )
        return job_dir, chunks
    except Exception:
        cleanup_chunk_dir(job_dir)
        raise
