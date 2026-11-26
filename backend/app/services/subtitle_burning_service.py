"""
Subtitle Styling & Burning Service for Clippora (Phase 5, Task 5.6).

Permanently burns synchronized SRT/WebVTT subtitles into rendered MP4 clips
using FFmpeg's `subtitles` (libass) filter, configurable styling presets,
safe-area margins for 720x1280 vertical video, and FFprobe output validation.
"""

import json
import logging
import os
import re
import shutil
import subprocess
import uuid
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

from pydantic import BaseModel, Field, field_validator

from app.core.config import settings
from app.db.database import (
    create_burned_clip_record,
    get_clip_by_id,
    get_clip_variant_by_id,
    get_subtitle_by_id,
    list_clip_variants_by_clip_id,
    list_subtitles_by_clip_id,
    update_burned_clip_record,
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
    resolve_ffmpeg_path,
    sanitize_rendering_error,
)
from app.services.video_metadata import extract_video_metadata

logger = logging.getLogger(__name__)

_HEX_COLOR_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")
_SAFE_FONT_RE = re.compile(r"^[a-zA-Z0-9 _-]+$")

# Standard Windows font family -> known TTF filenames in C:\Windows\Fonts
_WINDOWS_FONT_FILES: Dict[str, List[str]] = {
    "arial": ["arial.ttf", "arialbd.ttf"],
    "segoe ui": ["segoeui.ttf", "segoeuib.ttf"],
    "calibri": ["calibri.ttf", "calibrib.ttf"],
    "tahoma": ["tahoma.ttf", "tahomabd.ttf"],
    "verdana": ["verdana.ttf", "verdanab.ttf"],
    "times new roman": ["times.ttf", "timesbd.ttf"],
    "consolas": ["consola.ttf", "consolab.ttf"],
    "impact": ["impact.ttf"],
}


# ---------------------------------------------------------------------------
# Enums, Exceptions & Style Models
# ---------------------------------------------------------------------------

class SubtitleStylePreset(str, Enum):
    """Supported subtitle burning style presets."""

    CLASSIC = "classic"
    BOLD_SHORTS = "bold_shorts"
    MINIMAL = "minimal"
    CUSTOM = "custom"


class SubtitleBurnError(RenderingError):
    """Base exception for subtitle styling and burning failures."""
    pass


class BurnSourceClipNotFoundError(SubtitleBurnError):
    """Raised when the source clip or variant cannot be found."""
    pass


class BurnSubtitleNotFoundError(SubtitleBurnError):
    """Raised when no valid subtitle record or file exists for the clip."""
    pass


class InvalidSubtitleStyleError(SubtitleBurnError):
    """Raised when style preset or custom style parameters are invalid."""
    pass


class SubtitleFilterUnavailableError(SubtitleBurnError):
    """Raised when FFmpeg lacks the `subtitles` (libass) video filter."""
    pass


class FontNotFoundError(SubtitleBurnError):
    """Raised when the requested subtitle font is unavailable on the system."""
    pass


class BurnOutputValidationError(SubtitleBurnError):
    """Raised when the subtitle-burned output fails FFprobe validation."""
    pass


class SubtitleStyleConfig(BaseModel):
    """Configuration for subtitle typography, colors, and safe-area positioning."""

    preset: SubtitleStylePreset = SubtitleStylePreset.CLASSIC
    font_family: str = Field(default="Arial")
    font_size: int = Field(default=42, ge=14, le=120)
    bold: bool = False
    text_color: str = Field(default="#FFFFFF")
    outline_color: str = Field(default="#000000")
    outline_thickness: int = Field(default=2, ge=0, le=12)
    background_color: str = Field(default="#000000")
    background_opacity: float = Field(default=0.55, ge=0.0, le=1.0)
    border_style: int = Field(default=3, ge=1, le=3)
    alignment: int = Field(default=2, ge=1, le=9)
    margin_v: int = Field(default=140, ge=20, le=500)
    margin_l: int = Field(default=48, ge=10, le=200)
    margin_r: int = Field(default=48, ge=10, le=200)
    max_line_width: Optional[int] = Field(default=None, ge=10, le=80)

    @field_validator("text_color", "outline_color", "background_color")
    @classmethod
    def _validate_hex_color(cls, v: str) -> str:
        if not isinstance(v, str) or not _HEX_COLOR_RE.match(v.strip()):
            raise ValueError(f"Invalid hex color '{v}'. Expected #RRGGBB format.")
        return v.strip().upper()

    @field_validator("font_family")
    @classmethod
    def _validate_font_name(cls, v: str) -> str:
        cleaned = (v or "").strip()
        if not cleaned or not _SAFE_FONT_RE.match(cleaned):
            raise ValueError(
                f"Invalid font family '{v}'. Only alphanumeric characters, spaces, '-' and '_' are allowed."
            )
        return cleaned


class SubtitleBurnResult(BaseModel):
    """Structured result of a completed subtitle-burned clip render."""

    burned_id: str
    source_clip_id: str
    source_variant_id: Optional[str] = None
    subtitle_id: str
    video_id: str
    style_preset: SubtitleStylePreset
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
# Style Presets & ASS Formatting
# ---------------------------------------------------------------------------

def resolve_subtitle_style(
    preset: Optional[Union[SubtitleStylePreset, str]] = None,
    custom_style: Optional[Union[SubtitleStyleConfig, Dict[str, Any]]] = None,
) -> SubtitleStyleConfig:
    """Resolve a preset or custom subtitle styling configuration for 720x1280."""
    raw_preset = preset if preset is not None else settings.subtitle_burn_default_preset
    resolved_preset: Optional[SubtitleStylePreset] = None

    if isinstance(raw_preset, SubtitleStylePreset):
        resolved_preset = raw_preset
    elif isinstance(raw_preset, str):
        norm = raw_preset.strip().lower()
        for member in SubtitleStylePreset:
            if member.value == norm:
                resolved_preset = member
                break

    if resolved_preset is None:
        raise InvalidSubtitleStyleError(
            f"Unsupported subtitle style preset '{raw_preset}'. "
            "Supported presets: 'classic', 'bold_shorts', 'minimal', 'custom'."
        )

    default_font = settings.subtitle_burn_font_family
    default_mv = settings.subtitle_burn_margin_v
    default_mh = settings.subtitle_burn_margin_h

    if resolved_preset == SubtitleStylePreset.CLASSIC:
        return SubtitleStyleConfig(
            preset=SubtitleStylePreset.CLASSIC,
            font_family=default_font,
            font_size=42,
            bold=False,
            text_color="#FFFFFF",
            outline_color="#000000",
            outline_thickness=2,
            background_color="#000000",
            background_opacity=0.55,
            border_style=3,
            alignment=2,
            margin_v=default_mv,
            margin_l=default_mh,
            margin_r=default_mh,
        )

    if resolved_preset == SubtitleStylePreset.BOLD_SHORTS:
        return SubtitleStyleConfig(
            preset=SubtitleStylePreset.BOLD_SHORTS,
            font_family=default_font,
            font_size=50,
            bold=True,
            text_color="#FFFFFF",
            outline_color="#000000",
            outline_thickness=4,
            background_color="#000000",
            background_opacity=0.0,
            border_style=1,
            alignment=2,
            margin_v=min(500, default_mv + 10),
            margin_l=default_mh,
            margin_r=default_mh,
        )

    if resolved_preset == SubtitleStylePreset.MINIMAL:
        return SubtitleStyleConfig(
            preset=SubtitleStylePreset.MINIMAL,
            font_family=default_font,
            font_size=38,
            bold=False,
            text_color="#FFFFFF",
            outline_color="#000000",
            outline_thickness=1,
            background_color="#000000",
            background_opacity=0.35,
            border_style=3,
            alignment=2,
            margin_v=max(20, default_mv - 10),
            margin_l=default_mh,
            margin_r=default_mh,
        )

    # Custom preset
    if custom_style is None:
        return SubtitleStyleConfig(
            preset=SubtitleStylePreset.CUSTOM,
            font_family=default_font,
            margin_v=default_mv,
            margin_l=default_mh,
            margin_r=default_mh,
        )
    try:
        if isinstance(custom_style, SubtitleStyleConfig):
            return custom_style.model_copy(update={"preset": SubtitleStylePreset.CUSTOM})
        return SubtitleStyleConfig(**{**custom_style, "preset": SubtitleStylePreset.CUSTOM})
    except Exception as exc:
        raise InvalidSubtitleStyleError(f"Invalid custom subtitle style: {exc}") from exc


def hex_to_ass_color(hex_color: str, opacity: float = 1.0) -> str:
    """
    Convert `#RRGGBB` and opacity `[0.0, 1.0]` into ASS `&HAABBGGRR` color format.
    In ASS, alpha `00` is fully opaque and `FF` is fully transparent.
    """
    cleaned = hex_color.strip().lstrip("#")
    r = cleaned[0:2].upper()
    g = cleaned[2:4].upper()
    b = cleaned[4:6].upper()
    alpha_byte = max(0, min(255, int(round((1.0 - opacity) * 255.0))))
    return f"&H{alpha_byte:02X}{b}{g}{r}"


def build_force_style_string(style: SubtitleStyleConfig) -> str:
    """Build the ASS `force_style` parameter string for FFmpeg's `subtitles` filter."""
    primary_col = hex_to_ass_color(style.text_color, opacity=1.0)
    outline_col = hex_to_ass_color(style.outline_color, opacity=1.0)
    back_col = hex_to_ass_color(style.background_color, opacity=style.background_opacity)
    bold_flag = -1 if style.bold else 0

    return (
        f"FontName={style.font_family},"
        f"FontSize={style.font_size},"
        f"Bold={bold_flag},"
        f"PrimaryColour={primary_col},"
        f"OutlineColour={outline_col},"
        f"BackColour={back_col},"
        f"BorderStyle={style.border_style},"
        f"Outline={style.outline_thickness},"
        f"Shadow=0,"
        f"Alignment={style.alignment},"
        f"MarginV={style.margin_v},"
        f"MarginL={style.margin_l},"
        f"MarginR={style.margin_r}"
    )


# ---------------------------------------------------------------------------
# FFmpeg Capability, Font Validation & Path Escaping
# ---------------------------------------------------------------------------

def is_subtitles_filter_available(timeout: float = 5.0) -> bool:
    """Check whether the active FFmpeg binary supports the `subtitles` (libass) filter."""
    ffmpeg_bin = resolve_ffmpeg_path()
    if not ffmpeg_bin:
        return False
    try:
        res = subprocess.run(
            [str(ffmpeg_bin), "-hide_banner", "-filters"],
            capture_output=True,
            text=True,
            timeout=timeout,
            shell=False,
            check=False,
        )
        if res.returncode != 0:
            return False
        return any(
            re.search(r"\bsubtitles\b", line) is not None
            for line in res.stdout.splitlines()
        )
    except (subprocess.TimeoutExpired, OSError):
        return False


def validate_font_availability(font_family: str) -> str:
    """
    Verify that the requested font family is available locally without downloading fonts.
    Returns the validated font family name or raises FontNotFoundError.
    """
    cleaned = (font_family or "").strip()
    if not cleaned or not _SAFE_FONT_RE.match(cleaned):
        raise InvalidSubtitleStyleError(f"Invalid font family '{font_family}'.")

    if os.name == "nt":
        win_fonts = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
        local_fonts = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "Windows" / "Fonts"
        known_files = _WINDOWS_FONT_FILES.get(cleaned.lower())

        if known_files:
            for fname in known_files:
                if (win_fonts / fname).is_file() or (local_fonts / fname).is_file():
                    return cleaned
            raise FontNotFoundError(
                f"Required font '{cleaned}' was not found in system Fonts directory."
            )

        # Fallback scan for arbitrary family names in Windows Fonts directory
        token = cleaned.lower().replace(" ", "")
        for fdir in (win_fonts, local_fonts):
            if fdir.is_dir():
                for item in fdir.iterdir():
                    if item.suffix.lower() in {".ttf", ".otf", ".ttc"} and token in item.stem.lower():
                        return cleaned

        raise FontNotFoundError(
            f"Requested font family '{cleaned}' was not found on this Windows system."
        )

    # POSIX / Linux font check via fc-list when available
    fc_list = shutil.which("fc-list")
    if fc_list:
        res = subprocess.run(
            [fc_list, f":family={cleaned}", "file"],
            capture_output=True,
            text=True,
            timeout=5.0,
            shell=False,
            check=False,
        )
        if res.returncode == 0 and res.stdout.strip():
            return cleaned
        raise FontNotFoundError(f"Requested font family '{cleaned}' not found via fontconfig.")

    return cleaned


def escape_ffmpeg_filter_path(file_path: Path) -> str:
    """
    Safely escape a filesystem path (including Windows drive colons and backslashes)
    for use inside FFmpeg `-vf subtitles=filename='...'`.
    """
    posix_str = str(file_path).replace("\\", "/")
    escaped = (
        posix_str
        .replace(":", "\\:")
        .replace("'", "\\'")
        .replace("[", "\\[")
        .replace("]", "\\]")
    )
    return escaped


def build_subtitle_burn_vf(
    subtitle_path: Path,
    style: SubtitleStyleConfig,
    width: int,
    height: int,
) -> str:
    """Build the complete FFmpeg `-vf` filter string for subtitle burning."""
    escaped_sub = escape_ffmpeg_filter_path(subtitle_path)
    force_style = build_force_style_string(style)
    return (
        f"subtitles=filename='{escaped_sub}'"
        f":original_size={width}x{height}"
        f":charenc=UTF-8"
        f":force_style='{force_style}'"
    )


def build_subtitle_burn_ffmpeg_args(
    source_path: Path,
    subtitle_path: Path,
    output_path: Path,
    style: SubtitleStyleConfig,
    width: int,
    height: int,
    has_audio: bool,
) -> List[str]:
    """Build safe argument list for burning subtitles into a rendered clip."""
    vf_chain = build_subtitle_burn_vf(subtitle_path, style, width, height)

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
# Output Validation & Helpers
# ---------------------------------------------------------------------------

def validate_burned_output(
    output_path: Path,
    expected_width: int,
    expected_height: int,
    expected_duration: float,
    expect_audio: bool,
    *,
    tolerance: Optional[float] = None,
) -> Dict[str, Any]:
    """Validate the subtitle-burned MP4 clip via filesystem checks and FFprobe."""
    if not output_path.exists() or not output_path.is_file():
        raise BurnOutputValidationError("Burned clip file is missing from disk.")

    file_size = output_path.stat().st_size
    if file_size <= 0:
        raise BurnOutputValidationError("Burned clip file is empty (0 bytes).")

    if not is_ffprobe_available():
        raise FFprobeNotFoundError("FFprobe executable not found for burned clip validation.")

    success, meta, err_msg = extract_video_metadata(
        output_path, timeout=settings.ffprobe_timeout_seconds
    )
    if not success or not meta:
        raise BurnOutputValidationError(
            f"FFprobe validation failed for burned clip: {err_msg or 'unknown error'}"
        )

    format_name = (meta.get("format_name") or "").lower()
    if "mp4" not in format_name:
        raise BurnOutputValidationError(
            f"Burned clip container is not valid MP4 (got '{format_name}')."
        )

    if not meta.get("video_codec"):
        raise BurnOutputValidationError("Burned clip is missing a video stream.")

    out_w = meta.get("width")
    out_h = meta.get("height")
    if out_w != expected_width or out_h != expected_height:
        raise BurnOutputValidationError(
            f"Burned clip resolution ({out_w}x{out_h}) does not match expected {expected_width}x{expected_height}."
        )

    out_has_audio = meta.get("audio_codec") is not None
    if expect_audio and not out_has_audio:
        raise BurnOutputValidationError("Burned clip is missing expected audio stream.")
    if not expect_audio and out_has_audio:
        raise BurnOutputValidationError("Burned clip unexpectedly contains an audio stream.")

    actual_dur = meta.get("duration_seconds")
    if actual_dur is None or actual_dur <= 0:
        raise BurnOutputValidationError("Burned clip has missing or invalid duration.")

    eff_tol = tolerance if tolerance is not None else settings.vertical_duration_tolerance_seconds
    if expected_duration > 0 and abs(actual_dur - expected_duration) > eff_tol:
        raise BurnOutputValidationError(
            f"Burned clip duration ({actual_dur:.3f}s) deviates from source ({expected_duration:.3f}s)."
        )

    return {
        "file_size": file_size,
        "width": out_w,
        "height": out_h,
        "duration_seconds": actual_dur,
        "has_audio": out_has_audio,
    }


def _resolve_source_video_and_subtitle(
    clip_id: str,
    variant_id: Optional[str],
    subtitle_id: Optional[str],
) -> Tuple[Dict[str, Any], Optional[str], Path, Dict[str, Any], Path]:
    """Resolve source clip/variant video path and subtitle path securely."""
    if not clip_id or not str(clip_id).strip():
        raise BurnSourceClipNotFoundError("Clip ID cannot be empty.")

    clip_record = get_clip_by_id(clip_id)
    if not clip_record:
        raise BurnSourceClipNotFoundError(f"Clip '{clip_id}' not found.")

    rendered_dir_resolved = settings.rendered_dir.resolve()
    resolved_variant_id: Optional[str] = None
    source_filename: Optional[str] = None

    if variant_id is not None:
        variant = get_clip_variant_by_id(variant_id)
        if not variant or variant.get("source_clip_id") != clip_id:
            raise BurnSourceClipNotFoundError(
                f"Clip variant '{variant_id}' not found for clip '{clip_id}'."
            )
        if variant.get("status") != "COMPLETED" or not variant.get("output_filename"):
            raise BurnSourceClipNotFoundError(
                f"Clip variant '{variant_id}' is not completed."
            )
        resolved_variant_id = variant_id
        source_filename = variant["output_filename"]
    else:
        # Prefer latest completed vertical variant if available, else base extracted clip
        variants = [
            v for v in list_clip_variants_by_clip_id(clip_id)
            if v.get("status") == "COMPLETED" and v.get("output_filename")
        ]
        if variants:
            latest_var = variants[-1]
            resolved_variant_id = latest_var["id"]
            source_filename = latest_var["output_filename"]
        else:
            source_filename = clip_record.get("stored_filename")

    if not source_filename:
        raise BurnSourceClipNotFoundError(f"No rendered video file found for clip '{clip_id}'.")

    source_path = (rendered_dir_resolved / source_filename).resolve()
    if not source_path.is_relative_to(rendered_dir_resolved) or not source_path.is_file():
        raise BurnSourceClipNotFoundError(f"Source rendered video file missing for clip '{clip_id}'.")

    # Resolve subtitle file
    subtitles_dir_resolved = settings.subtitles_dir.resolve()
    sub_record: Optional[Dict[str, Any]] = None
    if subtitle_id is not None:
        sub_record = get_subtitle_by_id(subtitle_id)
        if not sub_record or sub_record.get("clip_id") != clip_id:
            raise BurnSubtitleNotFoundError(
                f"Subtitle '{subtitle_id}' not found for clip '{clip_id}'."
            )
    else:
        subs = [
            s for s in list_subtitles_by_clip_id(clip_id)
            if s.get("status") == "COMPLETED" and s.get("stored_filename")
        ]
        if subs:
            sub_record = subs[-1]

    if not sub_record or not sub_record.get("stored_filename"):
        raise BurnSubtitleNotFoundError(f"No completed subtitle file found for clip '{clip_id}'.")

    sub_path = (subtitles_dir_resolved / sub_record["stored_filename"]).resolve()
    if not sub_path.is_relative_to(subtitles_dir_resolved) or not sub_path.is_file():
        raise BurnSubtitleNotFoundError(f"Subtitle file is missing from disk for clip '{clip_id}'.")

    if sub_path.suffix.lower() not in {".srt", ".vtt"}:
        raise BurnSubtitleNotFoundError(
            f"Unsupported subtitle file format '{sub_path.suffix}'."
        )

    return clip_record, resolved_variant_id, source_path, sub_record, sub_path


def _check_disk_space(target_dir: Path) -> None:
    min_bytes = settings.clip_extraction_min_free_disk_mb * 1024 * 1024
    if min_bytes <= 0:
        return
    target_dir.mkdir(parents=True, exist_ok=True)
    usage = shutil.disk_usage(target_dir)
    if usage.free < min_bytes:
        raise InsufficientDiskSpaceError(
            f"Insufficient disk space for subtitle burning "
            f"(available: {usage.free // (1024 * 1024)} MB, "
            f"required: {settings.clip_extraction_min_free_disk_mb} MB)."
        )


# ---------------------------------------------------------------------------
# Main Subtitle Burning Entry Point
# ---------------------------------------------------------------------------

def burn_subtitles_into_clip(
    clip_id: str,
    *,
    preset: Optional[Union[SubtitleStylePreset, str]] = None,
    custom_style: Optional[Union[SubtitleStyleConfig, Dict[str, Any]]] = None,
    variant_id: Optional[str] = None,
    subtitle_id: Optional[str] = None,
    timeout: Optional[float] = None,
    duration_tolerance: Optional[float] = None,
) -> SubtitleBurnResult:
    """
    Permanently burn synchronized SRT/WebVTT subtitles into a rendered clip
    using FFmpeg's `subtitles` filter and persist the result in `burned_clips`.
    """
    style = resolve_subtitle_style(preset=preset, custom_style=custom_style)

    clip_record, resolved_variant_id, source_path, sub_record, sub_path = (
        _resolve_source_video_and_subtitle(clip_id, variant_id, subtitle_id)
    )

    if not is_ffmpeg_available():
        raise FFmpegNotFoundError(
            "FFmpeg executable not found. Ensure FFmpeg is installed or FFMPEG_PATH is configured."
        )
    if not is_ffprobe_available():
        raise FFprobeNotFoundError(
            "FFprobe executable not found. Ensure FFprobe is installed or FFPROBE_PATH is configured."
        )
    if not is_subtitles_filter_available():
        raise SubtitleFilterUnavailableError(
            "FFmpeg 'subtitles' (libass) filter is unavailable in the installed FFmpeg build."
        )

    validate_font_availability(style.font_family)

    probe_ok, source_meta, probe_err = extract_video_metadata(
        source_path, timeout=settings.ffprobe_timeout_seconds
    )
    if not probe_ok or not source_meta:
        raise SubtitleBurnError(
            f"Unable to inspect source clip: {probe_err or 'invalid media container'}"
        )

    src_w = source_meta.get("width")
    src_h = source_meta.get("height")
    src_dur = source_meta.get("duration_seconds")
    if not src_w or not src_h or not src_dur or src_dur <= 0:
        raise SubtitleBurnError("Source clip has invalid dimensions or duration.")

    source_has_audio = source_meta.get("audio_codec") is not None

    _check_disk_space(settings.rendered_dir)

    burned_id = str(uuid.uuid4())
    output_path = generate_rendered_filename(
        prefix=f"burned_{style.preset.value}_{burned_id[:8]}",
        extension=settings.rendering_container,
        output_dir=settings.rendered_dir,
    )

    burned_row = create_burned_clip_record(
        burned_id=burned_id,
        source_clip_id=clip_id,
        source_variant_id=resolved_variant_id,
        subtitle_id=sub_record["id"],
        video_id=clip_record["video_id"],
        style_preset=style.preset.value,
        style_config=json.dumps(style.model_dump(mode="json")),
        status="PROCESSING",
    )

    args = build_subtitle_burn_ffmpeg_args(
        source_path=source_path,
        subtitle_path=sub_path,
        output_path=output_path,
        style=style,
        width=int(src_w),
        height=int(src_h),
        has_audio=source_has_audio,
    )

    try:
        execute_ffmpeg_command(
            args=args,
            output_path=output_path,
            input_paths=[source_path, sub_path],
            timeout=timeout,
            overwrite=False,
        )

        validation = validate_burned_output(
            output_path=output_path,
            expected_width=int(src_w),
            expected_height=int(src_h),
            expected_duration=float(src_dur),
            expect_audio=source_has_audio,
            tolerance=duration_tolerance,
        )
    except Exception as exc:
        cleanup_rendered_file(output_path)
        sanitized_msg = sanitize_rendering_error(
            str(exc), known_paths=[source_path, sub_path, output_path]
        )
        update_burned_clip_record(
            burned_id=burned_id,
            status="FAILED",
            error_message=sanitized_msg,
        )
        logger.error(
            "Subtitle burning failed for clip=%s burned=%s preset=%s: %s",
            clip_id,
            burned_id,
            style.preset.value,
            sanitized_msg,
        )
        raise

    updated_row = update_burned_clip_record(
        burned_id=burned_id,
        status="COMPLETED",
        output_filename=output_path.name,
        width=validation["width"],
        height=validation["height"],
        file_size=validation["file_size"],
        duration_seconds=validation["duration_seconds"],
        error_message=None,
    )

    logger.info(
        "Burned subtitles (%s) for clip=%s -> %s (%dx%d, %d bytes)",
        style.preset.value,
        clip_id,
        output_path.name,
        validation["width"],
        validation["height"],
        validation["file_size"],
    )

    return SubtitleBurnResult(
        burned_id=burned_id,
        source_clip_id=clip_id,
        source_variant_id=resolved_variant_id,
        subtitle_id=sub_record["id"],
        video_id=clip_record["video_id"],
        style_preset=style.preset,
        output_filename=output_path.name,
        output_path=output_path,
        width=validation["width"],
        height=validation["height"],
        file_size=validation["file_size"],
        duration_seconds=validation["duration_seconds"],
        has_audio=validation["has_audio"],
        status="COMPLETED",
        created_at=(updated_row or burned_row).get("created_at"),
    )
