"""
AI Moment Detection Architecture (Phase 4, Task 4.1).

Establishes modular contracts for:
- Transcript segmentation and context preparation
- Candidate moment extraction
- Candidate scoring
- Hook and engagement analysis
- Clip boundary selection
- Quality filtering and ranking
- Final moment selection
"""

from app.services.moment_detection.candidate_extractor import (
    TranscriptCandidateExtractor,
    extract_candidates_from_segments,
    extract_candidates_from_video,
)
from app.services.moment_detection.context_preparer import (
    build_context_windows_from_segments,
    prepare_transcript_context_windows,
)
from app.services.moment_detection.interfaces import (
    BoundarySelector,
    CandidateExtractor,
    CandidateScorer,
    HookAnalyzer,
    MomentSelector,
    QualityFilterAndRanker,
)
from app.services.moment_detection.models import (
    HookType,
    MomentCandidate,
    MomentCategory,
    TranscriptContextSegment,
    TranscriptContextWindow,
)

__all__ = [
    "HookType",
    "MomentCategory",
    "MomentCandidate",
    "TranscriptContextSegment",
    "TranscriptContextWindow",
    "build_context_windows_from_segments",
    "prepare_transcript_context_windows",
    "CandidateExtractor",
    "CandidateScorer",
    "HookAnalyzer",
    "BoundarySelector",
    "QualityFilterAndRanker",
    "MomentSelector",
    "TranscriptCandidateExtractor",
    "extract_candidates_from_segments",
    "extract_candidates_from_video",
]
