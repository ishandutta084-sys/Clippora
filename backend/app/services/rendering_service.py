"""
FFmpeg Rendering Foundation Service for Clippora (Phase 5, Task 5.1).

Provides a secure, reusable subprocess execution wrapper and environment
validation service for FFmpeg and FFprobe rendering operations.
"""

import logging
import re
import shutil
import subprocess
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.core.config import settings

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Custom Exceptions
# ---------------------------------------------------------------------------

class RenderingError(Exception):
    """Base exception for all rendering-related failures."""
    pass


class FFmpegNotFoundError(RenderingError):
    """Raised when the FFmpeg binary is missing or cannot be executed."""
    pass


class FFprobeNotFoundError(RenderingError):
    """Raised when the FFprobe binary is missing or cannot be executed."""
    pass


class RenderingTimeoutError(RenderingError):
    """Raised when an FFmpeg execution exceeds the configured timeout."""
    pass


class RenderingExecutionError(RenderingError):
    """Raised when an FFmpeg process fails with a non-zero exit code or empty output."""
    def __init__(self, message: str, returncode: Optional[int] = None, stderr: Optional[str] = None):
        super().__init__(message)
        self.returncode = returncode
        self.stderr = stderr


class RenderingSecurityError(RenderingError):
    """Raised when path traversal, invalid arguments, or overwriting restrictions are violated."""
    pass


# ---------------------------------------------------------------------------
# Execution Result Dataclass
# ---------------------------------------------------------------------------

@dataclass
class RenderingExecutionResult:
    """Represents the completed execution of an FFmpeg rendering command."""
    returncode: int
    args: List[str]
    stdout: str
    stderr: str
    output_path: Path


# ---------------------------------------------------------------------------
# Binary Resolution & Environment Availability
# ---------------------------------------------------------------------------

def resolve_ffmpeg_path() -> Optional[Path]:
    """
    Resolve the FFmpeg executable path.
    Prioritizes `settings.ffmpeg_path` if configured; falls back to system PATH.
    Returns None if no valid executable is resolved.
    """
    if settings.ffmpeg_path is not None:
        custom_path = Path(settings.ffmpeg_path)
        if custom_path.is_file():
            return custom_path.resolve()
        logger.warning("Configured FFMPEG_PATH '%s' does not exist as a file.", custom_path)

    which_path = shutil.which("ffmpeg")
    if which_path is not None:
        return Path(which_path).resolve()

    return None


def resolve_ffprobe_path() -> Optional[Path]:
    """
    Resolve the FFprobe executable path.
    Prioritizes `settings.ffprobe_path` if configured; falls back to system PATH.
    Returns None if no valid executable is resolved.
    """
    if settings.ffprobe_path is not None:
        custom_path = Path(settings.ffprobe_path)
        if custom_path.is_file():
            return custom_path.resolve()
        logger.warning("Configured FFPROBE_PATH '%s' does not exist as a file.", custom_path)

    which_path = shutil.which("ffprobe")
    if which_path is not None:
        return Path(which_path).resolve()

    return None


def is_ffmpeg_available() -> bool:
    """Check if the FFmpeg executable is resolved and reachable."""
    return resolve_ffmpeg_path() is not None


def is_ffprobe_available() -> bool:
    """Check if the FFprobe executable is resolved and reachable."""
    return resolve_ffprobe_path() is not None


def get_ffmpeg_version(timeout: float = 5.0) -> Optional[str]:
    """
    Run `ffmpeg -version` and extract the version string.
    Returns the parsed version string, or None if unavailable/errored.
    """
    bin_path = resolve_ffmpeg_path()
    if not bin_path:
        return None

    try:
        res = subprocess.run(
            [str(bin_path), "-version"],
            capture_output=True,
            text=True,
            timeout=timeout,
            shell=False,
            check=False,
        )
        if res.returncode != 0:
            logger.warning("FFmpeg version check exited with code %d", res.returncode)
            return None

        match = re.search(r"ffmpeg\s+version\s+([^\s]+)", res.stdout, re.IGNORECASE)
        if match:
            return match.group(1)

        first_line = res.stdout.strip().splitlines()
        return first_line[0] if first_line else "unknown"
    except (subprocess.TimeoutExpired, OSError, UnicodeDecodeError) as exc:
        logger.warning("Failed to retrieve FFmpeg version: %s", exc)
        return None


def get_ffprobe_version(timeout: float = 5.0) -> Optional[str]:
    """
    Run `ffprobe -version` and extract the version string.
    Returns the parsed version string, or None if unavailable/errored.
    """
    bin_path = resolve_ffprobe_path()
    if not bin_path:
        return None

    try:
        res = subprocess.run(
            [str(bin_path), "-version"],
            capture_output=True,
            text=True,
            timeout=timeout,
            shell=False,
            check=False,
        )
        if res.returncode != 0:
            logger.warning("FFprobe version check exited with code %d", res.returncode)
            return None

        match = re.search(r"ffprobe\s+version\s+([^\s]+)", res.stdout, re.IGNORECASE)
        if match:
            return match.group(1)

        first_line = res.stdout.strip().splitlines()
        return first_line[0] if first_line else "unknown"
    except (subprocess.TimeoutExpired, OSError, UnicodeDecodeError) as exc:
        logger.warning("Failed to retrieve FFprobe version: %s", exc)
        return None


def validate_rendering_environment() -> Dict[str, Any]:
    """
    Perform a complete health check of the rendering toolchain.
    Validates FFmpeg and FFprobe availability, versions, and storage paths.
    Logs environment details and returns a structured status dictionary.
    """
    ffmpeg_bin = resolve_ffmpeg_path()
    ffprobe_bin = resolve_ffprobe_path()
    ffmpeg_ver = get_ffmpeg_version() if ffmpeg_bin else None
    ffprobe_ver = get_ffprobe_version() if ffprobe_bin else None

    errors: List[str] = []
    if not ffmpeg_bin:
        errors.append("FFmpeg executable not found. Ensure FFmpeg is installed or FFMPEG_PATH is configured.")
    elif ffmpeg_ver is None:
        errors.append("FFmpeg binary found but failed to report a valid version.")

    if not ffprobe_bin:
        errors.append("FFprobe executable not found. Ensure FFprobe is installed or FFPROBE_PATH is configured.")
    elif ffprobe_ver is None:
        errors.append("FFprobe binary found but failed to report a valid version.")

    status = {
        "ffmpeg_available": ffmpeg_bin is not None and ffmpeg_ver is not None,
        "ffprobe_available": ffprobe_bin is not None and ffprobe_ver is not None,
        "ffmpeg_path": str(ffmpeg_bin) if ffmpeg_bin else None,
        "ffprobe_path": str(ffprobe_bin) if ffprobe_bin else None,
        "ffmpeg_version": ffmpeg_ver,
        "ffprobe_version": ffprobe_ver,
        "rendered_dir": str(settings.rendered_dir.resolve()),
        "ready": len(errors) == 0,
        "errors": errors,
    }

    if status["ready"]:
        logger.info(
            "Rendering environment verified: FFmpeg %s (%s), FFprobe %s (%s)",
            ffmpeg_ver,
            ffmpeg_bin,
            ffprobe_ver,
            ffprobe_bin,
        )
    else:
        logger.warning("Rendering environment validation issues: %s", "; ".join(errors))

    return status


# ---------------------------------------------------------------------------
# Error Sanitization & Path Security
# ---------------------------------------------------------------------------

def sanitize_rendering_error(
    stderr_text: str,
    known_paths: Optional[List[Path]] = None,
) -> str:
    """
    Sanitize FFmpeg/FFprobe stderr output to produce clean error messages
    without exposing host filesystem paths.
    """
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
        and not line.startswith("[info]")
    ]

    raw_msg = " ".join(meaningful[-3:]) if meaningful else (lines[-1] if lines else "FFmpeg process failed.")

    # Sanitize Windows and POSIX path patterns
    cleaned = re.sub(r"[A-Za-z]:\\[^\s\"'<>|]+", "<file_path>", raw_msg)
    cleaned = re.sub(r"/(?:[\w.-]+/)+[\w.-]+", "<file_path>", cleaned)
    return cleaned[:300].strip()


def _cleanup_path(target_path: Optional[Path]) -> None:
    """Safely unlink a file if it exists, logging any unexpected OS failure."""
    if target_path is None:
        return
    try:
        if target_path.is_file() or target_path.is_symlink():
            target_path.unlink(missing_ok=True)
    except OSError as exc:
        logger.warning("Failed to clean up temporary rendering file '%s': %s", target_path, exc)


# ---------------------------------------------------------------------------
# Subprocess Execution Wrapper
# ---------------------------------------------------------------------------

def execute_ffmpeg_command(
    args: List[str],
    output_path: Path,
    input_paths: Optional[List[Path]] = None,
    timeout: Optional[float] = None,
    overwrite: bool = False,
) -> RenderingExecutionResult:
    """
    Execute an FFmpeg rendering command safely using a list of arguments.

    Enforces:
    - Argument list integrity (no shell=True, no null bytes)
    - Path traversal prevention (output must reside within managed storage)
    - Protection against overwriting source videos in `storage/videos`
    - Atomic output file creation via hidden `.tmp_<uuid>_<dest>` file
    - Automatic cleanup of incomplete/temporary files on failure or timeout
    - Configurable timeout enforcement
    - Sanitized error reporting

    Parameters:
        args: List of command-line argument strings (excluding binary name).
        output_path: Final target Path where rendered output will be atomically moved.
        input_paths: Optional list of source input Paths involved in rendering.
        timeout: Optional timeout in seconds (defaults to `settings.rendering_timeout_seconds`).
        overwrite: Whether to permit overwriting an existing rendered file.

    Returns:
        RenderingExecutionResult containing execution details and final output Path.
    """
    # 1. Validate argument list structure
    if not isinstance(args, list) or not all(isinstance(a, str) for a in args):
        raise RenderingSecurityError("FFmpeg arguments must be provided as a list of strings.")
    if any("\x00" in a for a in args):
        raise RenderingSecurityError("FFmpeg arguments contain illegal null byte characters.")

    # 2. Check FFmpeg binary availability
    ffmpeg_bin = resolve_ffmpeg_path()
    if not ffmpeg_bin:
        raise FFmpegNotFoundError(
            "FFmpeg executable not found. Ensure FFmpeg is installed or FFMPEG_PATH is configured."
        )

    # 3. Validate input paths
    validated_inputs: List[Path] = []
    if input_paths:
        for inp in input_paths:
            if not isinstance(inp, Path):
                raise RenderingSecurityError(f"Input path must be a Path object: {inp}")
            resolved_inp = inp.resolve()
            if not resolved_inp.exists() or not resolved_inp.is_file():
                raise FileNotFoundError(f"Input file does not exist: {inp.name}")
            validated_inputs.append(resolved_inp)

    # 4. Validate output path & directory traversal
    if not isinstance(output_path, Path):
        raise RenderingSecurityError(f"Output path must be a Path object: {output_path}")

    resolved_output = output_path.resolve()
    resolved_storage_dir = settings.storage_dir.resolve()
    resolved_videos_dir = settings.videos_dir.resolve()

    # Must reside within the managed storage directory tree
    try:
        if not resolved_output.is_relative_to(resolved_storage_dir):
            raise RenderingSecurityError(
                f"Output path escapes managed storage directory: {output_path}"
            )
    except AttributeError:
        # Python < 3.9 fallback (Python 3.12 is in use, but defensive check)
        if resolved_storage_dir not in resolved_output.parents:
            raise RenderingSecurityError(
                f"Output path escapes managed storage directory: {output_path}"
            )

    # Prevent targeting source video directory (never overwrite master videos)
    if resolved_output.is_relative_to(resolved_videos_dir):
        raise RenderingSecurityError(
            "Rendered output path cannot reside within source videos directory."
        )

    # Prevent collision with any input video path
    for resolved_inp in validated_inputs:
        if resolved_output == resolved_inp:
            raise RenderingSecurityError(
                f"Output path collisions with input source video: {resolved_inp.name}"
            )

    # Prevent accidental overwrite if overwrite=False
    if resolved_output.exists() and not overwrite:
        raise FileExistsError(
            f"Rendered output file already exists and overwrite is disabled: {output_path.name}"
        )

    # 5. Prepare atomic temporary destination
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temp_filename = f".tmp_{uuid.uuid4().hex}_{output_path.name}"
    temp_output_path = output_path.parent / temp_filename

    # Build command replacing target path with temp path
    processed_args: List[str] = []
    output_str_forms = {str(output_path), str(resolved_output)}
    replaced = False

    for arg in args:
        if arg in output_str_forms:
            processed_args.append(str(temp_output_path))
            replaced = True
        else:
            processed_args.append(arg)

    if not replaced:
        processed_args.append(str(temp_output_path))

    cmd = [str(ffmpeg_bin)] + processed_args
    effective_timeout = timeout if timeout is not None else settings.rendering_timeout_seconds

    # 6. Execute subprocess with timeout and cleanup guards
    try:
        logger.debug("Executing FFmpeg command: %s (timeout=%ss)", " ".join(cmd[:6]), effective_timeout)
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=effective_timeout,
            shell=False,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        _cleanup_path(temp_output_path)
        logger.error("FFmpeg rendering timed out after %s seconds.", effective_timeout)
        raise RenderingTimeoutError(
            f"FFmpeg rendering operation exceeded timeout of {effective_timeout}s."
        ) from exc
    except Exception as exc:
        _cleanup_path(temp_output_path)
        logger.error("Unexpected error during FFmpeg execution: %s", exc)
        raise RenderingExecutionError(f"Unexpected error executing FFmpeg: {exc}") from exc

    # 7. Post-execution checks & atomic replacement
    if proc.returncode != 0:
        _cleanup_path(temp_output_path)
        sanitized_err = sanitize_rendering_error(
            proc.stderr,
            known_paths=[output_path, temp_output_path, *validated_inputs],
        )
        logger.error("FFmpeg process failed with code %d: %s", proc.returncode, sanitized_err)
        raise RenderingExecutionError(
            f"FFmpeg rendering failed (code {proc.returncode}): {sanitized_err}",
            returncode=proc.returncode,
            stderr=sanitized_err,
        )

    if not temp_output_path.exists() or temp_output_path.stat().st_size == 0:
        _cleanup_path(temp_output_path)
        raise RenderingExecutionError("FFmpeg finished with code 0 but produced an empty or missing output file.")

    try:
        # Atomic replacement: replaces destination if overwrite=True, or moves cleanly
        temp_output_path.replace(output_path)
    except OSError as exc:
        _cleanup_path(temp_output_path)
        raise RenderingExecutionError(f"Failed to finalize output file: {exc}") from exc

    logger.info("Successfully rendered media to %s (%d bytes)", output_path.name, output_path.stat().st_size)
    return RenderingExecutionResult(
        returncode=proc.returncode,
        args=cmd,
        stdout=proc.stdout,
        stderr=proc.stderr,
        output_path=output_path,
    )


# ---------------------------------------------------------------------------
# Output Storage Utilities & Cleanup
# ---------------------------------------------------------------------------

def generate_rendered_filename(
    prefix: str = "clip",
    extension: Optional[str] = None,
    output_dir: Optional[Path] = None,
) -> Path:
    """
    Generate a collision-resistant UUID-based output file path.
    Defaults to `settings.rendered_dir` and `settings.rendering_container`.
    """
    ext = (extension or settings.rendering_container).lstrip(".")
    target_dir = output_dir or settings.rendered_dir
    safe_prefix = re.sub(r"[^a-zA-Z0-9_-]", "_", prefix) or "clip"
    file_id = uuid.uuid4().hex
    return target_dir / f"{safe_prefix}_{file_id}.{ext}"


def cleanup_rendered_file(file_path: Path) -> bool:
    """
    Safely delete a rendered clip file from disk.
    Verifies the file is within the managed storage directory to prevent arbitrary deletions.
    """
    if not isinstance(file_path, Path):
        return False

    resolved = file_path.resolve()
    resolved_storage = settings.storage_dir.resolve()

    if not resolved.is_relative_to(resolved_storage):
        logger.warning("Attempted to delete file outside managed storage: %s", file_path)
        return False

    try:
        if resolved.is_file():
            resolved.unlink(missing_ok=True)
            return True
        return False
    except OSError as exc:
        logger.error("Failed to delete rendered file '%s': %s", file_path, exc)
        return False


def cleanup_stranded_temporary_artifacts(
    max_age_seconds: float = 3600.0,
    target_dir: Optional[Path] = None,
) -> int:
    """
    Clean up any orphaned `.tmp_*` files created during interrupted rendering runs.
    Only removes files older than `max_age_seconds`.
    """
    search_dir = target_dir or settings.rendered_dir
    if not search_dir.exists() or not search_dir.is_dir():
        return 0

    now = time.time()
    cleaned_count = 0

    for item in search_dir.glob(".tmp_*"):
        try:
            if item.is_file():
                file_age = now - item.stat().st_mtime
                if file_age >= max_age_seconds:
                    item.unlink(missing_ok=True)
                    cleaned_count += 1
        except OSError as exc:
            logger.warning("Failed to clean up stranded artifact '%s': %s", item, exc)

    if cleaned_count > 0:
        logger.info("Cleaned up %d stranded temporary rendering artifact(s).", cleaned_count)

    return cleaned_count
