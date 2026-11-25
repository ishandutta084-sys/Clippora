from typing import List, Protocol, Sequence

from app.services.moment_detection.models import (
    MomentCandidate,
    TranscriptContextWindow,
)


class CandidateExtractor(Protocol):
    """Extract initial candidate moments from prepared transcript context windows."""

    def extract_candidates(
        self,
        windows: Sequence[TranscriptContextWindow],
    ) -> List[MomentCandidate]: ...


class CandidateScorer(Protocol):
    """Score candidate moments for engagement and overall quality."""

    def score_candidates(
        self,
        candidates: Sequence[MomentCandidate],
    ) -> List[MomentCandidate]: ...


class HookAnalyzer(Protocol):
    """Identify or extract opening hook text for candidate moments."""

    def analyze_hooks(
        self,
        candidates: Sequence[MomentCandidate],
    ) -> List[MomentCandidate]: ...


class BoundarySelector(Protocol):
    """Refine clip start/end boundaries within configured min/max durations."""

    def refine_boundaries(
        self,
        candidates: Sequence[MomentCandidate],
    ) -> List[MomentCandidate]: ...


class QualityFilterAndRanker(Protocol):
    """Filter candidates below minimum quality threshold and rank remaining moments."""

    def filter_and_rank(
        self,
        candidates: Sequence[MomentCandidate],
    ) -> List[MomentCandidate]: ...


class MomentSelector(Protocol):
    """Select final non-overlapping top moments up to max_candidates_per_video."""

    def select_final_moments(
        self,
        candidates: Sequence[MomentCandidate],
    ) -> List[MomentCandidate]: ...
