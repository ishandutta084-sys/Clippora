"""
Clip Start & End Timestamp Optimization Service (Phase 4, Task 4.5).

Refines candidate clip boundaries using only actual Faster-Whisper segment
timestamps (never inventing word-level timings) to prefer complete sentences,
preserve detected hooks, and stay within configured min/max durations.
"""

from typing import Any, Dict, List, Optional, Sequence, Tuple

from app.core.config import settings
from app.services.moment_detection.interfaces import BoundarySelector
from app.services.moment_detection.models import MomentCandidate

_SENTENCE_ENDINGS = (".", "!", "?")
_CONTINUATION_STARTERS = ("and ", "but ", "so ", "because ", "or ", "then ")
_EXPLANATORY_FOLLOWUPS = ("because ", "which means", "so that", "therefore", "for example")


def _ends_sentence(text: str) -> bool:
    stripped = text.strip()
    return bool(stripped) and stripped.endswith(_SENTENCE_ENDINGS)


def _normalize_segments(
    transcript_segments: Sequence[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    normalized: List[Dict[str, Any]] = []
    prev_start: Optional[float] = None
    for idx, raw in enumerate(transcript_segments):
        start = float(raw["start_time"])
        end = float(raw["end_time"])
        if start < 0.0 or end <= start:
            raise ValueError(f"Invalid segment timestamps at index {idx}: ({start}, {end}).")
        if prev_start is not None and start < prev_start:
            raise ValueError("Transcript segments must be in chronological order.")
        prev_start = start
        normalized.append(
            {
                "segment_index": int(raw.get("segment_index", idx)),
                "start_time": start,
                "end_time": end,
                "text": str(raw.get("text", "")),
                "no_speech_probability": raw.get("no_speech_probability"),
            }
        )
    return normalized


def _score_pair(
    segs: List[Dict[str, Any]],
    s_idx: int,
    e_idx: int,
    hook_text: Optional[str],
) -> Tuple[float, str, str, bool]:
    """Score a candidate (start_idx, end_idx) segment span on 0-100."""
    start_seg = segs[s_idx]
    end_seg = segs[e_idx]
    start_text = start_seg["text"].strip()
    start_lower = start_text.lower()

    # 1. Start boundary quality (0-40)
    prev_clean = s_idx == 0 or _ends_sentence(segs[s_idx - 1]["text"])
    starts_conj = any(start_lower.startswith(p) for p in _CONTINUATION_STARTERS)
    if prev_clean and not starts_conj and start_text and start_text[0].isupper():
        start_pts = 40.0
        start_reason = "clean_sentence_start"
    elif prev_clean:
        start_pts = 25.0
        start_reason = "segment_after_sentence_end"
    elif start_text and start_text[0].isupper():
        start_pts = 15.0
        start_reason = "capitalized_segment_start"
    else:
        start_pts = 0.0
        start_reason = "mid_sentence_start"

    # 2. End boundary quality (0-40)
    ends_clean = _ends_sentence(end_seg["text"])
    next_explanatory = False
    if e_idx + 1 < len(segs):
        next_lower = segs[e_idx + 1]["text"].strip().lower()
        next_explanatory = any(next_lower.startswith(p) for p in _EXPLANATORY_FOLLOWUPS)

    if ends_clean and not next_explanatory:
        end_pts = 40.0
        end_reason = "complete_sentence_ending"
    elif ends_clean and next_explanatory:
        end_pts = 20.0
        end_reason = "sentence_end_before_explanation"
    else:
        end_pts = 0.0
        end_reason = "incomplete_sentence_ending"

    # 3. Hook preservation (0-15)
    joined_text = " ".join(s["text"].strip() for s in segs[s_idx : e_idx + 1] if s["text"].strip())
    hook_preserved = True
    if hook_text:
        hook_preserved = hook_text.strip() in joined_text
    hook_pts = 15.0 if hook_preserved else 0.0

    # 4. Silence / high no-speech avoidance at edges (0-5)
    start_ns = start_seg.get("no_speech_probability")
    end_ns = end_seg.get("no_speech_probability")
    edge_noisy = (start_ns is not None and float(start_ns) > 0.7) or (
        end_ns is not None and float(end_ns) > 0.7
    )
    silence_pts = 0.0 if edge_noisy else 5.0

    total_score = round(start_pts + end_pts + hook_pts + silence_pts, 2)
    return total_score, start_reason, end_reason, hook_preserved


def optimize_candidate_boundaries(
    candidate: MomentCandidate,
    transcript_segments: Optional[Sequence[Dict[str, Any]]],
    video_duration: Optional[float] = None,
    min_duration: Optional[float] = None,
    max_duration: Optional[float] = None,
) -> MomentCandidate:
    """
    Refine candidate start/end boundaries using actual transcript segment timestamps.
    Preserves original scores, hook/context analysis, and candidate_id.
    """
    min_dur = min_duration if min_duration is not None else settings.moment_min_duration_seconds
    max_dur = max_duration if max_duration is not None else settings.moment_max_duration_seconds

    orig_start = candidate.start_time
    orig_end = candidate.end_time
    orig_dur = candidate.duration
    orig_valid = (
        orig_start >= 0.0
        and orig_end > orig_start
        and (min_dur <= orig_dur <= max_dur)
        and (video_duration is None or orig_end <= video_duration + 1e-6)
    )

    def _fallback_result(reason: str, succeeded: bool, suitable: bool) -> MomentCandidate:
        meta = dict(candidate.detection_metadata)
        meta["boundary_optimization"] = {
            "original_start_time": orig_start,
            "original_end_time": orig_end,
            "optimized_start_time": orig_start,
            "optimized_end_time": orig_end,
            "optimized_duration": orig_dur,
            "boundaries_changed": False,
            "boundary_quality_score": 0.0 if not suitable else 50.0,
            "start_boundary_reason": reason,
            "end_boundary_reason": reason,
            "optimization_succeeded": succeeded,
            "is_suitable": suitable,
        }
        return candidate.model_copy(update={"detection_metadata": meta})

    if not transcript_segments:
        return _fallback_result(
            reason="missing_transcript_segments",
            succeeded=False,
            suitable=orig_valid,
        )

    try:
        segs = _normalize_segments(transcript_segments)
    except ValueError:
        return _fallback_result(
            reason="invalid_transcript_segments",
            succeeded=False,
            suitable=False,
        )

    if not segs:
        return _fallback_result(
            reason="empty_transcript_segments",
            succeeded=False,
            suitable=orig_valid,
        )

    # Locate original start/end indices overlapping [orig_start, orig_end]
    overlapping_indices = [
        idx
        for idx, s in enumerate(segs)
        if s["end_time"] > orig_start + 1e-6 and s["start_time"] < orig_end - 1e-6
    ]
    if not overlapping_indices:
        return _fallback_result(
            reason="no_overlapping_segments",
            succeeded=False,
            suitable=orig_valid,
        )

    orig_s_idx = overlapping_indices[0]
    orig_e_idx = overlapping_indices[-1]
    n = len(segs)

    # Search small neighborhood (+/- 2 segments) around original boundaries
    search_starts = range(max(0, orig_s_idx - 2), min(n, orig_s_idx + 3))
    target_mid = (min_dur + max_dur) / 2.0

    best_choice: Optional[Tuple[float, int, float, int, int, str, str, bool]] = None

    for s_idx in search_starts:
        new_start = segs[s_idx]["start_time"]
        for e_idx in range(s_idx, min(n, orig_e_idx + 3)):
            new_end = segs[e_idx]["end_time"]
            if video_duration is not None and new_end > video_duration + 1e-6:
                break
            dur = new_end - new_start
            if dur < min_dur - 1e-6:
                continue
            if dur > max_dur + 1e-6:
                break

            joined = " ".join(s["text"].strip() for s in segs[s_idx : e_idx + 1] if s["text"].strip())
            if not joined:
                continue

            b_score, s_reason, e_reason, hook_ok = _score_pair(
                segs, s_idx, e_idx, candidate.hook_text
            )
            unchanged_bonus = 1 if (s_idx == orig_s_idx and e_idx == orig_e_idx) else 0
            # Higher b_score, hook preserved, closer to target_mid, prefer unchanged on tie
            rank_key = (
                b_score,
                1 if hook_ok else 0,
                unchanged_bonus,
                -abs(dur - target_mid),
            )
            if best_choice is None or rank_key > best_choice[:4]:
                best_choice = (
                    b_score,
                    1 if hook_ok else 0,
                    unchanged_bonus,
                    -abs(dur - target_mid),
                    s_idx,
                    s_reason,
                    e_reason,
                    e_idx,  # type: ignore[misc]
                )

    if best_choice is None:
        return _fallback_result(
            reason="no_valid_duration_boundary",
            succeeded=False,
            suitable=orig_valid,
        )

    b_score, _, _, _, best_s_idx, s_reason, e_reason, best_e_idx = best_choice  # type: ignore[misc]
    new_start = segs[best_s_idx]["start_time"]
    new_end = segs[best_e_idx]["end_time"]
    new_dur = round(new_end - new_start, 6)
    new_text = " ".join(
        s["text"].strip() for s in segs[best_s_idx : best_e_idx + 1] if s["text"].strip()
    )
    changed = (abs(new_start - orig_start) > 1e-6) or (abs(new_end - orig_end) > 1e-6)

    meta = dict(candidate.detection_metadata)
    meta["boundary_optimization"] = {
        "original_start_time": orig_start,
        "original_end_time": orig_end,
        "optimized_start_time": new_start,
        "optimized_end_time": new_end,
        "optimized_duration": new_dur,
        "boundaries_changed": changed,
        "boundary_quality_score": b_score,
        "start_boundary_reason": s_reason,
        "end_boundary_reason": e_reason,
        "optimization_succeeded": True,
        "is_suitable": True,
    }

    return candidate.model_copy(
        update={
            "start_time": new_start,
            "end_time": new_end,
            "duration": new_dur,
            "transcript_text": new_text,
            "detection_metadata": meta,
        }
    )


def optimize_candidates_boundaries(
    candidates: Sequence[MomentCandidate],
    transcript_segments: Optional[Sequence[Dict[str, Any]]],
    video_duration: Optional[float] = None,
    min_duration: Optional[float] = None,
    max_duration: Optional[float] = None,
) -> List[MomentCandidate]:
    """Optimize boundaries for a sequence of MomentCandidate objects."""
    return [
        optimize_candidate_boundaries(
            cand,
            transcript_segments=transcript_segments,
            video_duration=video_duration,
            min_duration=min_duration,
            max_duration=max_duration,
        )
        for cand in candidates
    ]


class DeterministicBoundarySelector(BoundarySelector):
    """Concrete BoundarySelector implementation using segment-level optimization."""

    def __init__(
        self,
        transcript_segments: Optional[Sequence[Dict[str, Any]]] = None,
        video_duration: Optional[float] = None,
        min_duration: Optional[float] = None,
        max_duration: Optional[float] = None,
    ) -> None:
        self.transcript_segments = transcript_segments
        self.video_duration = video_duration
        self.min_duration = min_duration
        self.max_duration = max_duration

    def refine_boundaries(
        self,
        candidates: Sequence[MomentCandidate],
    ) -> List[MomentCandidate]:
        return optimize_candidates_boundaries(
            candidates,
            transcript_segments=self.transcript_segments,
            video_duration=self.video_duration,
            min_duration=self.min_duration,
            max_duration=self.max_duration,
        )
