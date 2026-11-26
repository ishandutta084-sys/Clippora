"""
Data contracts and exceptions for Phase 6.1 AI Content Generation Foundation.
"""

import uuid
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional, Union

from pydantic import BaseModel, Field, model_validator


class TargetPlatform(str, Enum):
    """Supported initial short-form social media target platforms."""

    INSTAGRAM_REELS = "instagram_reels"
    YOUTUBE_SHORTS = "youtube_shorts"
    TIKTOK = "tiktok"


class GenerationMethod(str, Enum):
    """Supported content generation backend strategies."""

    DETERMINISTIC_TEMPLATE = "deterministic_template"
    LOCAL_LLM = "local_llm"


class ContentGenerationStatus(str, Enum):
    """Lifecycle status of a persisted clip content version."""

    PENDING = "pending"
    COMPLETED = "completed"
    FAILED = "failed"


class TitleStyle(str, Enum):
    """Supported title style classifications."""

    CURIOSITY = "curiosity"
    EDUCATIONAL = "educational"
    QUESTION = "question"
    BOLD_STATEMENT = "bold_statement"
    STORYTELLING = "storytelling"


class HookOriginType(str, Enum):
    """Distinguishes verbatim spoken hooks from AI-generated editorial hooks."""

    SPOKEN = "spoken"
    EDITORIAL = "editorial"


class TitleVariation(BaseModel):
    """A single grounded title variation with its style label."""

    variation_id: str = ""
    title: str = Field(..., min_length=1)
    style: TitleStyle

    @model_validator(mode="after")
    def _ensure_deterministic_id(self) -> "TitleVariation":
        if not self.variation_id:
            self.variation_id = str(uuid.uuid5(uuid.NAMESPACE_OID, f"title:{self.style.value}:{self.title}"))
        return self


class HookVariation(BaseModel):
    """
    A single hook variation, strictly typed as either a verbatim spoken
    excerpt (with source timestamps) or an AI-generated editorial intro.
    """

    variation_id: str = ""
    text: str = Field(..., min_length=1)
    hook_type: HookOriginType
    is_spoken: bool
    is_ai_generated: bool
    label: str
    source_start_time: Optional[float] = Field(default=None, ge=0.0)
    source_end_time: Optional[float] = Field(default=None, gt=0.0)

    @model_validator(mode="after")
    def _ensure_deterministic_id(self) -> "HookVariation":
        if not self.variation_id:
            self.variation_id = str(uuid.uuid5(uuid.NAMESPACE_OID, f"hook:{self.hook_type.value}:{self.text}"))
        return self


class CaptionStyle(str, Enum):
    """Supported social media caption styles."""

    ENGAGING_CONVERSATIONAL = "engaging_conversational"
    INFORMATIVE_EDUCATIONAL = "informative_educational"
    STORYTELLING = "storytelling"
    THOUGHT_PROVOKING = "thought_provoking"
    MINIMAL_DIRECT = "minimal_direct"


class DescriptionStyle(str, Enum):
    """Supported clip description length/detail styles."""

    STANDARD = "standard"
    SHORT = "short"


class CaptionVariation(BaseModel):
    """A single grounded social media caption variation."""

    variation_id: str = ""
    caption: str = Field(..., min_length=1)
    style: CaptionStyle
    is_ai_generated: bool = True
    label: str = "AI-generated caption (not verbatim transcript)"

    @model_validator(mode="after")
    def _ensure_deterministic_id(self) -> "CaptionVariation":
        if not self.variation_id:
            self.variation_id = str(uuid.uuid5(uuid.NAMESPACE_OID, f"caption:{self.style.value}:{self.caption}"))
        return self


class DescriptionVariation(BaseModel):
    """A single grounded clip description variation."""

    variation_id: str = ""
    description: str = Field(..., min_length=1)
    style: DescriptionStyle
    is_ai_generated: bool = True
    label: str = "AI-generated summary (not verbatim transcript)"

    @model_validator(mode="after")
    def _ensure_deterministic_id(self) -> "DescriptionVariation":
        if not self.variation_id:
            self.variation_id = str(uuid.uuid5(uuid.NAMESPACE_OID, f"desc:{self.style.value}:{self.description}"))
        return self


class HashtagGroup(str, Enum):
    """Semantic grouping for grounded hashtags."""

    TOPIC = "topic"
    NICHE_CATEGORY = "niche_category"
    GENERAL_CONTENT = "general_content"


class HashtagItem(BaseModel):
    """A normalized hashtag with its semantic group and grounded source term."""

    tag: str = Field(..., pattern=r"^#[A-Za-z0-9]+$")
    group: HashtagGroup
    source_term: str


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------

class ContentGenerationError(Exception):
    """Base exception for Phase 6 content generation."""
    pass


class ContentClipNotFoundError(ContentGenerationError):
    """Raised when the target rendered clip does not exist in SQLite."""
    pass


class ContentTranscriptNotFoundError(ContentGenerationError):
    """Raised when no saved transcript exists for the clip's source video."""
    pass


class EmptyContentTranscriptError(ContentGenerationError):
    """Raised when the transcript contains no spoken text for the clip interval."""
    pass


class InvalidPlatformError(ContentGenerationError):
    """Raised when an unsupported target platform is requested."""
    pass


class ContentValidationError(ContentGenerationError):
    """Raised when generated content violates length, hashtag, or grounding rules."""
    pass


# ---------------------------------------------------------------------------
# Contracts
# ---------------------------------------------------------------------------

class ContentGenerationInput(BaseModel):
    """
    Grounded input context assembled from saved transcript segments,
    Phase 4 candidate metadata/scores, and Phase 5 clip metadata.
    """

    video_id: str
    clip_id: str
    candidate_id: Optional[str] = None
    target_platform: TargetPlatform = TargetPlatform.YOUTUBE_SHORTS
    language: str = "en"
    clip_start_time: float = Field(..., ge=0.0)
    clip_end_time: float = Field(..., gt=0.0)
    clip_duration: float = Field(..., gt=0.0)
    clip_transcript_text: str = Field(..., min_length=1)
    full_transcript_id: str
    clip_segments: List[Dict[str, Any]] = Field(default_factory=list)
    spoken_hook_text: Optional[str] = None
    candidate_category: str = "unknown"
    engagement_score: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    quality_score: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    clip_metadata: Dict[str, Any] = Field(default_factory=dict)


class GeneratedContentDraft(BaseModel):
    """
    Provider-independent draft output prior to persistence.
    `is_hook_spoken` explicitly distinguishes verbatim spoken hooks from
    generated editorial hooks to uphold grounding rules.
    """

    target_platform: TargetPlatform
    language: str = "en"
    generation_method: GenerationMethod
    title: str = ""
    title_style: Optional[TitleStyle] = None
    title_variations: List[TitleVariation] = Field(default_factory=list)
    hook: str = ""
    is_hook_spoken: bool = False
    hook_type: Optional[HookOriginType] = None
    hook_source_start: Optional[float] = None
    hook_source_end: Optional[float] = None
    hook_variations: List[HookVariation] = Field(default_factory=list)
    caption: str = ""
    caption_style: Optional[CaptionStyle] = None
    caption_variations: List[CaptionVariation] = Field(default_factory=list)
    description: str = ""
    description_style: Optional[DescriptionStyle] = None
    description_variations: List[DescriptionVariation] = Field(default_factory=list)
    hashtags: List[str] = Field(default_factory=list)
    hashtag_items: List[HashtagItem] = Field(default_factory=list)


class ContentValidationResult(BaseModel):
    """Result of length, hashtag-count, and grounding validation."""

    is_valid: bool
    errors: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)


class ClipContentRecord(BaseModel):
    """Persisted versioned content record linked to a rendered clip."""

    content_id: str
    video_id: str
    clip_id: str
    candidate_id: Optional[str] = None
    version_number: int = Field(..., ge=1)
    target_platform: TargetPlatform
    language: str
    generation_method: GenerationMethod
    status: ContentGenerationStatus
    title: Optional[str] = None
    title_style: Optional[TitleStyle] = None
    title_variations: List[TitleVariation] = Field(default_factory=list)
    hook: Optional[str] = None
    is_hook_spoken: bool = False
    hook_type: Optional[HookOriginType] = None
    hook_source_start: Optional[float] = None
    hook_source_end: Optional[float] = None
    hook_variations: List[HookVariation] = Field(default_factory=list)
    caption: Optional[str] = None
    caption_style: Optional[CaptionStyle] = None
    caption_variations: List[CaptionVariation] = Field(default_factory=list)
    description: Optional[str] = None
    description_style: Optional[DescriptionStyle] = None
    description_variations: List[DescriptionVariation] = Field(default_factory=list)
    hashtags: List[str] = Field(default_factory=list)
    hashtag_items: List[HashtagItem] = Field(default_factory=list)
    error_message: Optional[str] = None
    created_at: Union[datetime, str] = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: Union[datetime, str] = Field(default_factory=lambda: datetime.now(timezone.utc))


class PlatformFormattingProfile(BaseModel):
    """Configurable formatting preferences and limits for a target platform."""

    platform: TargetPlatform
    max_title_length: int = Field(..., ge=10)
    max_caption_length: int = Field(..., ge=50)
    max_description_length: int = Field(..., ge=50)
    max_hashtags: int = Field(..., ge=1)
    preferred_title_styles: List[TitleStyle] = Field(default_factory=list)
    preferred_caption_styles: List[CaptionStyle] = Field(default_factory=list)
    caption_first: bool = True


class PlatformContentPackage(BaseModel):
    """Platform-ready formatted content package derived from a ClipContentRecord."""

    package_id: Optional[str] = None
    clip_id: str
    video_id: str
    source_content_id: str
    source_content_version: int = Field(..., ge=1)
    package_version: int = Field(default=1, ge=1)
    target_platform: TargetPlatform
    selected_title: str = ""
    selected_hook: str = ""
    hook_type: Optional[HookOriginType] = None
    formatted_caption: str = ""
    formatted_description: str = ""
    hashtags: List[str] = Field(default_factory=list)
    combined_text: str = ""
    validation: ContentValidationResult
    created_at: Union[datetime, str] = Field(default_factory=lambda: datetime.now(timezone.utc))
