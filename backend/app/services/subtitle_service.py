"""
Subtitle Generation & Synchronization Service for Clippora (Phase 5, Task 5.5).

Generates clip-relative SRT and WebVTT subtitle files from existing
Faster-Whisper transcript segments stored in SQLite without re-transcribing
or modifying original transcripts or rendered videos.

Timing Limitation Note:
When only segment-level timestamps are stored, splitting a long transcript
segment into multiple cues distributes the segment's [relative_start, relative_end]
interval proportionally by character count rather than exact word-level speech timing.
"""

import logging
import math
import re
import threading
import uuid
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

from pydantic import BaseModel

from app.core.config import settings
from app.db.database import (
    create_subtitle_record,
    get_clip_by_id,
    get_transcript_with_segments,
    update_subtitle_record,
)

logger = logging.getLogger(__name__)

# Thread-safe in-memory live segment registry for Phase 9.2 direct segment-to-render
# priority subtitles before full-video SQLite transcript persistence completes.
_LIVE_SEGMENTS_LOCK = threading.RLock()
_LIVE_SEGMENTS_BY_VIDEO: Dict[str, List[Dict[str, Any]]] = {}


def register_live_transcript_segments(video_id: str, segments: Sequence[Dict[str, Any]]) -> None:
    """Register or merge timestamped global transcript segments for live priority rendering."""
    if not video_id:
        return
    with _LIVE_SEGMENTS_LOCK:
        existing = list(_LIVE_SEGMENTS_BY_VIDEO.get(video_id, []))
        seen = {(round(float(s["start_time"]), 3), round(float(s["end_time"]), 3), str(s["text"]).strip()) for s in existing}
        for seg in segments:
            key = (round(float(seg["start_time"]), 3), round(float(seg["end_time"]), 3), str(seg["text"]).strip())
            if key not in seen:
                seen.add(key)
                existing.append(dict(seg))
        existing.sort(key=lambda s: (float(s["start_time"]), float(s["end_time"])))
        _LIVE_SEGMENTS_BY_VIDEO[video_id] = existing


def get_live_transcript_segments(video_id: str) -> Optional[List[Dict[str, Any]]]:
    """Return a copy of live in-memory segments for ``video_id``, if registered."""
    with _LIVE_SEGMENTS_LOCK:
        segs = _LIVE_SEGMENTS_BY_VIDEO.get(video_id)
        return list(segs) if segs else None


def unregister_live_transcript_segments(video_id: str) -> None:
    """Release live in-memory segments once full transcript persistence is complete."""
    with _LIVE_SEGMENTS_LOCK:
        _LIVE_SEGMENTS_BY_VIDEO.pop(video_id, None)


# ---------------------------------------------------------------------------
# Enums, Exceptions & Models
# ---------------------------------------------------------------------------

class SubtitleFormat(str, Enum):
    """Supported subtitle output formats."""

    SRT = "srt"
    VTT = "vtt"


class SubtitleGenerationError(Exception):
    """Base exception for subtitle generation and synchronization failures."""
    pass


class SubtitleClipNotFoundError(SubtitleGenerationError):
    """Raised when the target clip does not exist in SQLite."""
    pass


class SubtitleTranscriptNotFoundError(SubtitleGenerationError):
    """Raised when no saved transcript exists for the clip's source video."""
    pass


class EmptyTranscriptError(SubtitleGenerationError):
    """Raised when the source video's transcript has no segments."""
    pass


class NoOverlappingSegmentsError(SubtitleGenerationError):
    """Raised when no transcript segments overlap the clip's [start_time, end_time] interval."""
    pass


class InvalidSubtitleFormatError(SubtitleGenerationError):
    """Raised when an unsupported subtitle format is requested."""
    pass


class InvalidSegmentTimestampError(SubtitleGenerationError):
    """Raised when a transcript segment contains invalid or non-finite timestamps."""
    pass


class SubtitleCue(BaseModel):
    """A single synchronized, formatted subtitle cue in clip-relative time."""

    index: int
    start_time: float
    end_time: float
    lines: List[str]
    text: str


class SubtitleGenerationResult(BaseModel):
    """Structured result of a completed subtitle generation run."""

    subtitle_id: str
    clip_id: str
    transcript_id: Optional[str] = None
    subtitle_format: SubtitleFormat
    stored_filename: str
    output_path: Path
    cue_count: int
    file_size: int
    cues: List[SubtitleCue]
    status: str
    created_at: Optional[str] = None


# ---------------------------------------------------------------------------
# Timestamp Formatting
# ---------------------------------------------------------------------------

def _format_timestamp(seconds: float, ms_separator: str) -> str:
    """Convert non-negative seconds into HH:MM:SS<sep>mmm using integer milliseconds."""
    total_ms = max(0, int(round(seconds * 1000.0)))
    hours = total_ms // 3_600_000
    minutes = (total_ms // 60_000) % 60
    secs = (total_ms // 1_000) % 60
    millis = total_ms % 1_000
    return f"{hours:02d}:{minutes:02d}:{secs:02d}{ms_separator}{millis:03d}"


def format_srt_timestamp(seconds: float) -> str:
    """Format seconds as SRT timestamp `HH:MM:SS,mmm`."""
    return _format_timestamp(seconds, ",")


def format_vtt_timestamp(seconds: float) -> str:
    """Format seconds as WebVTT timestamp `HH:MM:SS.mmm`."""
    return _format_timestamp(seconds, ".")


def resolve_subtitle_format(
    fmt: Optional[Union[SubtitleFormat, str]],
) -> SubtitleFormat:
    """Resolve and validate the requested subtitle format."""
    raw = fmt if fmt is not None else settings.subtitle_default_format
    if isinstance(raw, SubtitleFormat):
        return raw
    if isinstance(raw, str):
        normalized = raw.strip().lower().lstrip(".")
        for member in SubtitleFormat:
            if member.value == normalized:
                return member
    raise InvalidSubtitleFormatError(
        f"Unsupported subtitle format '{raw}'. Supported formats: 'srt', 'vtt'."
    )


# ---------------------------------------------------------------------------
# Text Wrapping & Natural Boundary Splitting
# ---------------------------------------------------------------------------

def wrap_words_into_lines(words: Sequence[str], max_chars_per_line: int) -> List[str]:
    """
    Pack words into lines of at most `max_chars_per_line` characters without
    ever splitting a word mid-word.
    """
    lines: List[str] = []
    current: List[str] = []
    current_len = 0

    for word in words:
        w_len = len(word)
        if not current:
            current.append(word)
            current_len = w_len
        elif current_len + 1 + w_len <= max_chars_per_line:
            current.append(word)
            current_len += 1 + w_len
        else:
            lines.append(" ".join(current))
            current = [word]
            current_len = w_len

    if current:
        lines.append(" ".join(current))
    return lines


def _split_into_readable_groups(
    text: str,
    max_chars_per_line: int,
    max_lines_per_cue: int,
    target_chunks: int = 1,
) -> List[List[str]]:
    """
    Split `text` into cue line-groups, each having at most `max_lines_per_cue`
    lines of `max_chars_per_line` characters, preferring natural sentence/clause
    boundaries and never splitting words mid-word.
    """
    cleaned = " ".join(text.strip().split())
    if not cleaned:
        return []

    words = cleaned.split(" ")
    all_lines = wrap_words_into_lines(words, max_chars_per_line)

    # If everything fits in one cue and we don't need to split for duration
    if len(all_lines) <= max_lines_per_cue and target_chunks <= 1:
        return [all_lines]

    # Try splitting at natural punctuation boundaries first when multiple chunks are needed
    clauses = [
        c.strip()
        for c in re.split(r"(?<=[.!?;,])\s+", cleaned)
        if c.strip()
    ]

    groups: List[List[str]] = []
    if len(clauses) > 1:
        pending_words: List[str] = []
        for clause in clauses:
            clause_words = clause.split(" ")
            candidate_words = pending_words + clause_words
            candidate_lines = wrap_words_into_lines(candidate_words, max_chars_per_line)
            if len(candidate_lines) <= max_lines_per_cue and (
                target_chunks <= 1 or len(groups) + len(clauses) < target_chunks
            ):
                pending_words = candidate_words
            else:
                if pending_words:
                    groups.extend(_chunk_words_by_lines(pending_words, max_chars_per_line, max_lines_per_cue))
                pending_words = clause_words
        if pending_words:
            groups.extend(_chunk_words_by_lines(pending_words, max_chars_per_line, max_lines_per_cue))
    else:
        groups = _chunk_words_by_lines(words, max_chars_per_line, max_lines_per_cue)

    # If duration still requires more chunks and a group has > 1 word, split longest group
    while len(groups) < target_chunks:
        longest_idx = max(range(len(groups)), key=lambda i: sum(len(l) for l in groups[i]))
        grp_words = " ".join(groups[longest_idx]).split(" ")
        if len(grp_words) < 2:
            break
        mid = len(grp_words) // 2
        left_lines = wrap_words_into_lines(grp_words[:mid], max_chars_per_line)
        right_lines = wrap_words_into_lines(grp_words[mid:], max_chars_per_line)
        if len(left_lines) <= max_lines_per_cue and len(right_lines) <= max_lines_per_cue:
            groups[longest_idx : longest_idx + 1] = [left_lines, right_lines]
        else:
            break

    return [g for g in groups if g]


def _chunk_words_by_lines(
    words: Sequence[str],
    max_chars_per_line: int,
    max_lines_per_cue: int,
) -> List[List[str]]:
    """Group wrapped lines into chunks of at most `max_lines_per_cue` lines."""
    lines = wrap_words_into_lines(words, max_chars_per_line)
    return [
        lines[i : i + max_lines_per_cue]
        for i in range(0, len(lines), max_lines_per_cue)
    ]


# ---------------------------------------------------------------------------
# Synchronization & Cue Building
# ---------------------------------------------------------------------------

def build_synchronized_cues(
    segments: Sequence[Dict[str, Any]],
    clip_start: float,
    clip_end: float,
    *,
    max_clip_duration: Optional[float] = None,
    max_chars_per_line: Optional[int] = None,
    max_lines_per_cue: Optional[int] = None,
    min_cue_duration: Optional[float] = None,
    max_cue_duration: Optional[float] = None,
) -> List[SubtitleCue]:
    """
    Filter overlapping transcript segments, convert timestamps into clamped
    clip-relative coordinates, and split long text into readable cues.
    """
    if not (math.isfinite(clip_start) and math.isfinite(clip_end)) or clip_start < 0 or clip_end <= clip_start:
        raise SubtitleGenerationError(
            f"Invalid clip interval [{clip_start}, {clip_end}]."
        )

    clip_duration = round(clip_end - clip_start, 6)
    upper_bound = min(clip_duration, max_clip_duration) if (max_clip_duration and max_clip_duration > 0) else clip_duration

    line_limit = max_chars_per_line or settings.subtitle_max_chars_per_line
    max_lines = max_lines_per_cue or settings.subtitle_max_lines_per_cue
    min_dur = min_cue_duration if min_cue_duration is not None else settings.subtitle_min_cue_duration_seconds
    max_dur = max_cue_duration if max_cue_duration is not None else settings.subtitle_max_cue_duration_seconds

    raw_cues: List[Tuple[float, float, List[str]]] = []

    for seg in segments:
        seg_start = seg.get("start_time")
        seg_end = seg.get("end_time")
        if (
            not isinstance(seg_start, (int, float))
            or not isinstance(seg_end, (int, float))
            or not (math.isfinite(seg_start) and math.isfinite(seg_end))
            or seg_start < 0.0
            or seg_end <= seg_start
        ):
            raise InvalidSegmentTimestampError(
                f"Invalid transcript segment timestamps: start={seg_start}, end={seg_end}."
            )

        # Skip segments fully outside the clip interval
        if seg_end <= clip_start or seg_start >= clip_end:
            continue

        rel_start = max(0.0, max(float(seg_start), clip_start) - clip_start)
        rel_end = min(upper_bound, min(float(seg_end), clip_end) - clip_start)
        rel_start = round(rel_start, 3)
        rel_end = round(rel_end, 3)

        if rel_end <= rel_start or (rel_end - rel_start) < 1e-3:
            continue

        text = " ".join(str(seg.get("text") or "").strip().split())
        if not text:
            continue

        seg_dur = rel_end - rel_start
        desired_chunks = max(1, math.ceil(seg_dur / max_dur)) if seg_dur > max_dur else 1
        # Avoid splitting if each chunk would fall below min_cue_duration
        if desired_chunks > 1 and (seg_dur / desired_chunks) < min_dur:
            desired_chunks = max(1, int(seg_dur // min_dur))

        groups = _split_into_readable_groups(
            text,
            max_chars_per_line=line_limit,
            max_lines_per_cue=max_lines,
            target_chunks=desired_chunks,
        )
        if not groups:
            continue

        if len(groups) == 1:
            raw_cues.append((rel_start, rel_end, groups[0]))
        else:
            # Proportional character-weighted timing within [rel_start, rel_end]
            weights = [max(1, sum(len(line) for line in grp)) for grp in groups]
            total_weight = sum(weights)
            cursor_t = rel_start
            for idx, (grp, weight) in enumerate(zip(groups, weights)):
                if idx == len(groups) - 1:
                    c_end = rel_end
                else:
                    c_end = round(cursor_t + (seg_dur * (weight / total_weight)), 3)
                    c_end = min(rel_end, max(cursor_t + 0.001, c_end))
                if c_end > cursor_t:
                    raw_cues.append((cursor_t, c_end, grp))
                    cursor_t = c_end

    if not raw_cues:
        raise NoOverlappingSegmentsError(
            "No non-empty transcript segments overlap the clip's time interval."
        )

    # Guarantee strict chronological order and clamp bounds
    raw_cues.sort(key=lambda item: (item[0], item[1]))
    final_cues: List[SubtitleCue] = []
    for i, (c_start, c_end, lines) in enumerate(raw_cues, start=1):
        clamped_start = max(0.0, min(c_start, upper_bound))
        clamped_end = max(clamped_start + 0.001, min(c_end, upper_bound))
        if clamped_end <= clamped_start or clamped_start >= upper_bound:
            continue
        final_cues.append(
            SubtitleCue(
                index=len(final_cues) + 1,
                start_time=round(clamped_start, 3),
                end_time=round(clamped_end, 3),
                lines=lines,
                text="\n".join(lines),
            )
        )

    if not final_cues:
        raise NoOverlappingSegmentsError(
            "No valid subtitle cues remained after timestamp clamping."
        )
    return final_cues


# ---------------------------------------------------------------------------
# Format Serializers (SRT & WebVTT)
# ---------------------------------------------------------------------------

def render_srt(cues: Sequence[SubtitleCue]) -> str:
    """Serialize synchronized cues into standard SubRip (.srt) format."""
    blocks: List[str] = []
    for cue in cues:
        start_str = format_srt_timestamp(cue.start_time)
        end_str = format_srt_timestamp(cue.end_time)
        blocks.append(f"{cue.index}\n{start_str} --> {end_str}\n{cue.text}")
    return "\n\n".join(blocks) + "\n"


def render_vtt(cues: Sequence[SubtitleCue]) -> str:
    """Serialize synchronized cues into standard WebVTT (.vtt) format."""
    blocks: List[str] = ["WEBVTT"]
    for cue in cues:
        start_str = format_vtt_timestamp(cue.start_time)
        end_str = format_vtt_timestamp(cue.end_time)
        blocks.append(f"{cue.index}\n{start_str} --> {end_str}\n{cue.text}")
    return "\n\n".join(blocks) + "\n"


# ---------------------------------------------------------------------------
# Main Subtitle Generation Entry Point
# ---------------------------------------------------------------------------

def generate_subtitles_for_clip(
    clip_id: str,
    *,
    subtitle_format: Optional[Union[SubtitleFormat, str]] = None,
    max_chars_per_line: Optional[int] = None,
    max_lines_per_cue: Optional[int] = None,
    min_cue_duration: Optional[float] = None,
    max_cue_duration: Optional[float] = None,
) -> SubtitleGenerationResult:
    """
    Generate and persist a synchronized SRT or WebVTT subtitle file for an
    existing extracted clip using its source video's saved transcript.
    """
    if not clip_id or not str(clip_id).strip():
        raise SubtitleClipNotFoundError("Clip ID cannot be empty.")

    fmt = resolve_subtitle_format(subtitle_format)

    clip_record = get_clip_by_id(clip_id)
    if not clip_record:
        raise SubtitleClipNotFoundError(f"Clip '{clip_id}' not found.")

    clip_start = clip_record.get("start_time")
    clip_end = clip_record.get("end_time")
    if (
        not isinstance(clip_start, (int, float))
        or not isinstance(clip_end, (int, float))
        or not (math.isfinite(clip_start) and math.isfinite(clip_end))
        or clip_start < 0.0
        or clip_end <= clip_start
    ):
        raise SubtitleGenerationError(
            f"Clip '{clip_id}' has invalid timestamps ({clip_start} -> {clip_end})."
        )

    actual_dur = clip_record.get("actual_duration")
    if actual_dur is not None and (not isinstance(actual_dur, (int, float)) or actual_dur <= 0):
        raise SubtitleGenerationError(f"Clip '{clip_id}' has invalid actual_duration ({actual_dur}).")

    transcript = get_transcript_with_segments(clip_record["video_id"])
    transcript_id: Optional[str] = None
    if transcript:
        transcript_id = transcript["id"]
        segments = transcript.get("segments") or []
        if not segments:
            raise EmptyTranscriptError(
                f"Transcript '{transcript['id']}' contains no segments."
            )
    else:
        live_segments = get_live_transcript_segments(clip_record["video_id"])
        if not live_segments:
            raise SubtitleTranscriptNotFoundError(
                f"No transcript found for video '{clip_record['video_id']}'."
            )
        segments = live_segments

    cues = build_synchronized_cues(
        segments=segments,
        clip_start=float(clip_start),
        clip_end=float(clip_end),
        max_clip_duration=float(actual_dur) if actual_dur else None,
        max_chars_per_line=max_chars_per_line,
        max_lines_per_cue=max_lines_per_cue,
        min_cue_duration=min_cue_duration,
        max_cue_duration=max_cue_duration,
    )

    content = render_srt(cues) if fmt == SubtitleFormat.SRT else render_vtt(cues)

    subtitle_id = str(uuid.uuid4())
    settings.subtitles_dir.mkdir(parents=True, exist_ok=True)
    subtitles_dir_resolved = settings.subtitles_dir.resolve()
    filename = f"sub_{clip_id[:8]}_{uuid.uuid4().hex}.{fmt.value}"
    output_path = (subtitles_dir_resolved / filename).resolve()
    temp_path = (subtitles_dir_resolved / f".tmp_{uuid.uuid4().hex}_{filename}").resolve()

    if not output_path.is_relative_to(subtitles_dir_resolved):
        raise SubtitleGenerationError("Subtitle output path escapes managed subtitles directory.")

    sub_row = create_subtitle_record(
        subtitle_id=subtitle_id,
        clip_id=clip_id,
        transcript_id=transcript_id,
        subtitle_format=fmt.value,
        status="PENDING",
    )

    try:
        temp_path.write_text(content, encoding="utf-8")
        temp_path.replace(output_path)
        file_size = output_path.stat().st_size
    except Exception as exc:
        temp_path.unlink(missing_ok=True)
        output_path.unlink(missing_ok=True)
        update_subtitle_record(
            subtitle_id=subtitle_id,
            status="FAILED",
            error_message=f"Failed to write subtitle file: {type(exc).__name__}",
        )
        logger.error("Subtitle write failed for clip=%s subtitle=%s: %s", clip_id, subtitle_id, exc)
        raise SubtitleGenerationError(f"Failed to write subtitle file: {type(exc).__name__}") from exc

    updated_row = update_subtitle_record(
        subtitle_id=subtitle_id,
        status="COMPLETED",
        stored_filename=filename,
        cue_count=len(cues),
        file_size=file_size,
        error_message=None,
    )

    logger.info(
        "Generated %s subtitles (%d cues, %d bytes) for clip=%s -> %s",
        fmt.value.upper(),
        len(cues),
        file_size,
        clip_id,
        filename,
    )

    return SubtitleGenerationResult(
        subtitle_id=subtitle_id,
        clip_id=clip_id,
        transcript_id=transcript_id,
        subtitle_format=fmt,
        stored_filename=filename,
        output_path=output_path,
        cue_count=len(cues),
        file_size=file_size,
        cues=cues,
        status="COMPLETED",
        created_at=(updated_row or sub_row).get("created_at"),
    )
