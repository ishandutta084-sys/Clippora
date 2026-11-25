"""
Quality Filtering, Ranking, Deduplication & Requested Clip Selection (Phase 4, Task 4.6).

Filters ineligible or unsuitable candidates, ranks eligible moments using a
configurable 0-100 weighted formula, removes exact duplicates and high-overlap
intervals, and selects up to the requested clip count (10, 30, 50, or 100)
without ever fabricating artificial clips.
"""

import math
from collections import Counter
from typing import Any, Dict, List, Optional, Sequence, Tuple

from pydantic import BaseModel, Field

from app.core.config import settings
from app.services.moment_detection.interfaces import MomentSelector, QualityFilterAndRanker
from app.services.moment_detection.models import MomentCandidate, MomentCategory


class ClipSelectionResult(BaseModel):
    """Structured result from final clip filtering, ranking, and selection."""

    requested_count: int
    actual_count: int
    fulfilled: bool
    selected_candidates: List[MomentCandidate]
    rejected_counts: Dict[str, int] = Field(default_factory=dict)
    selection_metadata: Dict[str, Any] = Field(default_factory=dict)


def _compute_ranking_score(cand: MomentCandidate) -> Tuple[float, Dict[str, Any]]:
    """
    Compute normalized 0-100 ranking score across available component scores
    without mutating original component scores.
    """
    boundary_score = (
        cand.detection_metadata.get("boundary_optimization", {}).get("boundary_quality_score")
    )
    components: Dict[str, Optional[float]] = {
        "engagement": cand.engagement_score,
        "quality": cand.quality_score,
        "context": cand.context_score,
        "hook": cand.hook_score,
        "boundary": float(boundary_score) if boundary_score is not None else None,
    }
    weights: Dict[str, float] = {
        "engagement": settings.moment_rank_weight_engagement,
        "quality": settings.moment_rank_weight_quality,
        "context": settings.moment_rank_weight_context,
        "hook": settings.moment_rank_weight_hook,
        "boundary": settings.moment_rank_weight_boundary,
    }

    active_weight = sum(weights[k] for k, v in components.items() if v is not None)
    if active_weight <= 0.0:
        score = 0.0
    else:
        weighted_sum = sum(
            float(v) * weights[k] for k, v in components.items() if v is not None
        )
        score = round(max(0.0, min(100.0, weighted_sum / active_weight)), 2)

    return score, {
        "ranking_score": score,
        "components": components,
        "weights": weights,
    }


def _check_eligibility(
    cand: MomentCandidate,
    min_dur: float,
    max_dur: float,
    min_quality: float,
    min_context: float,
) -> Optional[str]:
    """Return rejection reason string if candidate is ineligible, else None."""
    if not (
        math.isfinite(cand.start_time)
        and math.isfinite(cand.end_time)
        and math.isfinite(cand.duration)
    ):
        return "invalid_timestamps"
    if cand.start_time < 0.0 or cand.end_time <= cand.start_time:
        return "invalid_timestamps"
    if abs((cand.end_time - cand.start_time) - cand.duration) > 1e-3:
        return "invalid_timestamps"

    if cand.duration < min_dur - 1e-6 or cand.duration > max_dur + 1e-6:
        return "duration_out_of_range"

    if not cand.transcript_text.strip():
        return "empty_transcript"

    bo = cand.detection_metadata.get("boundary_optimization")
    if isinstance(bo, dict) and bo.get("is_suitable") is False:
        return "unsuitable_boundary"

    if cand.quality_score is None or cand.quality_score < min_quality:
        return "low_quality"

    if cand.context_score is not None and cand.context_score < min_context:
        return "insufficient_context"

    return None


def _overlap_ratio(a: MomentCandidate, b: MomentCandidate) -> float:
    """Compute interval overlap ratio relative to the shorter candidate duration."""
    overlap = max(0.0, min(a.end_time, b.end_time) - max(a.start_time, b.start_time))
    shorter = min(a.duration, b.duration)
    if shorter <= 0.0:
        return 0.0
    return overlap / shorter


def select_final_clips(
    candidates: Sequence[MomentCandidate],
    requested_count: int = 10,
    min_quality_score: Optional[float] = None,
    max_overlap_ratio: Optional[float] = None,
) -> ClipSelectionResult:
    """
    Filter, rank, deduplicate, and select up to `requested_count` clips.
    Never fabricates artificial candidates when fewer qualify.
    """
    if requested_count not in settings.moment_allowed_clip_counts:
        raise ValueError(
            f"Unsupported requested_count={requested_count}. "
            f"Allowed values: {settings.moment_allowed_clip_counts}."
        )

    min_dur = settings.moment_min_duration_seconds
    max_dur = settings.moment_max_duration_seconds
    min_qual = (
        min_quality_score
        if min_quality_score is not None
        else settings.moment_selection_min_quality_score
    )
    min_ctx = settings.moment_context_min_score
    overlap_limit = (
        max_overlap_ratio
        if max_overlap_ratio is not None
        else settings.moment_max_overlap_ratio
    )

    rejected: Counter[str] = Counter()
    ranked_pool: List[Tuple[float, MomentCandidate]] = []

    for cand in candidates:
        reason = _check_eligibility(cand, min_dur, max_dur, min_qual, min_ctx)
        if reason is not None:
            rejected[reason] += 1
            continue

        rank_score, rank_meta = _compute_ranking_score(cand)
        updated_meta = dict(cand.detection_metadata)
        updated_meta["ranking"] = rank_meta
        enriched = cand.model_copy(update={"detection_metadata": updated_meta})
        ranked_pool.append((rank_score, enriched))

    # Deterministic baseline sort
    ranked_pool.sort(
        key=lambda item: (
            -item[0],
            -(item[1].quality_score or 0.0),
            item[1].start_time,
            item[1].end_time,
            item[1].candidate_id,
        )
    )

    selected: List[MomentCandidate] = []
    category_counts: Counter[str] = Counter()
    remaining = list(ranked_pool)

    while remaining and len(selected) < requested_count:
        # Filter out exact duplicates and high-overlap candidates against already selected
        next_remaining: List[Tuple[float, MomentCandidate]] = []
        for r_score, cand in remaining:
            is_dup = any(
                abs(cand.start_time - s.start_time) <= 1e-6
                and abs(cand.end_time - s.end_time) <= 1e-6
                for s in selected
            )
            if is_dup:
                rejected["exact_duplicate"] += 1
                continue

            too_much_overlap = any(
                _overlap_ratio(cand, s) > overlap_limit for s in selected
            )
            if too_much_overlap:
                rejected["high_overlap"] += 1
                continue

            next_remaining.append((r_score, cand))

        if not next_remaining:
            remaining = []
            break

        # Pick best candidate using gentle diversity penalty only for known categories
        best_idx = 0
        best_key = None
        for idx, (r_score, cand) in enumerate(next_remaining):
            cat_val = cand.category.value
            penalty = (
                settings.moment_diversity_penalty * category_counts[cat_val]
                if cand.category != MomentCategory.UNKNOWN
                else 0.0
            )
            effective_score = r_score - penalty
            key = (
                effective_score,
                r_score,
                cand.quality_score or 0.0,
                -cand.start_time,
                cand.candidate_id,
            )
            if best_key is None or key > best_key:
                best_key = key
                best_idx = idx

        _, chosen = next_remaining.pop(best_idx)
        selected.append(chosen)
        if chosen.category != MomentCategory.UNKNOWN:
            category_counts[chosen.category.value] += 1
        remaining = next_remaining

    # Any remaining non-overlapping eligible candidates beyond requested_count
    for _, cand in remaining:
        is_dup = any(
            abs(cand.start_time - s.start_time) <= 1e-6
            and abs(cand.end_time - s.end_time) <= 1e-6
            for s in selected
        )
        if is_dup:
            rejected["exact_duplicate"] += 1
        elif any(_overlap_ratio(cand, s) > overlap_limit for s in selected):
            rejected["high_overlap"] += 1
        else:
            rejected["exceeded_requested_count"] += 1

    actual_count = len(selected)
    return ClipSelectionResult(
        requested_count=requested_count,
        actual_count=actual_count,
        fulfilled=(actual_count == requested_count),
        selected_candidates=selected,
        rejected_counts=dict(rejected),
        selection_metadata={
            "total_input_candidates": len(candidates),
            "eligible_candidates": len(ranked_pool),
            "min_quality_score": min_qual,
            "max_overlap_ratio": overlap_limit,
            "diversity_penalty": settings.moment_diversity_penalty,
            "category_distribution": dict(category_counts),
        },
    )


class DeterministicClipSelector(QualityFilterAndRanker, MomentSelector):
    """Concrete QualityFilterAndRanker + MomentSelector implementation."""

    def __init__(
        self,
        requested_count: int = 10,
        min_quality_score: Optional[float] = None,
        max_overlap_ratio: Optional[float] = None,
    ) -> None:
        self.requested_count = requested_count
        self.min_quality_score = min_quality_score
        self.max_overlap_ratio = max_overlap_ratio

    def filter_and_rank(
        self,
        candidates: Sequence[MomentCandidate],
    ) -> List[MomentCandidate]:
        return select_final_clips(
            candidates,
            requested_count=max(settings.moment_allowed_clip_counts),
            min_quality_score=self.min_quality_score,
            max_overlap_ratio=self.max_overlap_ratio,
        ).selected_candidates

    def select_final_moments(
        self,
        candidates: Sequence[MomentCandidate],
    ) -> List[MomentCandidate]:
        return select_final_clips(
            candidates,
            requested_count=self.requested_count,
            min_quality_score=self.min_quality_score,
            max_overlap_ratio=self.max_overlap_ratio,
        ).selected_candidates
