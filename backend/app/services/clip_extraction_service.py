"""
Timestamp-Based Clip Extraction Service for Clippora (Phase 5, Task 5.2).

Extracts individual MP4 clips from uploaded source videos using validated
Phase 4 candidate timestamps, FFmpeg input-seeking + frame-accurate re-encoding,
FFprobe output validation, and SQLite clip persistence.
"""

import logging
import math
import shutil
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from pydantic import BaseModel

from app.core.config import settings
from app.db.database import (
    create_clip_record,
    get_video_by_id,
    update_clip_record,
)
from app.services.moment_detection.models import MomentCandidate
from app.services.rendering_service import (
    FFmpegNotFoundError,
    FFprobeNotFoundError,
    RenderingError,
    cleanup_rendered_file,
    execute_ffmpeg_command,
    generate_rendered_filename,
    is_ffmpeg_available,
    is_ffprobe_available,
    sanitize_rendering_error,
)
from app.services.video_metadata import extract_video_metadata

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Custom Exceptions
# ---------------------------------------------------------------------------

class ClipExtractionError(RenderingError):
    """Base exception for timestamp-based clip extraction failures."""
    pass


class InvalidTimestampError(ClipExtractionError):
    """Raised when start/end timestamps are invalid or exceed source video duration."""
    pass


class SourceVideoNotFoundError(ClipExtractionError):
    """Raised when the source video record does not exist in the database."""
    pass


class SourceFileNotFoundError(ClipExtractionError):
    """Raised when the source video file is missing from managed storage."""
    pass


class CorruptSourceVideoError(ClipExtractionError):
    """Raised when the source video cannot be probed or lacks a valid video stream."""
    pass


class InsufficientDiskSpaceError(ClipExtractionError):
    """Raised when free disk space is below the configured safety threshold."""
    pass


class ClipValidationError(ClipExtractionError):
    """Raised when an extracted clip fails post-render FFprobe or file validation."""
    pass


# ---------------------------------------------------------------------------
# Result Model
# ---------------------------------------------------------------------------

class ClipExtractionResult(BaseModel):
    """Structured result of a completed timestamp-based clip extraction."""

    clip_id: str
    video_id: str
    candidate_id: str
    start_time: float
    end_time: float
    requested_duration: float
    actual_duration: float
    stored_filename: str
    output_path: Path
    file_size: int
    has_audio: bool
    status: str
    created_at: Optional[str] = None


# ---------------------------------------------------------------------------
# FFmpeg Argument Builder
# ---------------------------------------------------------------------------

def build_extraction_ffmpeg_args(
    source_path: Path,
    output_path: Path,
    start_time: float,
    duration: float,
    has_audio: bool,
) -> List[str]:
    """
    Build FFmpeg arguments for frame-accurate timestamp extraction.

    Seeking Strategy:
    - Places `-ss <start_time>` BEFORE `-i <source_path>` (input seeking) to jump
      quickly to the nearest preceding keyframe, then decodes and re-encodes
      (`libx264` + `aac`) with `-t <duration>` and `-avoid_negative_ts make_zero`.
    - Unlike `-c copy`, re-encoding ensures frame-accurate start/end boundaries
      without keyframe-snap drift and maintains tight A/V synchronization.
    """
    args: List[str] = [
        "-y",
        "-ss", f"{start_time:.3f}",
        "-i", str(source_path),
        "-t", f"{duration:.3f}",
        "-map", "0:v:0",
    ]

    if has_audio:
        args.extend(["-map", "0:a:0"])
    else:
        args.append("-an")

    args.extend([
        "-c:v", settings.rendering_video_codec,
        "-pix_fmt", settings.rendering_pixel_format,
        "-preset", settings.rendering_preset,
    ])

    if has_audio:
        args.extend([
            "-c:a", settings.rendering_audio_codec,
            "-af", "aresample=async=1:first_pts=0",
        ])

    args.extend([
        "-avoid_negative_ts", "make_zero",
        "-movflags", "+faststart",
        str(output_path),
    ])
    return args


# ---------------------------------------------------------------------------
# Output Validation via FFprobe
# ---------------------------------------------------------------------------

def validate_extracted_clip(
    output_path: Path,
    requested_duration: float,
    expect_audio: bool,
    *,
    tolerance: Optional[float] = None,
) -> Dict[str, Any]:
    """
    Validate an extracted MP4 clip using filesystem checks and FFprobe.

    Checks:
    - Output file exists and size > 0 bytes
    - Valid MP4 container (`format_name` contains `mp4`)
    - Valid video stream present (`video_codec`, `width > 0`, `height > 0`)
    - Audio stream presence matches `expect_audio`
    - Extracted duration is within `tolerance` seconds of `requested_duration`
    """
    if not output_path.exists() or not output_path.is_file():
        raise ClipValidationError("Extracted clip file is missing from disk.")

    file_size = output_path.stat().st_size
    if file_size <= 0:
        raise ClipValidationError("Extracted clip file is empty (0 bytes).")

    if not is_ffprobe_available():
        raise FFprobeNotFoundError("FFprobe executable not found for clip validation.")

    success, meta, err_msg = extract_video_metadata(
        output_path, timeout=settings.ffprobe_timeout_seconds
    )
    if not success or not meta:
        raise ClipValidationError(
            f"FFprobe validation failed for extracted clip: {err_msg or 'unknown error'}"
        )

    format_name = (meta.get("format_name") or "").lower()
    if "mp4" not in format_name:
        raise ClipValidationError(
            f"Extracted clip container is not valid MP4 (got '{format_name}')."
        )

    if not meta.get("video_codec") or not meta.get("width") or not meta.get("height"):
        raise ClipValidationError("Extracted clip is missing a valid video stream.")

    out_has_audio = meta.get("audio_codec") is not None
    if expect_audio and not out_has_audio:
        raise ClipValidationError(
            "Extracted clip is missing expected audio stream present in source video."
        )
    if not expect_audio and out_has_audio:
        raise ClipValidationError(
            "Extracted clip unexpectedly contains an audio stream."
        )

    actual_duration = meta.get("duration_seconds")
    if actual_duration is None or actual_duration <= 0:
        raise ClipValidationError("Extracted clip has missing or invalid duration.")

    effective_tolerance = (
        tolerance
        if tolerance is not None
        else settings.clip_extraction_duration_tolerance_seconds
    )
    duration_diff = abs(actual_duration - requested_duration)
    if duration_diff > effective_tolerance:
        raise ClipValidationError(
            f"Extracted clip duration ({actual_duration:.3f}s) deviates from requested "
            f"duration ({requested_duration:.3f}s) by {duration_diff:.3f}s "
            f"(tolerance: {effective_tolerance:.3f}s)."
        )

    return {
        "file_size": file_size,
        "actual_duration": actual_duration,
        "has_audio": out_has_audio,
        "format_name": format_name,
        "video_codec": meta.get("video_codec"),
        "width": meta.get("width"),
        "height": meta.get("height"),
    }


# ---------------------------------------------------------------------------
# Internal Helpers
# ---------------------------------------------------------------------------

def _validate_timestamps(start_time: float, end_time: float) -> float:
    """Validate start/end timestamps and return requested duration."""
    if not (isinstance(start_time, (int, float)) and isinstance(end_time, (int, float))):
        raise InvalidTimestampError("Start and end timestamps must be numeric.")
    if not (math.isfinite(start_time) and math.isfinite(end_time)):
        raise InvalidTimestampError("Start and end timestamps must be finite numbers.")
    if start_time < 0.0:
        raise InvalidTimestampError(
            f"Start timestamp ({start_time}) cannot be negative."
        )
    if end_time <= start_time:
        raise InvalidTimestampError(
            f"End timestamp ({end_time}) must be greater than start timestamp ({start_time})."
        )
    return round(float(end_time) - float(start_time), 6)


def _resolve_and_validate_source_video(video_id: str) -> Path:
    """Resolve a video_id to its validated source file path inside videos_dir."""
    if not video_id or not video_id.strip():
        raise SourceVideoNotFoundError("Source video ID cannot be empty.")

    video_record = get_video_by_id(video_id)
    if not video_record:
        raise SourceVideoNotFoundError(f"Source video '{video_id}' not found.")

    stored_filename = video_record.get("stored_filename")
    if not stored_filename:
        raise SourceFileNotFoundError(
            f"Source video '{video_id}' has no stored filename."
        )

    videos_dir_resolved = settings.videos_dir.resolve()
    source_path = (videos_dir_resolved / stored_filename).resolve()

    if not source_path.is_relative_to(videos_dir_resolved):
        raise ClipExtractionError(
            "Resolved source video path escapes managed videos directory."
        )

    if not source_path.exists() or not source_path.is_file():
        raise SourceFileNotFoundError(
            f"Source video file for '{video_id}' is missing from disk."
        )

    return source_path


def _check_disk_space(target_dir: Path) -> None:
    """Ensure sufficient free disk space exists before starting rendering."""
    min_bytes = settings.clip_extraction_min_free_disk_mb * 1024 * 1024
    if min_bytes <= 0:
        return

    target_dir.mkdir(parents=True, exist_ok=True)
    usage = shutil.disk_usage(target_dir)
    if usage.free < min_bytes:
        raise InsufficientDiskSpaceError(
            f"Insufficient disk space for clip extraction "
            f"(available: {usage.free // (1024 * 1024)} MB, "
            f"required: {settings.clip_extraction_min_free_disk_mb} MB)."
        )


# ---------------------------------------------------------------------------
# Main Clip Extraction Entry Points
# ---------------------------------------------------------------------------

def extract_clip(
    video_id: str,
    candidate_id: str,
    start_time: float,
    end_time: float,
    *,
    timeout: Optional[float] = None,
    duration_tolerance: Optional[float] = None,
) -> ClipExtractionResult:
    """
    Extract an individual MP4 clip for a candidate timestamp range from a source video.

    Steps:
    1. Validate candidate ID and timestamps.
    2. Resolve source video safely from SQLite & managed `videos_dir`.
    3. Verify FFmpeg & FFprobe availability and inspect source metadata.
    4. Confirm timestamps fit within source video duration.
    5. Verify sufficient free disk space.
    6. Create a `PROCESSING` record in `clips` table.
    7. Run FFmpeg via Task 5.1 `execute_ffmpeg_command()` (atomic temp-to-final).
    8. Validate extracted MP4 with FFprobe; clean up & mark `FAILED` if invalid.
    9. Persist `COMPLETED` status and return `ClipExtractionResult`.
    """
    if not candidate_id or not str(candidate_id).strip():
        raise ClipExtractionError("Candidate ID cannot be empty.")

    requested_duration = _validate_timestamps(start_time, end_time)
    source_path = _resolve_and_validate_source_video(video_id)

    if not is_ffmpeg_available():
        raise FFmpegNotFoundError(
            "FFmpeg executable not found. Ensure FFmpeg is installed or FFMPEG_PATH is configured."
        )
    if not is_ffprobe_available():
        raise FFprobeNotFoundError(
            "FFprobe executable not found. Ensure FFprobe is installed or FFPROBE_PATH is configured."
        )

    # Probe source video to verify integrity, duration, and audio stream presence
    probe_ok, source_meta, probe_err = extract_video_metadata(
        source_path, timeout=settings.ffprobe_timeout_seconds
    )
    if not probe_ok or not source_meta:
        raise CorruptSourceVideoError(
            f"Unable to inspect source video: {probe_err or 'invalid media container'}"
        )

    source_duration = source_meta.get("duration_seconds")
    if source_duration is None or source_duration <= 0:
        raise CorruptSourceVideoError(
            "Source video metadata has missing or non-positive duration."
        )

    if start_time >= source_duration:
        raise InvalidTimestampError(
            f"Start timestamp ({start_time:.3f}s) meets or exceeds video duration ({source_duration:.3f}s)."
        )
    if end_time > source_duration + 1e-3:
        raise InvalidTimestampError(
            f"End timestamp ({end_time:.3f}s) exceeds video duration ({source_duration:.3f}s)."
        )

    source_has_audio = source_meta.get("audio_codec") is not None

    _check_disk_space(settings.rendered_dir)

    clip_id = str(uuid.uuid4())
    output_path = generate_rendered_filename(
        prefix=f"clip_{clip_id[:8]}",
        extension=settings.rendering_container,
        output_dir=settings.rendered_dir,
    )

    clip_row = create_clip_record(
        clip_id=clip_id,
        video_id=video_id,
        candidate_id=str(candidate_id),
        start_time=float(start_time),
        end_time=float(end_time),
        requested_duration=requested_duration,
        status="PROCESSING",
    )

    args = build_extraction_ffmpeg_args(
        source_path=source_path,
        output_path=output_path,
        start_time=float(start_time),
        duration=requested_duration,
        has_audio=source_has_audio,
    )

    try:
        execute_ffmpeg_command(
            args=args,
            output_path=output_path,
            input_paths=[source_path],
            timeout=timeout,
            overwrite=False,
        )

        validation = validate_extracted_clip(
            output_path=output_path,
            requested_duration=requested_duration,
            expect_audio=source_has_audio,
            tolerance=duration_tolerance,
        )
    except Exception as exc:
        cleanup_rendered_file(output_path)
        sanitized_msg = sanitize_rendering_error(
            str(exc), known_paths=[source_path, output_path]
        )
        update_clip_record(
            clip_id=clip_id,
            status="FAILED",
            error_message=sanitized_msg,
        )
        logger.error(
            "Clip extraction failed for video=%s candidate=%s clip=%s: %s",
            video_id,
            candidate_id,
            clip_id,
            sanitized_msg,
        )
        raise

    updated_row = update_clip_record(
        clip_id=clip_id,
        status="COMPLETED",
        actual_duration=validation["actual_duration"],
        stored_filename=output_path.name,
        file_size=validation["file_size"],
        error_message=None,
    )

    logger.info(
        "Extracted clip %s for video=%s candidate=%s (%.3fs -> %.3fs, %d bytes)",
        clip_id,
        video_id,
        candidate_id,
        requested_duration,
        validation["actual_duration"],
        validation["file_size"],
    )

    return ClipExtractionResult(
        clip_id=clip_id,
        video_id=video_id,
        candidate_id=str(candidate_id),
        start_time=float(start_time),
        end_time=float(end_time),
        requested_duration=requested_duration,
        actual_duration=validation["actual_duration"],
        stored_filename=output_path.name,
        output_path=output_path,
        file_size=validation["file_size"],
        has_audio=validation["has_audio"],
        status="COMPLETED",
        created_at=(updated_row or clip_row).get("created_at"),
    )


def extract_clip_for_candidate(
    candidate: MomentCandidate,
    *,
    timeout: Optional[float] = None,
    duration_tolerance: Optional[float] = None,
) -> ClipExtractionResult:
    """Convenience wrapper extracting a clip directly from a Phase 4 MomentCandidate."""
    if not isinstance(candidate, MomentCandidate):
        raise ClipExtractionError("Expected a MomentCandidate instance.")

    return extract_clip(
        video_id=candidate.video_id,
        candidate_id=candidate.candidate_id,
        start_time=candidate.start_time,
        end_time=candidate.end_time,
        timeout=timeout,
        duration_tolerance=duration_tolerance,
    )
