"""
Vertical 9:16 Video Conversion Service for Clippora (Phase 5, Task 5.3).

Converts extracted MP4 clips into 9:16 portrait videos (default 720x1280)
supporting `fit` (proportional scale + pad) and `center_crop` (proportional
scale + center crop) modes without modifying the original extracted clip.
"""

import json
import logging
import re
import shutil
import uuid
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

from pydantic import BaseModel

from app.core.config import settings
from app.db.database import (
    create_clip_variant_record,
    get_clip_by_id,
    update_clip_variant_record,
)
from app.services.clip_extraction_service import InsufficientDiskSpaceError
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
from app.services.smart_crop_service import (
    SmartCropPlan,
    SubjectDetector,
    analyze_clip_for_smart_crop,
    build_smart_crop_filter_graph,
)
from app.services.video_metadata import extract_video_metadata

logger = logging.getLogger(__name__)

TARGET_ASPECT_RATIO = 9.0 / 16.0
ASPECT_RATIO_TOLERANCE = 1e-3
_PAD_COLOR_PATTERN = re.compile(r"^[a-zA-Z0-9#]+$")


# ---------------------------------------------------------------------------
# Enums, Exceptions & Result Models
# ---------------------------------------------------------------------------

class VerticalConversionMode(str, Enum):
    """Supported 9:16 vertical conversion modes."""

    FIT = "fit"
    CENTER_CROP = "center_crop"
    SMART_CROP = "smart_crop"


class VerticalConversionError(RenderingError):
    """Base exception for vertical 9:16 video conversion failures."""
    pass


class SourceClipNotFoundError(VerticalConversionError):
    """Raised when the source extracted clip record does not exist in SQLite."""
    pass


class SourceClipFileNotFoundError(VerticalConversionError):
    """Raised when the source extracted clip file is missing from managed storage."""
    pass


class CorruptSourceClipError(VerticalConversionError):
    """Raised when the source clip cannot be probed or lacks a valid video stream."""
    pass


class InvalidDimensionsError(VerticalConversionError):
    """Raised when target output dimensions are non-positive, odd, or not 9:16."""
    pass


class UnsupportedConversionModeError(VerticalConversionError):
    """Raised when an unsupported vertical conversion mode is requested."""
    pass


class VerticalValidationError(VerticalConversionError):
    """Raised when a converted vertical clip fails post-render FFprobe validation."""
    pass


class VerticalConversionResult(BaseModel):
    """Structured result of a completed 9:16 vertical video conversion."""

    variant_id: str
    source_clip_id: str
    video_id: str
    conversion_mode: VerticalConversionMode
    requested_mode: VerticalConversionMode
    actual_mode: VerticalConversionMode
    detection_method: Optional[str] = None
    sampled_frames: int = 0
    successful_detections: int = 0
    fallback_occurred: bool = False
    fallback_reason: Optional[str] = None
    tracking_metadata: Optional[Dict[str, Any]] = None
    output_filename: str
    output_path: Path
    width: int
    height: int
    file_size: int
    duration_seconds: float
    has_audio: bool
    status: str
    created_at: Optional[str] = None


# ---------------------------------------------------------------------------
# Configuration & Parameter Validation
# ---------------------------------------------------------------------------

def validate_vertical_dimensions(width: int, height: int) -> Tuple[int, int]:
    """
    Validate target portrait dimensions:
    - Both must be positive integers
    - Both must be even (required for yuv420p chroma subsampling)
    - Aspect ratio must match 9:16 within tolerance
    """
    if isinstance(width, bool) or isinstance(height, bool) or not (
        isinstance(width, int) and isinstance(height, int)
    ):
        raise InvalidDimensionsError("Output width and height must be integers.")

    if width <= 0 or height <= 0:
        raise InvalidDimensionsError(
            f"Output dimensions must be positive (got {width}x{height})."
        )

    if width % 2 != 0 or height % 2 != 0:
        raise InvalidDimensionsError(
            f"Output width and height must be even for yuv420p compatibility (got {width}x{height})."
        )

    ratio = width / height
    if abs(ratio - TARGET_ASPECT_RATIO) > ASPECT_RATIO_TOLERANCE:
        raise InvalidDimensionsError(
            f"Output dimensions {width}x{height} do not match required 9:16 aspect ratio."
        )

    return width, height


def resolve_conversion_mode(
    mode: Optional[Union[VerticalConversionMode, str]],
) -> VerticalConversionMode:
    """Resolve and validate the requested vertical conversion mode."""
    raw = mode if mode is not None else settings.vertical_default_mode
    if isinstance(raw, VerticalConversionMode):
        return raw
    if isinstance(raw, str):
        normalized = raw.strip().lower()
        for member in VerticalConversionMode:
            if member.value == normalized:
                return member
    raise UnsupportedConversionModeError(
        f"Unsupported vertical conversion mode '{raw}'. Supported modes: 'fit', 'center_crop', 'smart_crop'."
    )


def _validate_pad_color(pad_color: str) -> str:
    """Validate padding color string to prevent FFmpeg filtergraph injection."""
    cleaned = (pad_color or "").strip()
    if not cleaned or not _PAD_COLOR_PATTERN.match(cleaned):
        raise VerticalConversionError(
            f"Invalid padding color '{pad_color}'. Use a color name or hex value (e.g. 'black', '#0A0A0A')."
        )
    return cleaned


# ---------------------------------------------------------------------------
# FFmpeg Filter & Argument Builder
# ---------------------------------------------------------------------------

def build_vertical_filter_graph(
    mode: VerticalConversionMode,
    width: int,
    height: int,
    pad_color: str = "black",
    pixel_format: str = "yuv420p",
) -> str:
    """
    Build the FFmpeg `-vf` filter graph for 9:16 conversion.

    - Fit mode: Scales proportionally to fit inside `width x height` and pads
      remaining area centered on `pad_color`.
    - Center crop mode: Scales proportionally to fill `width x height` and crops
      excess horizontal/vertical content from the center.
    - Both modes apply `setsar=1` (square pixels) and `format=yuv420p`.
      FFmpeg's default `-autorotate` decodes rotation metadata upright before
      filtering, so `iw`/`ih` always reflect display orientation.
    """
    if mode == VerticalConversionMode.FIT:
        safe_color = _validate_pad_color(pad_color)
        return (
            f"scale=w={width}:h={height}:force_original_aspect_ratio=decrease:flags=lanczos,"
            f"pad=w={width}:h={height}:x=(ow-iw)/2:y=(oh-ih)/2:color={safe_color},"
            f"setsar=1,format={pixel_format}"
        )

    if mode == VerticalConversionMode.CENTER_CROP:
        return (
            f"scale=w={width}:h={height}:force_original_aspect_ratio=increase:flags=lanczos,"
            f"crop=w={width}:h={height}:x=(iw-ow)/2:y=(ih-oh)/2,"
            f"setsar=1,format={pixel_format}"
        )

    raise UnsupportedConversionModeError(f"Unsupported conversion mode: {mode}")


def build_vertical_ffmpeg_args(
    source_path: Path,
    output_path: Path,
    mode: VerticalConversionMode,
    width: int,
    height: int,
    has_audio: bool,
    pad_color: str = "black",
    vf_override: Optional[str] = None,
) -> List[str]:
    """Build complete FFmpeg argument list for vertical 9:16 conversion."""
    vf_chain = vf_override or build_vertical_filter_graph(
        mode=mode,
        width=width,
        height=height,
        pad_color=pad_color,
        pixel_format=settings.rendering_pixel_format,
    )

    args: List[str] = [
        "-y",
        "-i", str(source_path),
        "-vf", vf_chain,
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
        "-movflags", "+faststart",
        str(output_path),
    ])
    return args


# ---------------------------------------------------------------------------
# Output Validation via FFprobe
# ---------------------------------------------------------------------------

def validate_vertical_output(
    output_path: Path,
    expected_width: int,
    expected_height: int,
    expected_duration: float,
    expect_audio: bool,
    *,
    tolerance: Optional[float] = None,
) -> Dict[str, Any]:
    """
    Validate a converted 9:16 vertical MP4 clip using filesystem checks and FFprobe.

    Verifies:
    - File exists and size > 0 bytes
    - Valid MP4 container
    - Video stream exists with exact `expected_width x expected_height` and 9:16 ratio
    - Pixel format is `yuv420p`
    - Audio stream presence matches `expect_audio`
    - Duration is within tolerance of `expected_duration`
    """
    if not output_path.exists() or not output_path.is_file():
        raise VerticalValidationError("Converted vertical clip is missing from disk.")

    file_size = output_path.stat().st_size
    if file_size <= 0:
        raise VerticalValidationError("Converted vertical clip is empty (0 bytes).")

    if not is_ffprobe_available():
        raise FFprobeNotFoundError("FFprobe executable not found for vertical output validation.")

    success, meta, err_msg = extract_video_metadata(
        output_path, timeout=settings.ffprobe_timeout_seconds
    )
    if not success or not meta:
        raise VerticalValidationError(
            f"FFprobe validation failed for converted vertical clip: {err_msg or 'unknown error'}"
        )

    format_name = (meta.get("format_name") or "").lower()
    if "mp4" not in format_name:
        raise VerticalValidationError(
            f"Converted vertical clip container is not valid MP4 (got '{format_name}')."
        )

    if not meta.get("video_codec"):
        raise VerticalValidationError("Converted vertical clip is missing a video stream.")

    out_width = meta.get("width")
    out_height = meta.get("height")
    if out_width != expected_width or out_height != expected_height:
        raise VerticalValidationError(
            f"Converted vertical clip dimensions ({out_width}x{out_height}) "
            f"do not match expected {expected_width}x{expected_height}."
        )

    if abs((out_width / out_height) - TARGET_ASPECT_RATIO) > ASPECT_RATIO_TOLERANCE:
        raise VerticalValidationError(
            f"Converted vertical clip aspect ratio ({out_width}x{out_height}) is not 9:16."
        )

    pix_fmt = meta.get("pixel_format")
    if pix_fmt != settings.rendering_pixel_format:
        raise VerticalValidationError(
            f"Converted vertical clip pixel format '{pix_fmt}' does not match "
            f"expected '{settings.rendering_pixel_format}'."
        )

    out_has_audio = meta.get("audio_codec") is not None
    if expect_audio and not out_has_audio:
        raise VerticalValidationError(
            "Converted vertical clip is missing expected audio stream from source clip."
        )
    if not expect_audio and out_has_audio:
        raise VerticalValidationError(
            "Converted vertical clip unexpectedly contains an audio stream."
        )

    actual_duration = meta.get("duration_seconds")
    if actual_duration is None or actual_duration <= 0:
        raise VerticalValidationError("Converted vertical clip has missing or invalid duration.")

    effective_tolerance = (
        tolerance
        if tolerance is not None
        else settings.vertical_duration_tolerance_seconds
    )
    if expected_duration > 0:
        diff = abs(actual_duration - expected_duration)
        if diff > effective_tolerance:
            raise VerticalValidationError(
                f"Converted vertical clip duration ({actual_duration:.3f}s) deviates from "
                f"source duration ({expected_duration:.3f}s) by {diff:.3f}s "
                f"(tolerance: {effective_tolerance:.3f}s)."
            )

    return {
        "file_size": file_size,
        "duration_seconds": actual_duration,
        "width": out_width,
        "height": out_height,
        "pixel_format": pix_fmt,
        "has_audio": out_has_audio,
    }


# ---------------------------------------------------------------------------
# Internal Helpers
# ---------------------------------------------------------------------------

def _resolve_and_validate_source_clip(clip_id: str) -> Tuple[Dict[str, Any], Path]:
    """Resolve an extracted clip_id to its DB record and validated file path."""
    if not clip_id or not str(clip_id).strip():
        raise SourceClipNotFoundError("Source clip ID cannot be empty.")

    clip_record = get_clip_by_id(clip_id)
    if not clip_record:
        raise SourceClipNotFoundError(f"Extracted clip '{clip_id}' not found.")

    stored_filename = clip_record.get("stored_filename")
    if not stored_filename:
        raise SourceClipFileNotFoundError(
            f"Extracted clip '{clip_id}' has no stored filename."
        )

    rendered_dir_resolved = settings.rendered_dir.resolve()
    source_path = (rendered_dir_resolved / stored_filename).resolve()

    if not source_path.is_relative_to(rendered_dir_resolved):
        raise VerticalConversionError(
            "Resolved source clip path escapes managed rendered directory."
        )

    if not source_path.exists() or not source_path.is_file():
        raise SourceClipFileNotFoundError(
            f"Source clip file for '{clip_id}' is missing from disk."
        )

    return clip_record, source_path


def _check_disk_space(target_dir: Path) -> None:
    """Ensure sufficient free disk space exists before starting conversion."""
    min_bytes = settings.clip_extraction_min_free_disk_mb * 1024 * 1024
    if min_bytes <= 0:
        return

    target_dir.mkdir(parents=True, exist_ok=True)
    usage = shutil.disk_usage(target_dir)
    if usage.free < min_bytes:
        raise InsufficientDiskSpaceError(
            f"Insufficient disk space for vertical conversion "
            f"(available: {usage.free // (1024 * 1024)} MB, "
            f"required: {settings.clip_extraction_min_free_disk_mb} MB)."
        )


# ---------------------------------------------------------------------------
# Main Conversion Entry Point
# ---------------------------------------------------------------------------

def convert_clip_to_vertical(
    clip_id: str,
    *,
    mode: Optional[Union[VerticalConversionMode, str]] = None,
    width: Optional[int] = None,
    height: Optional[int] = None,
    pad_color: Optional[str] = None,
    timeout: Optional[float] = None,
    duration_tolerance: Optional[float] = None,
    detector: Optional[SubjectDetector] = None,
) -> VerticalConversionResult:
    """
    Convert an existing extracted MP4 clip into a 9:16 portrait MP4 variant.

    Supports `fit`, `center_crop`, and `smart_crop` (with automatic fallback
    to `center_crop` when subject detection is unavailable or yields no subjects).
    Preserves the original extracted clip untouched and records the converted
    variant in the `clip_variants` SQLite table.
    """
    resolved_mode = resolve_conversion_mode(mode)
    target_w, target_h = validate_vertical_dimensions(
        width if width is not None else settings.vertical_output_width,
        height if height is not None else settings.vertical_output_height,
    )
    resolved_pad_color = _validate_pad_color(
        pad_color if pad_color is not None else settings.vertical_fit_pad_color
    )

    clip_record, source_path = _resolve_and_validate_source_clip(clip_id)

    if not is_ffmpeg_available():
        raise FFmpegNotFoundError(
            "FFmpeg executable not found. Ensure FFmpeg is installed or FFMPEG_PATH is configured."
        )
    if not is_ffprobe_available():
        raise FFprobeNotFoundError(
            "FFprobe executable not found. Ensure FFprobe is installed or FFPROBE_PATH is configured."
        )

    probe_ok, source_meta, probe_err = extract_video_metadata(
        source_path, timeout=settings.ffprobe_timeout_seconds
    )
    if not probe_ok or not source_meta:
        raise CorruptSourceClipError(
            f"Unable to inspect source clip: {probe_err or 'invalid media container'}"
        )

    source_duration = source_meta.get("duration_seconds")
    if source_duration is None or source_duration <= 0:
        raise CorruptSourceClipError(
            "Source clip metadata has missing or non-positive duration."
        )

    source_has_audio = source_meta.get("audio_codec") is not None

    _check_disk_space(settings.rendered_dir)

    # Smart crop frame analysis (or direct fit/center_crop)
    actual_mode = resolved_mode
    detection_method: Optional[str] = None
    sampled_frames = 0
    successful_detections = 0
    fallback_occurred = False
    fallback_reason: Optional[str] = None
    tracking_dict: Optional[Dict[str, Any]] = None
    vf_override: Optional[str] = None

    if resolved_mode == VerticalConversionMode.SMART_CROP:
        smart_plan: SmartCropPlan = analyze_clip_for_smart_crop(
            source_path=source_path,
            target_width=target_w,
            target_height=target_h,
            detector=detector,
        )
        detection_method = smart_plan.detection_method
        sampled_frames = smart_plan.sampled_frames
        successful_detections = smart_plan.successful_detections
        fallback_occurred = smart_plan.fallback_occurred
        fallback_reason = smart_plan.fallback_reason
        tracking_dict = smart_plan.to_metadata_dict()

        if smart_plan.fallback_occurred:
            actual_mode = VerticalConversionMode.CENTER_CROP
        else:
            actual_mode = VerticalConversionMode.SMART_CROP
            vf_override = build_smart_crop_filter_graph(
                smart_plan,
                target_width=target_w,
                target_height=target_h,
                pixel_format=settings.rendering_pixel_format,
            )

    variant_id = str(uuid.uuid4())
    output_path = generate_rendered_filename(
        prefix=f"vertical_{actual_mode.value}_{variant_id[:8]}",
        extension=settings.rendering_container,
        output_dir=settings.rendered_dir,
    )

    tracking_json = json.dumps(tracking_dict) if tracking_dict is not None else None

    variant_row = create_clip_variant_record(
        variant_id=variant_id,
        source_clip_id=clip_id,
        video_id=clip_record["video_id"],
        conversion_mode=resolved_mode.value,
        requested_mode=resolved_mode.value,
        actual_mode=actual_mode.value,
        detection_method=detection_method,
        sampled_frames=sampled_frames,
        successful_detections=successful_detections,
        fallback_occurred=fallback_occurred,
        fallback_reason=fallback_reason,
        tracking_metadata=tracking_json,
        width=target_w,
        height=target_h,
        status="PROCESSING",
    )

    args = build_vertical_ffmpeg_args(
        source_path=source_path,
        output_path=output_path,
        mode=actual_mode,
        width=target_w,
        height=target_h,
        has_audio=source_has_audio,
        pad_color=resolved_pad_color,
        vf_override=vf_override,
    )

    try:
        execute_ffmpeg_command(
            args=args,
            output_path=output_path,
            input_paths=[source_path],
            timeout=timeout,
            overwrite=False,
        )

        validation = validate_vertical_output(
            output_path=output_path,
            expected_width=target_w,
            expected_height=target_h,
            expected_duration=source_duration,
            expect_audio=source_has_audio,
            tolerance=duration_tolerance,
        )
    except Exception as exc:
        cleanup_rendered_file(output_path)
        sanitized_msg = sanitize_rendering_error(
            str(exc), known_paths=[source_path, output_path]
        )
        update_clip_variant_record(
            variant_id=variant_id,
            status="FAILED",
            error_message=sanitized_msg,
        )
        logger.error(
            "Vertical conversion failed for clip=%s variant=%s mode=%s: %s",
            clip_id,
            variant_id,
            resolved_mode.value,
            sanitized_msg,
        )
        raise

    updated_row = update_clip_variant_record(
        variant_id=variant_id,
        status="COMPLETED",
        output_filename=output_path.name,
        file_size=validation["file_size"],
        duration_seconds=validation["duration_seconds"],
        error_message=None,
    )

    logger.info(
        "Converted clip %s -> vertical variant %s (requested=%s, actual=%s, %dx%d, %d bytes)",
        clip_id,
        variant_id,
        resolved_mode.value,
        actual_mode.value,
        target_w,
        target_h,
        validation["file_size"],
    )

    return VerticalConversionResult(
        variant_id=variant_id,
        source_clip_id=clip_id,
        video_id=clip_record["video_id"],
        conversion_mode=resolved_mode,
        requested_mode=resolved_mode,
        actual_mode=actual_mode,
        detection_method=detection_method,
        sampled_frames=sampled_frames,
        successful_detections=successful_detections,
        fallback_occurred=fallback_occurred,
        fallback_reason=fallback_reason,
        tracking_metadata=tracking_dict,
        output_filename=output_path.name,
        output_path=output_path,
        width=target_w,
        height=target_h,
        file_size=validation["file_size"],
        duration_seconds=validation["duration_seconds"],
        has_audio=validation["has_audio"],
        status="COMPLETED",
        created_at=(updated_row or variant_row).get("created_at"),
    )
