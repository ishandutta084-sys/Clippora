"""
Data contracts for Phase 4 AI Moment Detection.

Planned future SQLite persistence (not created in Task 4.1):
- `detected_moments`: id (TEXT PK), video_id (TEXT FK -> videos.id ON DELETE CASCADE),
  candidate_id, start_time (REAL), end_time (REAL), duration (REAL),
  transcript_text (TEXT), category (TEXT), hook_text (TEXT),
  engagement_score (REAL), quality_score (REAL), detection_metadata (TEXT JSON),
  created_at (TIMESTAMP).
"""

import math
import uuid
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, model_validator


class MomentCategory(str, Enum):
    """Supported editorial categories for detected video moments."""

    STORYTELLING = "storytelling"
    EDUCATIONAL = "educational"
    FUNNY = "funny"
    EMOTIONAL = "emotional"
    CONTROVERSIAL = "controversial"
    SURPRISING = "surprising"
    MOTIVATIONAL = "motivational"
    OPINION = "opinion"
    UNKNOWN = "unknown"


class HookType(str, Enum):
    """Supported opening hook classifications for detected moments."""

    QUESTION = "question"
    CURIOSITY = "curiosity"
    SURPRISE = "surprise"
    OPINION = "opinion"
    CONTRAST = "contrast"
    STORYTELLING = "storytelling"
    UNKNOWN = "unknown"


class TranscriptContextSegment(BaseModel):
    """Immutable view of a saved transcript segment with preserved timestamps."""

    segment_index: int = Field(..., ge=0)
    start_time: float = Field(..., ge=0.0)
    end_time: float = Field(..., gt=0.0)
    text: str

    @model_validator(mode="after")
    def _validate_timestamps(self) -> "TranscriptContextSegment":
        if not (math.isfinite(self.start_time) and math.isfinite(self.end_time)):
            raise ValueError("Segment timestamps must be finite numbers.")
        if self.end_time <= self.start_time:
            raise ValueError("Segment end_time must be greater than start_time.")
        return self


class TranscriptContextWindow(BaseModel):
    """Grouped chronological transcript segments with surrounding context."""

    window_index: int = Field(..., ge=0)
    video_id: str
    transcript_id: str
    start_time: float = Field(..., ge=0.0)
    end_time: float = Field(..., gt=0.0)
    duration: float = Field(..., gt=0.0)
    text: str
    segments: List[TranscriptContextSegment]
    leading_context_text: str = ""
    trailing_context_text: str = ""

    @model_validator(mode="after")
    def _validate_window(self) -> "TranscriptContextWindow":
        if not self.segments:
            raise ValueError("Context window must contain at least one segment.")
        if self.end_time <= self.start_time:
            raise ValueError("Context window end_time must be greater than start_time.")
        return self


class MomentCandidate(BaseModel):
    """Structured contract for a candidate or selected engaging video moment."""

    candidate_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    video_id: str
    start_time: float = Field(..., ge=0.0)
    end_time: float = Field(..., gt=0.0)
    duration: float = Field(..., gt=0.0)
    transcript_text: str = Field(..., min_length=1)
    category: MomentCategory = MomentCategory.UNKNOWN
    hook_text: Optional[str] = None
    hook_type: HookType = HookType.UNKNOWN
    hook_score: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    context_score: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    engagement_score: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    quality_score: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    detection_metadata: Dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    @model_validator(mode="after")
    def _validate_moment(self) -> "MomentCandidate":
        if not (
            math.isfinite(self.start_time)
            and math.isfinite(self.end_time)
            and math.isfinite(self.duration)
        ):
            raise ValueError("Moment timestamps and duration must be finite numbers.")
        if self.end_time <= self.start_time:
            raise ValueError("Moment end_time must be greater than start_time.")
        expected_duration = self.end_time - self.start_time
        if abs(self.duration - expected_duration) > 1e-3:
            raise ValueError(
                f"Moment duration ({self.duration}) must match end_time - start_time ({expected_duration:.6f})."
            )
        if not self.transcript_text.strip():
            raise ValueError("Moment transcript_text cannot be blank.")
        return self
