"""
Deterministic Foundation Provider, Validator & SQLite Repository
for Phase 6.1 AI Content Generation.

Reproducible, grounded implementation that prepares context from saved
transcripts and clip records without inventing speaker statements or quotes.
"""

import json
import uuid
from typing import Any, Dict, List, Optional, Union

from app.core.config import settings
from app.db.database import (
    create_clip_content_record,
    get_clip_by_id,
    get_clip_content_by_id,
    get_transcript_with_segments,
    list_clip_contents_by_clip_id,
)
from app.services.content_generation.models import (
    CaptionStyle,
    CaptionVariation,
    ClipContentRecord,
    ContentClipNotFoundError,
    ContentGenerationInput,
    ContentGenerationStatus,
    ContentTranscriptNotFoundError,
    ContentValidationResult,
    DescriptionStyle,
    DescriptionVariation,
    EmptyContentTranscriptError,
    GeneratedContentDraft,
    GenerationMethod,
    HashtagGroup,
    HashtagItem,
    HookOriginType,
    HookVariation,
    InvalidPlatformError,
    TargetPlatform,
    TitleStyle,
    TitleVariation,
)


def resolve_target_platform(
    platform: Optional[Union[TargetPlatform, str]],
) -> TargetPlatform:
    """Resolve and validate a target platform against configured supported platforms."""
    raw = platform if platform is not None else settings.content_supported_platforms[0]
    if isinstance(raw, TargetPlatform):
        val = raw.value
        member = raw
    elif isinstance(raw, str):
        val = raw.strip().lower()
        member = next((m for m in TargetPlatform if m.value == val), None)
        if member is None:
            raise InvalidPlatformError(
                f"Unsupported target platform '{raw}'. "
                f"Supported: {', '.join(settings.content_supported_platforms)}."
            )
    else:
        raise InvalidPlatformError(f"Invalid platform value: {raw}")

    if val not in settings.content_supported_platforms:
        raise InvalidPlatformError(
            f"Platform '{val}' is not enabled in CONTENT_SUPPORTED_PLATFORMS."
        )
    return member


def prepare_content_generation_input(
    clip_id: str,
    *,
    target_platform: Optional[Union[TargetPlatform, str]] = None,
    language: Optional[str] = None,
    candidate_category: str = "unknown",
    spoken_hook_text: Optional[str] = None,
    engagement_score: Optional[float] = None,
    quality_score: Optional[float] = None,
) -> ContentGenerationInput:
    """
    Assemble a grounded `ContentGenerationInput` from an existing rendered clip
    and its source video's saved transcript segments.
    """
    if not clip_id or not str(clip_id).strip():
        raise ContentClipNotFoundError("Clip ID cannot be empty.")

    platform = resolve_target_platform(target_platform)
    clip = get_clip_by_id(clip_id)
    if not clip:
        raise ContentClipNotFoundError(f"Rendered clip '{clip_id}' not found.")

    transcript = get_transcript_with_segments(clip["video_id"])
    if not transcript:
        raise ContentTranscriptNotFoundError(
            f"No saved transcript found for video '{clip['video_id']}'."
        )

    segments = transcript.get("segments") or []
    clip_start = float(clip["start_time"])
    clip_end = float(clip["end_time"])

    overlapping_segments = [
        {
            "segment_index": seg.get("segment_index"),
            "start_time": float(seg["start_time"]),
            "end_time": float(seg["end_time"]),
            "text": " ".join(str(seg.get("text") or "").strip().split()),
        }
        for seg in segments
        if float(seg["end_time"]) > clip_start and float(seg["start_time"]) < clip_end
    ]
    clip_text = " ".join(s["text"] for s in overlapping_segments if s["text"]).strip()
    if not clip_text:
        raise EmptyContentTranscriptError(
            f"No spoken transcript text overlaps clip '{clip_id}' [{clip_start}s, {clip_end}s]."
        )

    return ContentGenerationInput(
        video_id=clip["video_id"],
        clip_id=clip_id,
        candidate_id=clip.get("candidate_id"),
        target_platform=platform,
        language=(language or settings.content_default_language).strip().lower(),
        clip_start_time=clip_start,
        clip_end_time=clip_end,
        clip_duration=round(clip_end - clip_start, 3),
        clip_transcript_text=clip_text,
        full_transcript_id=transcript["id"],
        clip_segments=overlapping_segments,
        spoken_hook_text=spoken_hook_text,
        candidate_category=candidate_category or "unknown",
        engagement_score=engagement_score,
        quality_score=quality_score,
        clip_metadata={
            "actual_duration": clip.get("actual_duration"),
            "stored_filename": clip.get("stored_filename"),
        },
    )


def _truncate_cleanly(text: str, max_len: int) -> str:
    cleaned = " ".join(text.strip().split())
    if len(cleaned) <= max_len:
        return cleaned
    cut = cleaned[: max(1, max_len - 3)].rsplit(" ", 1)[0]
    return (cut or cleaned[: max(1, max_len - 3)]) + "..."


class DeterministicTemplateContentProvider:
    """
    Reproducible template-based foundation provider.
    Generates grounded placeholder/template drafts strictly from clip transcript
    text and metadata without fabricating quotes or speaker claims.
    """

    name = "deterministic_template_v1"
    generation_method = GenerationMethod.DETERMINISTIC_TEMPLATE

    def generate(self, context: ContentGenerationInput) -> GeneratedContentDraft:
        first_sentence = context.clip_transcript_text.split(".")[0].strip()
        title_base = context.spoken_hook_text.strip() if context.spoken_hook_text else first_sentence
        title = _truncate_cleanly(title_base, settings.content_max_title_length)

        if context.spoken_hook_text and context.spoken_hook_text.strip():
            hook = _truncate_cleanly(context.spoken_hook_text, settings.content_max_title_length)
            is_hook_spoken = True
        else:
            category_label = (
                context.candidate_category.replace("_", " ").title()
                if context.candidate_category != "unknown"
                else "Highlight"
            )
            hook = _truncate_cleanly(
                f"[{category_label}] {first_sentence}",
                settings.content_max_title_length,
            )
            is_hook_spoken = False

        caption = _truncate_cleanly(
            context.clip_transcript_text,
            settings.content_max_caption_length,
        )
        description = _truncate_cleanly(
            f"Clip summary ({context.clip_duration:.1f}s): {context.clip_transcript_text}",
            settings.content_max_description_length,
        )

        hashtags: List[str] = []
        if context.candidate_category and context.candidate_category != "unknown":
            hashtags.append(f"#{context.candidate_category.lower().replace(' ', '')}")
        platform_tag = {
            TargetPlatform.YOUTUBE_SHORTS: "#shorts",
            TargetPlatform.INSTAGRAM_REELS: "#reels",
            TargetPlatform.TIKTOK: "#tiktok",
        }[context.target_platform]
        hashtags.append(platform_tag)
        hashtags = hashtags[: settings.content_max_hashtag_count]

        return GeneratedContentDraft(
            target_platform=context.target_platform,
            language=context.language,
            generation_method=self.generation_method,
            title=title,
            hook=hook,
            is_hook_spoken=is_hook_spoken,
            caption=caption,
            description=description,
            hashtags=hashtags,
        )


class BasicContentValidator:
    """Validates length constraints, hashtag limits, and grounding invariants."""

    def validate(
        self,
        draft: GeneratedContentDraft,
        context: ContentGenerationInput,
    ) -> ContentValidationResult:
        errors: List[str] = []
        warnings: List[str] = []

        if not draft.title.strip():
            errors.append("Generated title cannot be empty.")
        elif len(draft.title) > settings.content_max_title_length:
            errors.append(
                f"Title exceeds max length ({len(draft.title)} > {settings.content_max_title_length})."
            )

        if len(draft.caption) > settings.content_max_caption_length:
            errors.append(
                f"Caption exceeds max length ({len(draft.caption)} > {settings.content_max_caption_length})."
            )

        if len(draft.description) > settings.content_max_description_length:
            errors.append(
                f"Description exceeds max length ({len(draft.description)} > {settings.content_max_description_length})."
            )

        if len(draft.hashtags) > settings.content_max_hashtag_count:
            errors.append(
                f"Hashtag count exceeds max ({len(draft.hashtags)} > {settings.content_max_hashtag_count})."
            )

        if draft.is_hook_spoken and draft.hook.strip() not in context.clip_transcript_text:
            errors.append("Hook marked as spoken does not appear verbatim in clip transcript.")

        return ContentValidationResult(
            is_valid=len(errors) == 0,
            errors=errors,
            warnings=warnings,
        )


def _row_to_record(row: Dict[str, Any]) -> ClipContentRecord:
    raw_titles = json.loads(row.get("title_variations") or "[]")
    raw_hooks = json.loads(row.get("hook_variations") or "[]")
    raw_captions = json.loads(row.get("caption_variations") or "[]")
    raw_descriptions = json.loads(row.get("description_variations") or "[]")
    raw_hashtag_items = json.loads(row.get("hashtag_items") or "[]")
    return ClipContentRecord(
        content_id=row["id"],
        video_id=row["video_id"],
        clip_id=row["clip_id"],
        candidate_id=row.get("candidate_id"),
        version_number=int(row["version_number"]),
        target_platform=TargetPlatform(row["target_platform"]),
        language=row["language"],
        generation_method=GenerationMethod(row["generation_method"]),
        status=ContentGenerationStatus(row["status"]),
        title=row.get("title"),
        title_style=TitleStyle(row["title_style"]) if row.get("title_style") else None,
        title_variations=[TitleVariation(**tv) for tv in raw_titles],
        hook=row.get("hook"),
        is_hook_spoken=bool(row.get("is_hook_spoken", 0)),
        hook_type=HookOriginType(row["hook_type"]) if row.get("hook_type") else None,
        hook_source_start=row.get("hook_source_start"),
        hook_source_end=row.get("hook_source_end"),
        hook_variations=[HookVariation(**hv) for hv in raw_hooks],
        caption=row.get("caption"),
        caption_style=CaptionStyle(row["caption_style"]) if row.get("caption_style") else None,
        caption_variations=[CaptionVariation(**cv) for cv in raw_captions],
        description=row.get("description"),
        description_style=DescriptionStyle(row["description_style"]) if row.get("description_style") else None,
        description_variations=[DescriptionVariation(**dv) for dv in raw_descriptions],
        hashtags=json.loads(row.get("hashtags") or "[]"),
        hashtag_items=[HashtagItem(**hi) for hi in raw_hashtag_items],
        error_message=row.get("error_message"),
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


class SQLiteContentRepository:
    """SQLite-backed versioned persistence for `clip_contents`."""

    def save_content(
        self,
        context: ContentGenerationInput,
        draft: GeneratedContentDraft,
        status: ContentGenerationStatus = ContentGenerationStatus.COMPLETED,
        error_message: Optional[str] = None,
    ) -> ClipContentRecord:
        content_id = str(uuid.uuid4())
        row = create_clip_content_record(
            content_id=content_id,
            video_id=context.video_id,
            clip_id=context.clip_id,
            target_platform=draft.target_platform.value,
            language=draft.language,
            generation_method=draft.generation_method.value,
            candidate_id=context.candidate_id,
            status=status.value,
            title=draft.title,
            title_style=draft.title_style.value if draft.title_style else None,
            title_variations_json=json.dumps([tv.model_dump(mode="json") for tv in draft.title_variations]),
            hook=draft.hook,
            is_hook_spoken=draft.is_hook_spoken,
            hook_type=draft.hook_type.value if draft.hook_type else None,
            hook_source_start=draft.hook_source_start,
            hook_source_end=draft.hook_source_end,
            hook_variations_json=json.dumps([hv.model_dump(mode="json") for hv in draft.hook_variations]),
            caption=draft.caption,
            caption_style=draft.caption_style.value if draft.caption_style else None,
            caption_variations_json=json.dumps([cv.model_dump(mode="json") for cv in draft.caption_variations]),
            description=draft.description,
            description_style=draft.description_style.value if draft.description_style else None,
            description_variations_json=json.dumps([dv.model_dump(mode="json") for dv in draft.description_variations]),
            hashtags_json=json.dumps(draft.hashtags),
            hashtag_items_json=json.dumps([hi.model_dump(mode="json") for hi in draft.hashtag_items]),
            error_message=error_message,
        )
        return _row_to_record(row)

    def get_content_by_id(self, content_id: str) -> Optional[ClipContentRecord]:
        row = get_clip_content_by_id(content_id)
        return _row_to_record(row) if row else None

    def list_content_by_clip_id(
        self,
        clip_id: str,
        target_platform: Optional[TargetPlatform] = None,
    ) -> List[ClipContentRecord]:
        plat_val = target_platform.value if target_platform is not None else None
        rows = list_clip_contents_by_clip_id(clip_id, target_platform=plat_val)
        return [_row_to_record(r) for r in rows]
