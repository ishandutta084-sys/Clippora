from typing import Any, Dict, List, Optional, Sequence

from app.core.config import settings
from app.db.database import get_transcript_with_segments
from app.services.moment_detection.models import (
    TranscriptContextSegment,
    TranscriptContextWindow,
)

_SENTENCE_ENDINGS = (".", "!", "?")


def _ends_sentence(text: str) -> bool:
    stripped = text.strip()
    return bool(stripped) and stripped.endswith(_SENTENCE_ENDINGS)


def build_context_windows_from_segments(
    video_id: str,
    transcript_id: str,
    segments: Sequence[Dict[str, Any]],
    window_seconds: Optional[float] = None,
    overlap_segments: Optional[int] = None,
) -> List[TranscriptContextWindow]:
    """
    Group saved chronological transcript segments into context windows without
    modifying original timestamps or text.

    - Preserves chronological ordering and original segment timestamps.
    - Avoids splitting sentences unnecessarily when near target window_seconds.
    - Retains surrounding leading/trailing context text for downstream analysis.
    - Handles empty and very short transcripts gracefully.
    """
    if not segments:
        return []

    target_window = (
        window_seconds if window_seconds is not None else settings.moment_context_window_seconds
    )
    overlap = (
        overlap_segments
        if overlap_segments is not None
        else settings.moment_context_overlap_segments
    )
    if target_window <= 0:
        raise ValueError("window_seconds must be positive.")
    if overlap < 0:
        raise ValueError("overlap_segments must be non-negative.")

    validated: List[TranscriptContextSegment] = []
    prev_start: Optional[float] = None
    for idx, raw in enumerate(segments):
        seg = TranscriptContextSegment(
            segment_index=int(raw.get("segment_index", idx)),
            start_time=float(raw["start_time"]),
            end_time=float(raw["end_time"]),
            text=str(raw["text"]),
        )
        if prev_start is not None and seg.start_time < prev_start:
            raise ValueError("Transcript segments must be in chronological order.")
        prev_start = seg.start_time
        validated.append(seg)

    windows: List[TranscriptContextWindow] = []
    n = len(validated)
    cursor = 0
    window_idx = 0

    while cursor < n:
        win_start_time = validated[cursor].start_time
        end_idx = cursor

        while end_idx < n:
            elapsed = validated[end_idx].end_time - win_start_time
            if elapsed >= target_window and end_idx > cursor:
                # Prefer closing at a sentence boundary if one is nearby
                if _ends_sentence(validated[end_idx].text):
                    break
                if end_idx + 1 < n and (validated[end_idx + 1].end_time - win_start_time) <= target_window * 1.25:
                    end_idx += 1
                    continue
                break
            end_idx += 1

        if end_idx >= n:
            end_idx = n - 1

        chunk = validated[cursor : end_idx + 1]
        leading_parts = [s.text.strip() for s in validated[max(0, cursor - 2) : cursor] if s.text.strip()]
        trailing_parts = [s.text.strip() for s in validated[end_idx + 1 : min(n, end_idx + 3)] if s.text.strip()]

        windows.append(
            TranscriptContextWindow(
                window_index=window_idx,
                video_id=video_id,
                transcript_id=transcript_id,
                start_time=chunk[0].start_time,
                end_time=chunk[-1].end_time,
                duration=round(chunk[-1].end_time - chunk[0].start_time, 6),
                text=" ".join(s.text.strip() for s in chunk if s.text.strip()),
                segments=chunk,
                leading_context_text=" ".join(leading_parts),
                trailing_context_text=" ".join(trailing_parts),
            )
        )

        if end_idx >= n - 1:
            break

        next_cursor = end_idx + 1 - min(overlap, end_idx - cursor)
        cursor = max(cursor + 1, next_cursor)
        window_idx += 1

    return windows


def prepare_transcript_context_windows(
    video_id: str,
    window_seconds: Optional[float] = None,
    overlap_segments: Optional[int] = None,
) -> List[TranscriptContextWindow]:
    """
    Read a saved transcript from SQLite for `video_id` and build context windows.
    Returns [] if no transcript or no segments exist.
    """
    transcript = get_transcript_with_segments(video_id)
    if not transcript:
        return []
    return build_context_windows_from_segments(
        video_id=video_id,
        transcript_id=transcript["id"],
        segments=transcript.get("segments", []),
        window_seconds=window_seconds,
        overlap_segments=overlap_segments,
    )
