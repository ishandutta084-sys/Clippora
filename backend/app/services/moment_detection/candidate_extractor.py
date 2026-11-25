from typing import Any, Dict, List, Optional, Sequence, Tuple

from app.core.config import settings
from app.db.database import get_transcript_with_segments, get_video_by_id
from app.services.moment_detection.interfaces import CandidateExtractor
from app.services.moment_detection.models import (
    MomentCandidate,
    MomentCategory,
    TranscriptContextSegment,
    TranscriptContextWindow,
)

_SENTENCE_ENDINGS = (".", "!", "?")


def _ends_sentence(text: str) -> bool:
    stripped = text.strip()
    return bool(stripped) and stripped.endswith(_SENTENCE_ENDINGS)


def _normalize_and_validate_segments(
    segments: Sequence[Dict[str, Any]],
) -> List[TranscriptContextSegment]:
    """Validate chronological ordering, deduplicate identical segments, and preserve timestamps."""
    validated: List[TranscriptContextSegment] = []
    seen_keys: set[Tuple[float, float, str]] = set()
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

        dedup_key = (seg.start_time, seg.end_time, seg.text)
        if dedup_key in seen_keys:
            continue
        seen_keys.add(dedup_key)
        validated.append(seg)

    return validated


def extract_candidates_from_segments(
    video_id: str,
    segments: Sequence[Dict[str, Any]],
    min_duration: Optional[float] = None,
    max_duration: Optional[float] = None,
) -> List[MomentCandidate]:
    """
    Deterministically extract 15-30s (configurable) candidate clip windows from
    chronological transcript segments without altering timestamps or text.
    """
    if not segments:
        return []

    min_dur = min_duration if min_duration is not None else settings.moment_min_duration_seconds
    max_dur = max_duration if max_duration is not None else settings.moment_max_duration_seconds
    if min_dur <= 0 or max_dur <= 0 or min_dur > max_dur:
        raise ValueError("Invalid candidate duration bounds.")

    validated = _normalize_and_validate_segments(segments)
    if not validated:
        return []

    candidates: List[MomentCandidate] = []
    seen_windows: set[Tuple[float, float]] = set()
    n = len(validated)
    i = 0

    while i < n:
        start_time = validated[i].start_time
        valid_end_indices: List[int] = []

        for j in range(i, n):
            dur = validated[j].end_time - start_time
            if dur > max_dur:
                break
            if dur >= min_dur:
                valid_end_indices.append(j)

        if not valid_end_indices:
            i += 1
            continue

        # Prefer windows ending at natural sentence boundaries
        sentence_bounded = [
            j for j in valid_end_indices if _ends_sentence(validated[j].text)
        ]
        best_j = sentence_bounded[-1] if sentence_bounded else valid_end_indices[-1]

        end_time = validated[best_j].end_time
        duration = round(end_time - start_time, 6)
        chunk = validated[i : best_j + 1]
        joined_text = " ".join(s.text.strip() for s in chunk if s.text.strip())

        window_key = (start_time, end_time)
        if joined_text and window_key not in seen_windows:
            seen_windows.add(window_key)
            starts_cleanly = i == 0 or _ends_sentence(validated[i - 1].text)
            ends_cleanly = _ends_sentence(validated[best_j].text)

            candidates.append(
                MomentCandidate(
                    video_id=video_id,
                    start_time=start_time,
                    end_time=end_time,
                    duration=duration,
                    transcript_text=joined_text,
                    category=MomentCategory.UNKNOWN,
                    hook_text=None,
                    engagement_score=None,
                    quality_score=None,
                    detection_metadata={
                        "extraction_method": "deterministic_transcript_window",
                        "segment_start_index": chunk[0].segment_index,
                        "segment_end_index": chunk[-1].segment_index,
                        "segment_count": len(chunk),
                        "starts_at_sentence_boundary": starts_cleanly,
                        "ends_at_sentence_boundary": ends_cleanly,
                    },
                )
            )

        i = best_j + 1

    candidates.sort(key=lambda c: (c.start_time, c.end_time))
    return candidates


def extract_candidates_from_video(
    video_id: str,
    min_duration: Optional[float] = None,
    max_duration: Optional[float] = None,
) -> List[MomentCandidate]:
    """
    Load saved transcript segments for `video_id` and extract candidate clip windows.
    Raises LookupError if the video or transcript does not exist.
    """
    video = get_video_by_id(video_id)
    if not video:
        raise LookupError(f"Video '{video_id}' does not exist.")

    transcript = get_transcript_with_segments(video_id)
    if not transcript:
        raise LookupError(f"Transcript for video '{video_id}' does not exist.")

    return extract_candidates_from_segments(
        video_id=video_id,
        segments=transcript.get("segments", []),
        min_duration=min_duration,
        max_duration=max_duration,
    )


class TranscriptCandidateExtractor(CandidateExtractor):
    """Concrete CandidateExtractor implementation operating on prepared context windows."""

    def __init__(
        self,
        min_duration: Optional[float] = None,
        max_duration: Optional[float] = None,
    ) -> None:
        self.min_duration = min_duration
        self.max_duration = max_duration

    def extract_candidates(
        self,
        windows: Sequence[TranscriptContextWindow],
    ) -> List[MomentCandidate]:
        if not windows:
            return []

        video_id = windows[0].video_id
        merged_segments: List[Dict[str, Any]] = []
        for win in windows:
            for seg in win.segments:
                merged_segments.append(
                    {
                        "segment_index": seg.segment_index,
                        "start_time": seg.start_time,
                        "end_time": seg.end_time,
                        "text": seg.text,
                    }
                )

        # Sort by segment_index/start_time before deduplication in case of window overlap
        merged_segments.sort(key=lambda s: (s["start_time"], s["end_time"], s["segment_index"]))
        return extract_candidates_from_segments(
            video_id=video_id,
            segments=merged_segments,
            min_duration=self.min_duration,
            max_duration=self.max_duration,
        )
