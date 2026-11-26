"""
Caption & Description Generation Service for Clippora (Phase 6, Task 6.3).

Generates deterministic, transcript-grounded social media caption variations
(up to 3) and standard/short clip descriptions using the Phase 6.1 architecture
and Task 6.2 text helpers, without inventing quotes, facts, or hashtags.
"""

import re
from typing import List, Optional, Sequence, Union

from pydantic import BaseModel

from app.core.config import settings
from app.services.content_generation.deterministic_provider import (
    SQLiteContentRepository,
    _truncate_cleanly,
    prepare_content_generation_input,
)
from app.services.content_generation.models import (
    CaptionStyle,
    CaptionVariation,
    ClipContentRecord,
    ContentGenerationError,
    ContentGenerationInput,
    ContentGenerationStatus,
    ContentValidationError,
    ContentValidationResult,
    DescriptionStyle,
    DescriptionVariation,
    GeneratedContentDraft,
    GenerationMethod,
    TargetPlatform,
)
from app.services.content_generation.title_hook_service import (
    _clean_subject_phrase,
    _extract_topic_core,
    _split_sentences,
)

MAX_CAPTION_VARIATIONS = 3
SHORT_DESCRIPTION_MAX_CHARS = 160

_UNSUPPORTED_CLAIM_RE = re.compile(
    r"\b(?:100%\s+guaranteed|overnight\s+millionaire|miracle\s+cure|proven\s+to\s+double)\b",
    re.IGNORECASE,
)
_QUOTED_TEXT_RE = re.compile(r'"([^"]+)"')


class CaptionDescriptionGenerationResult(BaseModel):
    """Result of generating, validating, and persisting captions and descriptions."""

    clip_id: str
    video_id: str
    candidate_id: Optional[str] = None
    captions: List[CaptionVariation]
    descriptions: List[DescriptionVariation]
    validation: ContentValidationResult
    record: Optional[ClipContentRecord] = None


# ---------------------------------------------------------------------------
# Caption Generation (up to 3 grounded variations)
# ---------------------------------------------------------------------------

def _build_caption_for_style(
    style: CaptionStyle,
    context: ContentGenerationInput,
    sentences: Sequence[str],
    limit: int,
) -> str:
    main_point = _clean_subject_phrase(sentences[0])
    topic_core = _extract_topic_core(sentences[0])
    second_point = _clean_subject_phrase(sentences[1]) if len(sentences) > 1 else ""

    if style == CaptionStyle.ENGAGING_CONVERSATIONAL:
        body = f"{main_point} What has your experience been with {topic_core[0].lower() + topic_core[1:] if len(topic_core) > 1 else topic_core}?"
        return _truncate_cleanly(body, limit)

    if style == CaptionStyle.INFORMATIVE_EDUCATIONAL:
        takeaway = f"{main_point} {second_point}".strip() if second_point else main_point
        return _truncate_cleanly(f"Key takeaway: {takeaway}", limit)

    if style == CaptionStyle.STORYTELLING:
        narrative = f"{main_point} {second_point}".strip() if second_point else main_point
        return _truncate_cleanly(f"Clip story: {narrative}", limit)

    if style == CaptionStyle.THOUGHT_PROVOKING:
        return _truncate_cleanly(
            f"Something worth considering: {main_point} How would you approach this?",
            limit,
        )

    # MINIMAL_DIRECT
    return _truncate_cleanly(main_point, limit)


def generate_caption_variations(
    context: ContentGenerationInput,
    *,
    styles: Optional[Sequence[CaptionStyle]] = None,
    avoid_title: Optional[str] = None,
    max_length: Optional[int] = None,
) -> List[CaptionVariation]:
    """
    Generate up to 3 grounded social media caption variations.
    Selects styles appropriate to the transcript/category unless `styles` is specified.
    """
    limit = max_length or settings.content_max_caption_length
    sentences = _split_sentences(context.clip_transcript_text)
    if not sentences:
        return []

    if styles is not None:
        ordered_styles = list(styles)
    else:
        ordered_styles = []
        cat = context.candidate_category.lower()
        if cat == "educational":
            ordered_styles.append(CaptionStyle.INFORMATIVE_EDUCATIONAL)
        elif cat == "storytelling":
            ordered_styles.append(CaptionStyle.STORYTELLING)
        ordered_styles.extend([
            CaptionStyle.ENGAGING_CONVERSATIONAL,
            CaptionStyle.THOUGHT_PROVOKING,
            CaptionStyle.MINIMAL_DIRECT,
        ])

    avoid_norm = (avoid_title or "").strip().lower()
    variations: List[CaptionVariation] = []
    seen_lower: set[str] = set()

    for st in ordered_styles:
        if len(variations) >= MAX_CAPTION_VARIATIONS:
            break
        raw = _build_caption_for_style(st, context, sentences, limit)
        if not raw or raw.lower() in seen_lower:
            continue
        # Avoid repeating the exact title unnecessarily when alternatives exist
        if avoid_norm and raw.lower() == avoid_norm and st == CaptionStyle.MINIMAL_DIRECT and len(variations) > 0:
            continue
        seen_lower.add(raw.lower())
        variations.append(CaptionVariation(caption=raw, style=st))

    return variations[:MAX_CAPTION_VARIATIONS]


# ---------------------------------------------------------------------------
# Description Generation (standard & short)
# ---------------------------------------------------------------------------

def generate_description_variations(
    context: ContentGenerationInput,
    *,
    max_length: Optional[int] = None,
    include_short: bool = True,
) -> List[DescriptionVariation]:
    """
    Generate a grounded standard description and an optional short description
    from the clip's transcript and duration metadata.
    """
    limit = max_length or settings.content_max_description_length
    sentences = _split_sentences(context.clip_transcript_text)
    if not sentences:
        return []

    summary_body = " ".join(_clean_subject_phrase(s) for s in sentences)
    cat_note = (
        f" ({context.candidate_category.replace('_', ' ')} clip, {context.clip_duration:.1f}s)"
        if context.candidate_category and context.candidate_category != "unknown"
        else f" ({context.clip_duration:.1f}s clip)"
    )
    standard_text = _truncate_cleanly(f"Summary{cat_note}: {summary_body}", limit)

    results: List[DescriptionVariation] = [
        DescriptionVariation(description=standard_text, style=DescriptionStyle.STANDARD)
    ]

    if include_short:
        short_limit = min(limit, SHORT_DESCRIPTION_MAX_CHARS)
        short_text = _truncate_cleanly(_clean_subject_phrase(sentences[0]), short_limit)
        if short_text and short_text.lower() != standard_text.lower():
            results.append(DescriptionVariation(description=short_text, style=DescriptionStyle.SHORT))

    return results


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

def validate_captions_and_descriptions(
    captions: Sequence[CaptionVariation],
    descriptions: Sequence[DescriptionVariation],
    context: ContentGenerationInput,
    *,
    max_caption_length: Optional[int] = None,
    max_description_length: Optional[int] = None,
) -> ContentValidationResult:
    """
    Validate generated captions and descriptions for non-emptiness, length
    limits, duplicates, absence of hashtags, fabricated quotes, and detectable
    unsupported claims.
    """
    cap_limit = max_caption_length or settings.content_max_caption_length
    desc_limit = max_description_length or settings.content_max_description_length
    errors: List[str] = []
    warnings: List[str] = []

    if not captions:
        errors.append("No valid caption variations could be generated from transcript.")
    if not descriptions:
        errors.append("No valid description variations could be generated from transcript.")

    seen_caps: set[str] = set()
    for cv in captions:
        txt = cv.caption.strip()
        if not txt:
            errors.append("Caption variation cannot be empty.")
        elif len(txt) > cap_limit:
            errors.append(f"Caption exceeds max length ({len(txt)} > {cap_limit}).")
        if txt.lower() in seen_caps:
            errors.append(f"Duplicate caption variation detected: '{txt}'.")
        seen_caps.add(txt.lower())

        if "#" in txt:
            errors.append("Caption must not contain hashtags in Task 6.3.")
        if _UNSUPPORTED_CLAIM_RE.search(txt) and not _UNSUPPORTED_CLAIM_RE.search(context.clip_transcript_text):
            errors.append(f"Caption contains unsupported claim: '{txt}'.")
        for quoted in _QUOTED_TEXT_RE.findall(txt):
            if quoted not in context.clip_transcript_text:
                errors.append(f"Caption contains fabricated quote not in transcript: '\"{quoted}\"'.")

    seen_descs: set[str] = set()
    for dv in descriptions:
        txt = dv.description.strip()
        if not txt:
            errors.append("Description variation cannot be empty.")
        elif len(txt) > desc_limit:
            errors.append(f"Description exceeds max length ({len(txt)} > {desc_limit}).")
        if txt.lower() in seen_descs:
            errors.append(f"Duplicate description variation detected: '{txt}'.")
        seen_descs.add(txt.lower())

        if _UNSUPPORTED_CLAIM_RE.search(txt) and not _UNSUPPORTED_CLAIM_RE.search(context.clip_transcript_text):
            errors.append(f"Description contains unsupported claim: '{txt}'.")
        for quoted in _QUOTED_TEXT_RE.findall(txt):
            if quoted not in context.clip_transcript_text:
                errors.append(f"Description contains fabricated quote not in transcript: '\"{quoted}\"'.")

    return ContentValidationResult(
        is_valid=len(errors) == 0,
        errors=errors,
        warnings=warnings,
    )


# ---------------------------------------------------------------------------
# Service Entry Point
# ---------------------------------------------------------------------------

def generate_captions_and_descriptions_for_clip(
    clip_id: str,
    *,
    target_platform: Optional[Union[TargetPlatform, str]] = None,
    language: Optional[str] = None,
    candidate_category: str = "unknown",
    styles: Optional[Sequence[CaptionStyle]] = None,
    avoid_title: Optional[str] = None,
    include_short_description: bool = True,
    require_candidate: bool = False,
    persist: bool = True,
) -> CaptionDescriptionGenerationResult:
    """
    Generate, validate, and optionally persist grounded caption and description
    variations for an existing rendered clip without overwriting earlier versions.
    """
    context = prepare_content_generation_input(
        clip_id=clip_id,
        target_platform=target_platform,
        language=language,
        candidate_category=candidate_category,
    )
    if require_candidate and not context.candidate_id:
        raise ContentGenerationError(f"Clip '{clip_id}' has no associated candidate_id.")

    captions = generate_caption_variations(
        context, styles=styles, avoid_title=avoid_title
    )
    descriptions = generate_description_variations(
        context, include_short=include_short_description
    )
    validation = validate_captions_and_descriptions(captions, descriptions, context)

    if not validation.is_valid:
        raise ContentValidationError("; ".join(validation.errors))

    record: Optional[ClipContentRecord] = None
    if persist:
        draft = GeneratedContentDraft(
            target_platform=context.target_platform,
            language=context.language,
            generation_method=GenerationMethod.DETERMINISTIC_TEMPLATE,
            caption=captions[0].caption,
            caption_style=captions[0].style,
            caption_variations=captions,
            description=descriptions[0].description,
            description_style=descriptions[0].style,
            description_variations=descriptions,
            hashtags=[],
        )
        repo = SQLiteContentRepository()
        record = repo.save_content(context, draft, status=ContentGenerationStatus.COMPLETED)

    return CaptionDescriptionGenerationResult(
        clip_id=context.clip_id,
        video_id=context.video_id,
        candidate_id=context.candidate_id,
        captions=captions,
        descriptions=descriptions,
        validation=validation,
        record=record,
    )
