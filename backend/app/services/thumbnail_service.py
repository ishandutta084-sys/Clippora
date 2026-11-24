import shutil
import subprocess
from pathlib import Path
from typing import Optional, Tuple
from app.services.video_metadata import extract_video_metadata


def is_ffmpeg_available() -> bool:
    """Check if the ffmpeg executable is installed and reachable in the environment PATH."""
    return shutil.which("ffmpeg") is not None


def calculate_thumbnail_timestamp(duration: Optional[float]) -> float:
    """
    Determine a representative frame timestamp based on video duration.
    - Uses ~25% of duration for typical videos.
    - Uses safe near-zero timestamp for very short videos (<= 2 seconds).
    - Never seeks past duration.
    """
    if duration is None or duration <= 0:
        return 0.0

    if duration <= 2.0:
        # For very short clips, sample near the beginning
        return min(0.2, round(duration * 0.1, 3))

    # Default to 25% of duration, capped safely at 90% of duration
    target = round(duration * 0.25, 3)
    return min(target, max(0.0, duration - 0.1))


def generate_video_thumbnail(
    video_path: Path,
    duration: Optional[float],
    dest_path: Path,
    timeout: float = 30.0,
) -> Tuple[bool, Optional[str]]:
    """
    Extract a representative JPEG thumbnail from a video using FFmpeg.
    Ensures dimensions do not exceed 640x360 while preserving the source aspect ratio.

    Returns:
        (success: bool, error_message: Optional[str])
    """
    if not is_ffmpeg_available():
        return (
            False,
            "FFmpeg executable not found. Ensure FFmpeg is installed and added to PATH.",
        )

    if not video_path.exists() or not video_path.is_file():
        return (False, "Source video file does not exist on disk.")

    # Ensure parent directory for destination exists
    dest_path.parent.mkdir(parents=True, exist_ok=True)

    # If duration is missing, attempt to probe it dynamically
    if duration is None or duration <= 0:
        success, meta, _ = extract_video_metadata(video_path, timeout=10.0)
        if success and meta and meta.get("duration_seconds"):
            duration = meta.get("duration_seconds")

    seek_time = calculate_thumbnail_timestamp(duration)

    # FFmpeg command:
    # -ss before -i for fast seek
    # scale filter decreases size to fit 640x360 preserving exact aspect ratio without distortion
    # -vframes 1 to output single frame
    # -q:v 2 for high JPEG quality
    cmd = [
        "ffmpeg",
        "-v",
        "error",
        "-ss",
        str(seek_time),
        "-i",
        str(video_path),
        "-vf",
        "scale=w=640:h=360:force_original_aspect_ratio=decrease",
        "-vframes",
        "1",
        "-q:v",
        "2",
        "-y",
        str(dest_path),
    ]

    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            shell=False,
            check=False,
        )
    except subprocess.TimeoutExpired:
        dest_path.unlink(missing_ok=True)
        return (
            False,
            f"FFmpeg thumbnail generation timed out after {timeout} seconds.",
        )
    except Exception as e:
        dest_path.unlink(missing_ok=True)
        return (False, f"Failed to execute FFmpeg subprocess: {str(e)}")

    if result.returncode != 0:
        dest_path.unlink(missing_ok=True)
        sanitized_err = (
            result.stderr.replace(str(video_path), "<video_file>")
            .replace(str(dest_path), "<thumbnail_file>")
            .strip()
        )
        err_msg = (
            sanitized_err
            if sanitized_err
            else "FFmpeg returned a non-zero exit code during frame extraction."
        )
        return (False, f"Thumbnail extraction failed: {err_msg}")

    # Verify that a non-empty thumbnail was generated
    if not dest_path.exists() or dest_path.stat().st_size == 0:
        dest_path.unlink(missing_ok=True)
        return (False, "FFmpeg failed to write thumbnail image file (0 bytes).")

    return (True, None)
