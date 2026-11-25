"""
End-to-End Moment Detection Pipeline Orchestrator (Phase 4).

Composes Tasks 4.2-4.6 in strict order without duplicating stage logic:
1. Retrieve saved video & transcript (or accept segments directly)
2. Extract candidate moments
3. Score engagement and quality
4. Analyze context and detect verbatim hooks
5. Optimize clip start/end timestamps
6. Filter, rank, deduplicate, and select requested clip count
"""

from typing import Any, Dict, List, Optional, Sequence

from app.db.database import get_transcript_with_segments, get_video_by_id
from app.services.boundary_optimization_service import optimize_candidates_boundaries
from app.services.clip_selection_service import ClipSelectionResult, select_final_clips
from app.services.context_hook_service import analyze_candidate_context_and_hook
from app.services.moment_detection.candidate_extractor import extract_candidates_from_segments
from app.services.moment_scoring_service import score_candidates


def detect_moments_from_segments(
    video_id: str,
    segments: Sequence[Dict[str, Any]],
    *,
    video_duration: Optional[float] = None,
    requested_count: int = 10,
    min_duration: Optional[float] = None,
    max_duration: Optional[float] = None,
    min_quality_score: Optional[float] = None,
    max_overlap_ratio: Optional[float] = None,
) -> ClipSelectionResult:
    """
    Synchronous, CPU-friendly moment detection pipeline suitable for threadpool
    or background worker execution.
    """
    # Step 2: Candidate extraction
    candidates = extract_candidates_from_segments(
        video_id=video_id,
        segments=segments,
        min_duration=min_duration,
        max_duration=max_duration,
    )
    if not candidates:
        return select_final_clips(
            [],
            requested_count=requested_count,
            min_quality_score=min_quality_score,
            max_overlap_ratio=max_overlap_ratio,
        )

    # Step 3: Engagement & quality scoring
    scored = score_candidates(candidates, transcript_segments=segments)

    # Step 4: Context analysis & verbatim hook detection
    hooked = [
        analyze_candidate_context_and_hook(cand, neighboring_segments=segments)
        for cand in scored
    ]

    # Step 5: Timestamp boundary optimization
    optimized = optimize_candidates_boundaries(
        hooked,
        transcript_segments=segments,
        video_duration=video_duration,
        min_duration=min_duration,
        max_duration=max_duration,
    )

    # Step 6: Quality filtering, ranking, deduplication & requested count selection
    return select_final_clips(
        optimized,
        requested_count=requested_count,
        min_quality_score=min_quality_score,
        max_overlap_ratio=max_overlap_ratio,
    )


def detect_moments_for_video(
    video_id: str,
    *,
    requested_count: int = 10,
    min_duration: Optional[float] = None,
    max_duration: Optional[float] = None,
    min_quality_score: Optional[float] = None,
    max_overlap_ratio: Optional[float] = None,
) -> ClipSelectionResult:
    """
    Retrieve saved video and transcript from SQLite and run the complete
    Phase 4 moment detection pipeline.
    """
    video = get_video_by_id(video_id)
    if not video:
        raise LookupError(f"Video '{video_id}' does not exist.")

    transcript = get_transcript_with_segments(video_id)
    if not transcript:
        raise LookupError(f"Transcript for video '{video_id}' does not exist.")

    video_duration = video.get("duration_seconds")
    if video_duration is None:
        video_duration = transcript.get("audio_duration")

    return detect_moments_from_segments(
        video_id=video_id,
        segments=transcript.get("segments", []),
        video_duration=float(video_duration) if video_duration is not None else None,
        requested_count=requested_count,
        min_duration=min_duration,
        max_duration=max_duration,
        min_quality_score=min_quality_score,
        max_overlap_ratio=max_overlap_ratio,
    )
