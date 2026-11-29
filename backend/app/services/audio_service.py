import hashlib
import json
import logging
import re
import shutil
import subprocess
import uuid
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from app.core.config import settings
from app.services.video_metadata import extract_video_metadata, is_ffprobe_available

logger = logging.getLogger(__name__)


def is_ffmpeg_available() -> bool:
    """Check if the ffmpeg executable is installed and reachable in PATH."""
    return shutil.which("ffmpeg") is not None


def sanitize_ffmpeg_error(
    stderr_text: str,
    known_paths: Optional[list[Path]] = None,
) -> str:
    """Sanitize FFmpeg/FFprobe stderr to produce clean error messages without filesystem leakage."""
    if not stderr_text:
        return "Unknown error during FFmpeg execution."

    cleaned_text = stderr_text
    if known_paths:
        for p in known_paths:
            if p:
                cleaned_text = cleaned_text.replace(str(p), "<file_path>")

    lines = [line.strip() for line in cleaned_text.splitlines() if line.strip()]
    meaningful = [
        line for line in lines
        if not line.startswith("ffmpeg version")
        and not line.startswith("built with")
        and not line.startswith("configuration:")
        and not line.startswith("lib")
    ]

    raw_msg = " ".join(meaningful[-3:]) if meaningful else (lines[-1] if lines else "FFmpeg process failed.")

    # Generic sanitize of Windows and POSIX path patterns
    cleaned = re.sub(r"[A-Za-z]:\\[^\s\"'<>|]+", "<file_path>", raw_msg)
    cleaned = re.sub(r"/(?:[\w.-]+/)+[\w.-]+", "<file_path>", cleaned)
    return cleaned[:300]


def verify_audio_file(
    audio_path: Path,
    timeout: float = 15.0,
) -> Tuple[bool, Optional[str]]:
    """
    Verify that an extracted audio file is genuinely a valid WAV file conforming to:
    - WAV container format
    - PCM signed 16-bit audio (pcm_s16le)
    - Single channel (mono: channels == 1)
    - 16,000 Hz sample rate (sample_rate == 16000)
    
    Returns:
        (is_valid: bool, error_message: Optional[str])
    """
    if not audio_path.exists() or not audio_path.is_file():
        return False, "Target audio file does not exist on disk."

    if audio_path.stat().st_size == 0:
        return False, "Extracted audio file is empty (0 bytes)."

    ffprobe_bin = shutil.which("ffprobe")
    if not ffprobe_bin:
        return False, "FFprobe executable not found for audio format verification."

    cmd = [
        ffprobe_bin,
        "-v", "quiet",
        "-print_format", "json",
        "-show_format",
        "-show_streams",
        str(audio_path),
    ]

    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            shell=False,
        )
        if proc.returncode != 0:
            return False, f"FFprobe failed to inspect audio file: {sanitize_ffmpeg_error(proc.stderr, [audio_path])}"

        data: Dict[str, Any] = json.loads(proc.stdout)
    except subprocess.TimeoutExpired:
        return False, f"FFprobe timed out ({timeout}s) while inspecting audio file."
    except json.JSONDecodeError:
        return False, "FFprobe returned malformed JSON output."
    except Exception:
        return False, "Unexpected error inspecting audio file."

    format_info = data.get("format", {})
    format_name = format_info.get("format_name", "")
    if "wav" not in format_name.lower():
        return False, f"Invalid container format '{format_name}'. Expected WAV."

    streams = data.get("streams", [])
    audio_streams = [s for s in streams if s.get("codec_type") == "audio"]
    if not audio_streams:
        return False, "No audio stream found in the extracted WAV file."

    stream = audio_streams[0]
    codec = stream.get("codec_name", "")
    channels = stream.get("channels")
    sample_rate = stream.get("sample_rate")

    if codec != "pcm_s16le":
        return False, f"Invalid audio codec '{codec}'. Expected 'pcm_s16le'."

    if channels != 1:
        return False, f"Invalid channel count ({channels}). Expected 1 (mono)."

    try:
        rate_int = int(sample_rate)
        if rate_int != 16000:
            return False, f"Invalid sample rate ({rate_int} Hz). Expected 16000 Hz."
    except (ValueError, TypeError):
        return False, f"Invalid or missing sample rate '{sample_rate}'. Expected 16000 Hz."

    return True, None


def _build_unique_audio_filename(resolved_video: Path, videos_dir: Path) -> str:
    """Generate a deterministic, collision-resistant WAV filename for a video in storage."""
    rel_path = str(resolved_video.relative_to(videos_dir))
    path_hash = hashlib.sha256(rel_path.encode("utf-8")).hexdigest()[:12]
    safe_stem = re.sub(r"[^A-Za-z0-9_-]", "_", resolved_video.stem)[:64] or "video"
    return f"{safe_stem}_{path_hash}.wav"


def extract_audio_from_video(
    video_path: Path,
    output_path: Optional[Path] = None,
    timeout: Optional[float] = None,
    overwrite: bool = False,
    start_time: Optional[float] = None,
    duration_seconds: Optional[float] = None,
) -> Tuple[bool, Optional[Path], Optional[str]]:
    """
    Extract 16 kHz, mono, signed 16-bit PCM WAV audio from a video using FFmpeg.
    Ensures input validation, path traversal prevention, duplicate avoidance,
    and post-extraction verification.

    Returns:
        (success: bool, audio_file_path: Optional[Path], error_message: Optional[str])
    """
    if not is_ffmpeg_available():
        return False, None, "FFmpeg executable not found. Ensure FFmpeg is installed and added to PATH."

    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        return False, None, "FFmpeg executable not found. Ensure FFmpeg is installed and added to PATH."

    # Validate input file existence and ensure it resides inside configured videos_dir
    allowed_videos_dir = settings.videos_dir.resolve()
    try:
        resolved_video = video_path.resolve(strict=True)
    except FileNotFoundError:
        return False, None, "Source video file does not exist on disk."
    except Exception:
        return False, None, "Invalid source video path."

    if not resolved_video.is_relative_to(allowed_videos_dir):
        return False, None, "Source video path is outside the configured video storage directory."

    if not resolved_video.is_file():
        return False, None, "Source video file does not exist on disk."

    # Determine extraction timeout
    effective_timeout = timeout if timeout is not None else settings.ffmpeg_audio_timeout_seconds

    # Inspect video for audio streams pre-extraction
    probe_ok, meta, probe_err = extract_video_metadata(resolved_video, timeout=settings.ffprobe_timeout_seconds)
    if not probe_ok or not meta:
        return False, None, f"Cannot extract audio from invalid or corrupt video: {probe_err or 'Metadata inspection failed.'}"

    if not meta.get("audio_codec"):
        return False, None, "Video contains no audio stream to extract."

    # Ensure audio storage directory exists
    settings.init_storage()
    allowed_audio_dir = settings.audio_dir.resolve()
    allowed_audio_dir.mkdir(parents=True, exist_ok=True)

    # Determine and validate target destination path
    if output_path is not None:
        resolved_output = output_path.resolve()
        if not resolved_output.is_relative_to(allowed_audio_dir):
            return False, None, "Output audio path is outside the configured audio storage directory."
        target_dest = resolved_output
        target_dest.parent.mkdir(parents=True, exist_ok=True)
    else:
        target_dest = allowed_audio_dir / _build_unique_audio_filename(resolved_video, allowed_videos_dir)

    # Avoid duplicate extraction if target already exists and is valid; never overwrite when overwrite=False
    if target_dest.exists() and not overwrite:
        valid_cached, _ = verify_audio_file(target_dest, timeout=10.0)
        if valid_cached:
            logger.info("Reusing existing valid audio extraction: %s", target_dest.name)
            return True, target_dest, None
        # Existing file is not a valid target WAV; allocate a new unique filename to avoid overwriting
        target_dest = allowed_audio_dir / f"{target_dest.stem}_{uuid.uuid4().hex[:8]}.wav"

    # Use a temporary destination during extraction to guarantee atomic writes
    temp_target = allowed_audio_dir / f".tmp_{uuid.uuid4().hex}_{target_dest.name}"

    cmd = [
        ffmpeg_bin,
        "-nostdin",
        "-y",
        "-v", "error",
    ]
    if start_time is not None and start_time > 0.0:
        cmd.extend(["-ss", f"{float(start_time):.4f}"])
    cmd.extend(["-i", str(resolved_video)])
    if duration_seconds is not None and duration_seconds > 0.0:
        cmd.extend(["-t", f"{float(duration_seconds):.4f}"])
    cmd.extend([
        "-vn",
        "-acodec", "pcm_s16le",
        "-ac", "1",
        "-ar", "16000",
        "-f", "wav",
        str(temp_target),
    ])

    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=effective_timeout,
            shell=False,
        )

        if proc.returncode != 0:
            temp_target.unlink(missing_ok=True)
            sanitized = sanitize_ffmpeg_error(proc.stderr, [resolved_video, temp_target, target_dest])
            return False, None, f"FFmpeg audio extraction failed: {sanitized}"

    except subprocess.TimeoutExpired:
        temp_target.unlink(missing_ok=True)
        return False, None, f"FFmpeg audio extraction timed out after {effective_timeout} seconds."
    except Exception:
        temp_target.unlink(missing_ok=True)
        return False, None, "Subprocess error during audio extraction."

    # Post-extraction verification using FFprobe
    is_valid, verify_err = verify_audio_file(temp_target, timeout=15.0)
    if not is_valid:
        temp_target.unlink(missing_ok=True)
        return False, None, f"Extracted audio failed format verification: {verify_err}"

    # Atomic move to final target path
    try:
        temp_target.replace(target_dest)
    except Exception:
        temp_target.unlink(missing_ok=True)
        return False, None, "Failed to finalize extracted audio file."

    return True, target_dest, None
