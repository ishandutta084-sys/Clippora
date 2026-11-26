"""
Provider-independent interfaces (Protocols) for Phase 6 AI Content Generation.

Separates responsibilities for:
- Content generation (deterministic template or future local LLM / Ollama)
- Platform-specific formatting
- Hashtag generation
- Content validation & grounding checks
- Content persistence
"""

from typing import List, Optional, Protocol

from app.services.content_generation.models import (
    ClipContentRecord,
    ContentGenerationInput,
    ContentValidationResult,
    GeneratedContentDraft,
    GenerationMethod,
    TargetPlatform,
)


class ContentGenerationProvider(Protocol):
    """Generates a grounded content draft from transcript and clip context."""

    @property
    def name(self) -> str: ...

    @property
    def generation_method(self) -> GenerationMethod: ...

    def generate(self, context: ContentGenerationInput) -> GeneratedContentDraft: ...


class PlatformFormatter(Protocol):
    """Applies platform-specific formatting and length constraints to a draft."""

    def format_for_platform(
        self,
        draft: GeneratedContentDraft,
        platform: TargetPlatform,
    ) -> GeneratedContentDraft: ...


class HashtagGenerator(Protocol):
    """Generates grounded, non-spammy hashtags from clip context."""

    def generate_hashtags(
        self,
        context: ContentGenerationInput,
        platform: TargetPlatform,
    ) -> List[str]: ...


class ContentValidator(Protocol):
    """Validates generated drafts against length limits and grounding rules."""

    def validate(
        self,
        draft: GeneratedContentDraft,
        context: ContentGenerationInput,
    ) -> ContentValidationResult: ...


class ContentRepository(Protocol):
    """Persists and retrieves versioned clip content records."""

    def save_content(
        self,
        context: ContentGenerationInput,
        draft: GeneratedContentDraft,
    ) -> ClipContentRecord: ...

    def get_content_by_id(self, content_id: str) -> Optional[ClipContentRecord]: ...

    def list_content_by_clip_id(
        self,
        clip_id: str,
        target_platform: Optional[TargetPlatform] = None,
    ) -> List[ClipContentRecord]: ...
