import json
import shutil
import subprocess
from pathlib import Path
from typing import Dict, Any, Optional, Tuple


def is_ffprobe_available() -> bool:
    """Check if the ffprobe executable is installed and reachable in the environment PATH."""
    return shutil.which("ffprobe") is not None


def parse_fractional_rate(rate_str: Optional[str]) -> Optional[float]:
    """
    Safely convert fractional strings like '30/1' or '24000/1001' into a float.
    Handles '0/0', None, division by zero, and invalid inputs gracefully.
    """
    if not rate_str or rate_str == "0/0":
        return None
    try:
        if "/" in rate_str:
            num_str, den_str = rate_str.split("/", 1)
            num = float(num_str)
            den = float(den_str)
            if den == 0:
                return None
            return round(num / den, 3)
        return round(float(rate_str), 3)
    except (ValueError, ZeroDivisionError):
        return None


def extract_video_metadata(
    file_path: Path, timeout: float = 30.0
) -> Tuple[bool, Optional[Dict[str, Any]], Optional[str]]:
    """
    Inspect a video container using FFprobe and extract technical properties.
    
    Returns:
        (success: bool, metadata_dict: Optional[Dict], error_message: Optional[str])
    """
    if not is_ffprobe_available():
        return (
            False,
            None,
            "FFprobe executable not found. Ensure FFmpeg is installed and added to PATH.",
        )

    if not file_path.exists() or not file_path.is_file():
        return (False, None, "Target video file does not exist on disk.")

    cmd = [
        "ffprobe",
        "-v",
        "quiet",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        str(file_path),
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
        return (
            False,
            None,
            f"FFprobe metadata extraction timed out after {timeout} seconds.",
        )
    except Exception as e:
        return (False, None, f"Failed to execute FFprobe subprocess: {str(e)}")

    if result.returncode != 0:
        # Sanitize any accidental absolute path leak in stderr
        sanitized_err = result.stderr.replace(str(file_path), "<video_file>").strip()
        err_msg = sanitized_err if sanitized_err else "FFprobe returned a non-zero exit code."
        return (False, None, f"FFprobe inspection failed: {err_msg}")

    try:
        probe_data = json.loads(result.stdout)
    except (json.JSONDecodeError, ValueError) as e:
        return (False, None, f"Unable to parse FFprobe JSON output: {str(e)}")

    streams = probe_data.get("streams", [])
    format_info = probe_data.get("format", {})

    # Locate primary video stream
    video_stream = next(
        (s for s in streams if s.get("codec_type") == "video"), None
    )
    if not video_stream:
        return (False, None, "No video stream found in media container.")

    # Locate primary audio stream (if present)
    audio_stream = next(
        (s for s in streams if s.get("codec_type") == "audio"), None
    )

    # 1. Video technical properties
    width = video_stream.get("width")
    height = video_stream.get("height")
    video_codec = video_stream.get("codec_name")
    pixel_format = video_stream.get("pix_fmt")

    # Frame rate calculation (prefer avg_frame_rate, fall back to r_frame_rate)
    frame_rate = parse_fractional_rate(
        video_stream.get("avg_frame_rate")
    ) or parse_fractional_rate(video_stream.get("r_frame_rate"))

    # Duration calculation (check stream first, fall back to container format)
    duration_raw = video_stream.get("duration") or format_info.get("duration")
    duration_seconds = None
    if duration_raw:
        try:
            duration_seconds = round(float(duration_raw), 3)
        except ValueError:
            pass

    # Bitrate calculation (check stream bit_rate, fall back to format bit_rate)
    bitrate_raw = video_stream.get("bit_rate") or format_info.get("bit_rate")
    bitrate = None
    if bitrate_raw:
        try:
            bitrate = int(bitrate_raw)
        except ValueError:
            pass

    # 2. Audio technical properties (nullable for videos without audio)
    audio_codec = None
    audio_sample_rate = None
    audio_channels = None

    if audio_stream:
        audio_codec = audio_stream.get("codec_name")
        sample_rate_raw = audio_stream.get("sample_rate")
        if sample_rate_raw:
            try:
                audio_sample_rate = int(sample_rate_raw)
            except ValueError:
                pass

        channels_raw = audio_stream.get("channels")
        if channels_raw is not None:
            try:
                audio_channels = int(channels_raw)
            except ValueError:
                pass

    # 3. General container properties
    format_name = format_info.get("format_name")

    metadata = {
        "duration_seconds": duration_seconds,
        "width": int(width) if width is not None else None,
        "height": int(height) if height is not None else None,
        "frame_rate": frame_rate,
        "video_codec": video_codec,
        "pixel_format": pixel_format,
        "bitrate": bitrate,
        "audio_codec": audio_codec,
        "audio_sample_rate": audio_sample_rate,
        "audio_channels": audio_channels,
        "format_name": format_name,
    }

    return (True, metadata, None)
