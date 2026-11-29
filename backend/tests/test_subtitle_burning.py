"""
Comprehensive unit and integration tests for Phase 5, Task 5.6:
Subtitle Styling & Burning.
Uses Python standard library without requiring pytest.
"""

import hashlib
import json
import subprocess
import sys
import tempfile
import uuid
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import settings
from app.db.database import (
    create_clip_record,
    create_subtitle_record,
    delete_clip_by_id,
    get_burned_clip_by_id,
    init_db,
    insert_video,
    list_burned_clips_by_clip_id,
    update_clip_record,
    update_subtitle_record,
)
from app.services.rendering_service import (
    RenderingTimeoutError,
    resolve_ffmpeg_path,
    resolve_ffprobe_path,
)
from app.services.subtitle_burning_service import (
    BurnSourceClipNotFoundError,
    BurnSubtitleNotFoundError,
    FontNotFoundError,
    InvalidSubtitleStyleError,
    SubtitleBurnResult,
    SubtitleFilterUnavailableError,
    SubtitleStylePreset,
    build_force_style_string,
    burn_subtitles_into_clip,
    escape_ffmpeg_filter_path,
    hex_to_ass_color,
    is_subtitles_filter_available,
    resolve_subtitle_style,
    validate_font_availability,
)


@contextmanager
def isolated_env():
    """Temporarily point settings.storage_dir to an isolated directory and init SQLite."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_storage = Path(tmp_dir).resolve()
        with patch.object(settings, "storage_dir", tmp_storage):
            init_db()
            yield tmp_storage


@contextmanager
def assert_raises(expected_exception, match_pattern=None):
    """Assert that the block raises expected_exception."""
    try:
        yield
    except expected_exception as exc:
        if match_pattern and match_pattern.lower() not in str(exc).lower():
            raise AssertionError(f"Expected '{match_pattern}' in '{exc}'")
        return
    except Exception as exc:
        raise AssertionError(
            f"Expected {expected_exception.__name__}, got {type(exc).__name__}: {exc}"
        )
    raise AssertionError(f"Expected {expected_exception.__name__}, but nothing was raised.")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()


def seed_vertical_clip_and_subtitle(
    *,
    duration: float = 2.0,
    with_audio: bool = True,
    srt_text: str | None = None,
) -> tuple[str, str, str, Path, Path]:
    """Generate a synthetic 720x1280 vertical MP4 + SRT file and register in SQLite."""
    ffmpeg_bin = resolve_ffmpeg_path()
    assert ffmpeg_bin is not None, "FFmpeg must be available"

    video_id = str(uuid.uuid4())
    clip_id = str(uuid.uuid4())
    sub_id = str(uuid.uuid4())

    insert_video(
        video_id=video_id,
        original_filename="master.mp4",
        stored_filename=f"{video_id}.mp4",
        file_size=1024,
        mime_type="video/mp4",
    )

    clip_path = settings.rendered_dir / f"vert_{clip_id[:8]}.mp4"
    clip_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        str(ffmpeg_bin),
        "-y",
        "-f", "lavfi",
        "-i", f"testsrc=size=720x1280:rate=25:duration={duration}",
    ]
    if with_audio:
        cmd.extend([
            "-f", "lavfi",
            "-i", f"sine=frequency=440:sample_rate=44100:duration={duration}",
            "-c:a", "aac",
            "-shortest",
        ])
    else:
        cmd.append("-an")
    cmd.extend(["-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "ultrafast", str(clip_path)])
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=30.0, shell=False)
    assert res.returncode == 0, f"Failed to create vertical fixture: {res.stderr}"

    create_clip_record(
        clip_id=clip_id,
        video_id=video_id,
        candidate_id=f"cand-{clip_id[:8]}",
        start_time=0.0,
        end_time=duration,
        requested_duration=duration,
        status="COMPLETED",
    )
    update_clip_record(
        clip_id=clip_id,
        status="COMPLETED",
        actual_duration=duration,
        stored_filename=clip_path.name,
        file_size=clip_path.stat().st_size,
    )

    sub_path = settings.subtitles_dir / f"sub_{clip_id[:8]}.srt"
    sub_path.parent.mkdir(parents=True, exist_ok=True)
    sub_content = srt_text or (
        "1\n00:00:00,000 --> 00:00:01,000\nFirst caption line.\n\n"
        "2\n00:00:01,000 --> 00:00:02,000\nSecond caption line.\n"
    )
    sub_path.write_text(sub_content, encoding="utf-8")

    create_subtitle_record(
        subtitle_id=sub_id,
        clip_id=clip_id,
        transcript_id=None,
        subtitle_format="srt",
        status="COMPLETED",
    )
    update_subtitle_record(
        subtitle_id=sub_id,
        status="COMPLETED",
        stored_filename=sub_path.name,
        cue_count=2,
        file_size=sub_path.stat().st_size,
    )
    return video_id, clip_id, sub_id, clip_path, sub_path


def probe_media(path: Path) -> dict:
    ffprobe_bin = resolve_ffprobe_path()
    assert ffprobe_bin is not None
    res = subprocess.run(
        [str(ffprobe_bin), "-v", "quiet", "-print_format", "json", "-show_format", "-show_streams", str(path)],
        capture_output=True,
        text=True,
        timeout=15.0,
        shell=False,
    )
    assert res.returncode == 0
    return json.loads(res.stdout)


# ===========================================================================
# 1. Presets, Custom Style, Safe Areas & Path Escaping Unit Tests
# ===========================================================================

def test_style_presets_and_safe_areas():
    """Verify Classic, Bold Shorts, Minimal, and Custom presets + safe-area margins."""
    classic = resolve_subtitle_style("classic")
    assert classic.preset == SubtitleStylePreset.CLASSIC
    assert classic.font_size == 15
    assert classic.bold is True
    assert classic.text_color == "#FFE600"
    assert classic.background_opacity == 0.0
    assert classic.border_style == 1
    assert classic.outline_thickness == 1
    assert classic.alignment == 2
    assert classic.margin_v == settings.subtitle_burn_margin_v
    assert classic.margin_l == settings.subtitle_burn_margin_h

    for preset in (SubtitleStylePreset.BOLD_SHORTS, SubtitleStylePreset.MINIMAL):
        preset_style = resolve_subtitle_style(preset)
        assert preset_style.model_dump(exclude={"preset"}) == classic.model_dump(exclude={"preset"})

    custom = resolve_subtitle_style(
        "custom",
        custom_style={
            "font_family": "Segoe UI",
            "font_size": 46,
            "text_color": "#FFE600",
            "outline_color": "#0A0A0A",
            "outline_thickness": 3,
            "background_opacity": 0.4,
            "margin_v": 180,
            "max_line_width": 32,
        },
    )
    assert custom.preset == SubtitleStylePreset.CUSTOM
    assert custom.font_family == "Segoe UI"
    assert custom.text_color == "#FFE600"
    assert custom.margin_v == 180

    # ASS color conversion & force_style string
    assert hex_to_ass_color("#FFFFFF", opacity=1.0) == "&H00FFFFFF"
    assert hex_to_ass_color("#000000", opacity=0.0) == "&HFF000000"
    bold_shorts = resolve_subtitle_style(SubtitleStylePreset.BOLD_SHORTS)
    force_str = build_force_style_string(bold_shorts)
    assert "Bold=-1" in force_str
    assert "Alignment=2" in force_str
    classic_force_str = build_force_style_string(classic)
    assert "PrimaryColour=&H0000E6FF" in classic_force_str
    assert "BorderStyle=1" in classic_force_str
    assert "BackColour=&HFF000000" in classic_force_str

    with assert_raises(InvalidSubtitleStyleError, "unsupported"):
        resolve_subtitle_style("neon_3d")
    with assert_raises(InvalidSubtitleStyleError, "hex color"):
        resolve_subtitle_style("custom", custom_style={"text_color": "not-a-color"})
    print("  [PASS] test_style_presets_and_safe_areas")


def test_windows_path_escaping_and_filter_and_font():
    """Verify Windows filter path escaping, local font check, and subtitles filter check."""
    escaped = escape_ffmpeg_filter_path(Path("C:\\Users\\User\\sub'1[test].srt"))
    assert escaped == "C\\:/Users/User/sub\\'1\\[test\\].srt"

    assert is_subtitles_filter_available() is True
    assert validate_font_availability("Arial") == "Arial"

    with assert_raises(FontNotFoundError, "not found"):
        validate_font_availability("NonExistentFontXYZ123")
    print("  [PASS] test_windows_path_escaping_and_filter_and_font")


# ===========================================================================
# 2. Real FFmpeg Subtitle Burning Integration Tests
# ===========================================================================

def test_real_subtitle_burning_classic_and_unicode():
    """Burn UTF-8 Unicode subtitles onto a 720x1280 clip with audio using FFmpeg."""
    with isolated_env():
        _, clip_id, sub_id, src_clip_path, src_sub_path = seed_vertical_clip_and_subtitle(
            duration=2.0,
            with_audio=True,
            srt_text=(
                "1\n00:00:00,000 --> 00:00:01,000\n¡Hola! Café résumé\n\n"
                "2\n00:00:01,000 --> 00:00:02,000\nBold Shorts Test!\n"
            ),
        )
        clip_hash = sha256_file(src_clip_path)
        sub_hash = sha256_file(src_sub_path)

        result = burn_subtitles_into_clip(clip_id, preset="classic")

        assert isinstance(result, SubtitleBurnResult)
        assert result.status == "COMPLETED"
        assert result.style_preset == SubtitleStylePreset.CLASSIC
        assert result.width == 720 and result.height == 1280
        assert result.has_audio is True
        assert result.output_path.exists()
        assert result.output_path != src_clip_path
        assert result.file_size > 0

        # Source clip and original subtitle file must remain untouched
        assert sha256_file(src_clip_path) == clip_hash
        assert sha256_file(src_sub_path) == sub_hash

        # FFprobe verification
        probe = probe_media(result.output_path)
        v_stream = next(s for s in probe["streams"] if s["codec_type"] == "video")
        a_stream = next(s for s in probe["streams"] if s["codec_type"] == "audio")
        assert v_stream["width"] == 720 and v_stream["height"] == 1280
        assert abs(float(v_stream["duration"]) - float(a_stream["duration"])) <= 0.25

        # Database persistence & cascade deletion
        row = get_burned_clip_by_id(result.burned_id)
        assert row is not None
        assert row["status"] == "COMPLETED"
        assert row["style_preset"] == "classic"
        assert row["subtitle_id"] == sub_id

        assert delete_clip_by_id(clip_id) is True
        assert get_burned_clip_by_id(result.burned_id) is None
    print("  [PASS] test_real_subtitle_burning_classic_and_unicode")


# ===========================================================================
# 3. Error Handling & Failure Cleanup Tests
# ===========================================================================

def test_missing_clip_subtitle_and_filter_errors():
    """Verify missing clip, missing subtitle file, and missing subtitles filter errors."""
    with isolated_env():
        with assert_raises(BurnSourceClipNotFoundError, "not found"):
            burn_subtitles_into_clip("missing-clip-id")

        _, clip_id, _, src_clip_path, src_sub_path = seed_vertical_clip_and_subtitle(with_audio=False)

        with patch("app.services.subtitle_burning_service.is_subtitles_filter_available", return_value=False):
            with assert_raises(SubtitleFilterUnavailableError, "unavailable"):
                burn_subtitles_into_clip(clip_id, preset="bold_shorts")

        src_sub_path.unlink()
        with assert_raises(BurnSubtitleNotFoundError, "missing from disk"):
            burn_subtitles_into_clip(clip_id, preset="minimal")
    print("  [PASS] test_missing_clip_subtitle_and_filter_errors")


def test_burn_timeout_cleans_up_and_marks_failed():
    """Verify FFmpeg timeout cleans up partial files, preserves sources, and marks DB FAILED."""
    with isolated_env():
        _, clip_id, _, src_clip_path, src_sub_path = seed_vertical_clip_and_subtitle(with_audio=False)
        clip_hash = sha256_file(src_clip_path)

        with patch(
            "app.services.subtitle_burning_service.execute_ffmpeg_command",
            side_effect=RenderingTimeoutError("FFmpeg rendering operation exceeded timeout of 1.0s."),
        ):
            with assert_raises(RenderingTimeoutError, "exceeded timeout"):
                burn_subtitles_into_clip(clip_id, preset="bold_shorts", timeout=1.0)

        rows = list_burned_clips_by_clip_id(clip_id)
        assert len(rows) == 1
        assert rows[0]["status"] == "FAILED"
        assert "timeout" in (rows[0]["error_message"] or "").lower()
        assert sha256_file(src_clip_path) == clip_hash
        assert list(settings.rendered_dir.glob("*.mp4")) == [src_clip_path]
    print("  [PASS] test_burn_timeout_cleans_up_and_marks_failed")


# ===========================================================================
# Runner
# ===========================================================================

def run_all_subtitle_burning_tests():
    print("==================================================")
    print("STARTING SUBTITLE STYLING & BURNING TEST SUITE")
    print("==================================================")

    test_style_presets_and_safe_areas()
    test_windows_path_escaping_and_filter_and_font()
    test_real_subtitle_burning_classic_and_unicode()
    test_missing_clip_subtitle_and_filter_errors()
    test_burn_timeout_cleans_up_and_marks_failed()

    print("==================================================")
    print("ALL 5 SUBTITLE BURNING TEST GROUPS PASSED!")
    print("==================================================")


if __name__ == "__main__":
    run_all_subtitle_burning_tests()
