import re
import urllib.parse
from pathlib import Path
from threading import Event
from typing import Callable, Dict, Any, Optional, Tuple
import yt_dlp

ALLOWED_HOSTNAMES = {
    "www.youtube.com",
    "youtube.com",
    "m.youtube.com",
    "youtu.be",
}

YOUTUBE_ID_PATTERN = re.compile(r"^[a-zA-Z0-9_-]{11}$")


class DownloadCancelledError(Exception):
    """Raised when a caller requests cancellation during a YouTube download."""


def validate_youtube_url(url_str: str) -> Tuple[str, str]:
    """
    Strictly validate a YouTube URL and extract the 11-character video ID.
    Rejects playlists, arbitrary domains, lookalikes, local addresses, and malformed inputs.

    Returns:
        (canonical_url, video_id)
    """
    if not url_str or not isinstance(url_str, str):
        raise ValueError("URL must be a non-empty string.")

    cleaned_url = url_str.strip()
    try:
        parsed = urllib.parse.urlparse(cleaned_url)
    except Exception as e:
        raise ValueError(f"Malformed URL: {str(e)}")

    if parsed.scheme not in ("http", "https"):
        raise ValueError("URL scheme must be http or https.")

    hostname = (parsed.netloc or "").split(":")[0].lower()
    if hostname not in ALLOWED_HOSTNAMES:
        raise ValueError(
            f"Invalid hostname '{hostname}'. Only official YouTube URLs are accepted."
        )

    # Reject playlist URLs
    query_params = urllib.parse.parse_qs(parsed.query)
    if "list" in query_params or parsed.path.startswith("/playlist"):
        raise ValueError(
            "Playlist URLs are not supported. Please provide a single video URL."
        )

    video_id = None

    # Handle youtu.be short URLs: https://youtu.be/<video_id>
    if hostname == "youtu.be":
        path_parts = [p for p in parsed.path.split("/") if p]
        if path_parts:
            video_id = path_parts[0]

    # Handle standard youtube.com URLs
    else:
        if parsed.path == "/watch":
            v_param = query_params.get("v")
            if v_param:
                video_id = v_param[0]
        elif parsed.path.startswith(("/embed/", "/v/", "/shorts/")):
            path_parts = [p for p in parsed.path.split("/") if p]
            if len(path_parts) >= 2:
                video_id = path_parts[1]

    if not video_id or not YOUTUBE_ID_PATTERN.match(video_id):
        raise ValueError(
            "Could not extract a valid 11-character YouTube video ID from the provided URL."
        )

    canonical_url = f"https://www.youtube.com/watch?v={video_id}"
    return canonical_url, video_id


def sanitize_title(title: str, max_length: int = 80) -> str:
    """Sanitize original video title for safe storage as an original filename string."""
    if not title:
        return "youtube_video"
    # Keep alphanumeric, dashes, underscores, and spaces
    clean = re.sub(r"[^\w\s-]", "", title).strip()
    clean = re.sub(r"[-\s]+", "_", clean)
    return clean[:max_length] if clean else "youtube_video"


def download_youtube_video(
    canonical_url: str,
    output_path: Path,
    max_duration: int = 7200,
    max_size_bytes: int = 2048 * 1024 * 1024,
    timeout: float = 120.0,
    retries: int = 2,
    progress_callback: Optional[Callable[[int, int], None]] = None,
    cancel_event: Optional[Event] = None,
) -> Dict[str, Any]:
    """
    Extract metadata and download a YouTube video as an MP4 container.
    Enforces maximum duration, maximum file size, single-video constraint, and cleans up on error.
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)
    outtmpl_pattern = str(output_path.parent / f"{output_path.stem}.%(ext)s")

    ydl_opts_meta = {
        "quiet": True,
        "no_warnings": True,
        "extract_flat": False,
        "noplaylist": True,
        "socket_timeout": timeout,
    }

    # 1. Pre-download metadata extraction
    if cancel_event is not None and cancel_event.is_set():
        raise DownloadCancelledError("YouTube download was cancelled.")
    try:
        with yt_dlp.YoutubeDL(ydl_opts_meta) as ydl:
            info = ydl.extract_info(canonical_url, download=False)
    except yt_dlp.utils.DownloadError as e:
        if cancel_event is not None and cancel_event.is_set():
            raise DownloadCancelledError("YouTube download was cancelled.") from e
        raise ValueError(f"YouTube video is unavailable or restricted: {str(e)}")
    except Exception as e:
        if cancel_event is not None and cancel_event.is_set():
            raise DownloadCancelledError("YouTube download was cancelled.") from e
        raise ValueError(f"Failed to fetch YouTube metadata: {str(e)}")
    if cancel_event is not None and cancel_event.is_set():
        raise DownloadCancelledError("YouTube download was cancelled.")

    if not info:
        raise ValueError("Could not retrieve video information from YouTube.")

    if info.get("_type") == "playlist" or "entries" in info:
        raise ValueError("Playlists are not supported. Only single videos can be ingested.")

    if info.get("is_live"):
        raise ValueError("Live streams cannot be ingested. Please provide a recorded video.")

    duration = info.get("duration")
    if duration and duration > max_duration:
        raise ValueError(
            f"Video duration ({duration}s) exceeds maximum allowed duration of {max_duration}s."
        )

    estimated_size = info.get("filesize") or info.get("filesize_approx")
    if estimated_size and estimated_size > max_size_bytes:
        raise ValueError(
            f"Estimated video size exceeds maximum allowed download size limit."
        )

    raw_title = info.get("title", "YouTube Video")
    clean_title = sanitize_title(raw_title)

    # 2. Download execution
    def report_progress(progress: Dict[str, Any]) -> None:
        if cancel_event is not None and cancel_event.is_set():
            raise DownloadCancelledError("YouTube download was cancelled.")
        if progress.get("status") != "downloading" or progress_callback is None:
            return
        total_bytes = progress.get("total_bytes")
        downloaded_bytes = progress.get("downloaded_bytes")
        if (
            isinstance(total_bytes, (int, float))
            and total_bytes > 0
            and isinstance(downloaded_bytes, (int, float))
            and downloaded_bytes >= 0
        ):
            progress_callback(int(downloaded_bytes), int(total_bytes))

    ydl_opts_download = {
        "format": "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best",
        "outtmpl": outtmpl_pattern,
        "merge_output_format": "mp4",
        "noplaylist": True,
        "retries": retries,
        "socket_timeout": timeout,
        "quiet": True,
        "no_warnings": True,
        "progress_hooks": [report_progress],
    }

    try:
        if cancel_event is not None and cancel_event.is_set():
            raise DownloadCancelledError("YouTube download was cancelled.")
        with yt_dlp.YoutubeDL(ydl_opts_download) as ydl:
            ydl.download([canonical_url])
    except Exception as e:
        # Clean up any partial files with this stem
        for partial in output_path.parent.glob(f"{output_path.stem}*"):
            partial.unlink(missing_ok=True)
        if isinstance(e, DownloadCancelledError):
            raise
        if cancel_event is not None and cancel_event.is_set():
            raise DownloadCancelledError("YouTube download was cancelled.") from e
        raise RuntimeError(f"YouTube video download failed: {str(e)}")

    # Locate the final MP4 output file
    final_file = output_path
    if not final_file.exists():
        # Check if yt-dlp created with matching stem
        candidates = list(output_path.parent.glob(f"{output_path.stem}.*"))
        if candidates:
            # Rename first candidate to expected target MP4 if needed
            candidate = candidates[0]
            if candidate != final_file:
                candidate.rename(final_file)

    if not final_file.exists() or final_file.stat().st_size == 0:
        for partial in output_path.parent.glob(f"{output_path.stem}*"):
            partial.unlink(missing_ok=True)
        raise RuntimeError("YouTube download finished but output file is missing or empty.")

    actual_size = final_file.stat().st_size
    if actual_size > max_size_bytes:
        final_file.unlink(missing_ok=True)
        raise ValueError("Downloaded video file exceeded the maximum size limit.")

    return {
        "title": clean_title,
        "raw_title": raw_title,
        "duration": duration,
        "file_size": actual_size,
        "file_path": final_file,
    }
