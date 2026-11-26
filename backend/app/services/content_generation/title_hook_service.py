"""
Title & Hook Generation Service for Clippora (Phase 6, Task 6.2).

Generates up to 3 grounded title variations (with style labels) and up to 3
clearly distinguished hook variations (verbatim spoken excerpts with source
timestamps vs. clearly labeled AI-generated editorial hooks) using the
Phase 6.1 content generation architecture.
"""

import math
import re
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

from pydantic import BaseModel

from app.core.config import settings
from app.services.content_generation.deterministic_provider import (
    SQLiteContentRepository,
    _truncate_cleanly,
    prepare_content_generation_input,
)
from app.services.content_generation.models import (
    ClipContentRecord,
    ContentGenerationError,
    ContentGenerationInput,
    ContentGenerationStatus,
    ContentValidationError,
    ContentValidationResult,
    GeneratedContentDraft,
    GenerationMethod,
    HookOriginType,
    HookVariation,
    TargetPlatform,
    TitleStyle,
    TitleVariation,
)

MAX_TITLE_VARIATIONS = 3
MAX_HOOK_VARIATIONS = 3

_FILLER_PREFIX_RE = re.compile(
    r"^(?:so|and|but|well|um|uh|you know|actually|basically|like)\s+",
    re.IGNORECASE,
)
_UNSUPPORTED_CLICKBAIT_RE = re.compile(
    r"\b(?:100%\s+guaranteed|overnight\s+millionaire|miracle\s+cure|secret\s+hack\s+they\s+hide)\b",
    re.IGNORECASE,
)


class TitleHookGenerationResult(BaseModel):
    """Result of generating, validating, and persisting titles and hooks."""

    clip_id: str
    video_id: str
    candidate_id: Optional[str] = None
    titles: List[TitleVariation]
    hooks: List[HookVariation]
    validation: ContentValidationResult
    record: Optional[ClipContentRecord] = None


# ---------------------------------------------------------------------------
# Text Helpers
# ---------------------------------------------------------------------------

def _split_sentences(text: str) -> List[str]:
    cleaned = " ".join(text.strip().split())
    if not cleaned:
        return []
    parts = [p.strip() for p in re.split(r"(?<=[.!?])\s+", cleaned) if p.strip()]
    return parts or [cleaned]


def _clean_subject_phrase(text: str) -> str:
    cleaned = " ".join(text.strip().split())
    cleaned = _FILLER_PREFIX_RE.sub("", cleaned).strip()
    if cleaned and cleaned[0].islower():
        cleaned = cleaned[0].upper() + cleaned[1:]
    return cleaned


def _extract_topic_core(sentence: str) -> str:
    """Extract a concise topic phrase from a sentence without inventing words."""
    s = _clean_subject_phrase(sentence).rstrip(".!?")
    for prefix in (
        "Did you know ",
        "Here is why ",
        "Here's why ",
        "Here is how ",
        "Here's how ",
        "Nobody talks about ",
        "The reason ",
    ):
        if s.lower().startswith(prefix.lower()):
            s = s[len(prefix) :].strip()
            break
    return s


# ---------------------------------------------------------------------------
# Title Generation (up to 3 grounded variations)
# ---------------------------------------------------------------------------

def generate_title_variations(
    context: ContentGenerationInput,
    *,
    max_length: Optional[int] = None,
) -> List[TitleVariation]:
    """
    Generate up to 3 grounded title variations with style labels.
    Returns fewer variations if the source transcript does not support multiple styles.
    """
    limit = max_length or settings.content_max_title_length
    sentences = _split_sentences(context.clip_transcript_text)
    if not sentences:
        return []

    lower_full = context.clip_transcript_text.lower()
    candidates: List[TitleVariation] = []
    seen_lower: set[str] = set()

    def _add(raw_title: str, style: TitleStyle) -> None:
        if len(candidates) >= MAX_TITLE_VARIATIONS:
            return
        t = _truncate_cleanly(raw_title, limit)
        if not t or t.lower() in seen_lower:
            return
        seen_lower.add(t.lower())
        candidates.append(TitleVariation(title=t, style=style))

    # 1. Question style: only if transcript contains a question or question framing
    question_sent = next((s for s in sentences if s.endswith("?")), None)
    if question_sent:
        _add(_clean_subject_phrase(question_sent), TitleStyle.QUESTION)
    elif any(kw in lower_full for kw in ("why ", "how ", "what if ", "did you know")):
        core = _extract_topic_core(sentences[0])
        if core:
            _add(f"Why {core[0].lower() + core[1:] if len(core) > 1 else core}?", TitleStyle.QUESTION)

    # 2. Curiosity style: only if spoken hook or curiosity signal is present
    if context.spoken_hook_text and context.spoken_hook_text.strip():
        _add(_clean_subject_phrase(context.spoken_hook_text), TitleStyle.CURIOSITY)
    elif any(kw in lower_full for kw in ("secret", "trick", "nobody", "surprising", "mistake", "hidden")):
        core = _extract_topic_core(sentences[0])
        if core:
            _add(f"What most people miss: {core}", TitleStyle.CURIOSITY)

    # 3. Educational style: when category or instructional wording supports it
    if context.candidate_category == "educational" or any(
        kw in lower_full for kw in ("step by step", "how it works", "because", "reason", "explain", "lesson")
    ):
        core = _extract_topic_core(sentences[0])
        if core:
            _add(f"Explained: {core}", TitleStyle.EDUCATIONAL)

    # 4. Storytelling style: when category or narrative wording supports it
    if context.candidate_category == "storytelling" or any(
        kw in lower_full for kw in ("years ago", "when i ", "happened", "turned out", "finally")
    ):
        core = _extract_topic_core(sentences[0])
        if core:
            _add(f"The story behind: {core}", TitleStyle.STORYTELLING)

    # 5. Bold statement: grounded declarative sentence from transcript
    declarative = next((s for s in sentences if not s.endswith("?")), sentences[0])
    _add(_clean_subject_phrase(declarative), TitleStyle.BOLD_STATEMENT)

    return candidates[:MAX_TITLE_VARIATIONS]


# ---------------------------------------------------------------------------
# Hook Generation (up to 3: Spoken vs. Editorial strictly separated)
# ---------------------------------------------------------------------------

def generate_hook_variations(
    context: ContentGenerationInput,
    *,
    max_length: Optional[int] = None,
) -> List[HookVariation]:
    """
    Generate up to 3 hook variations, strictly separating:
    - Spoken hooks: exact verbatim transcript excerpts with source timestamps
    - Editorial hooks: clearly labeled AI-generated introductory lines (not spoken)
    """
    limit = max_length or settings.content_max_title_length
    hooks: List[HookVariation] = []
    seen_lower: set[str] = set()

    # A. Spoken hooks from actual transcript segments (exact wording + timestamps)
    for seg in context.clip_segments:
        if len(hooks) >= 2:
            break
        seg_text = " ".join(str(seg.get("text") or "").strip().split())
        s_t = seg.get("start_time")
        e_t = seg.get("end_time")
        if (
            not seg_text
            or not isinstance(s_t, (int, float))
            or not isinstance(e_t, (int, float))
            or not (math.isfinite(s_t) and math.isfinite(e_t))
            or s_t < 0.0
            or e_t <= s_t
        ):
            continue

        # Prefer first complete sentence inside the segment if segment fits or is concise
        first_sent = _split_sentences(seg_text)[0]
        if len(first_sent) <= limit and first_sent in context.clip_transcript_text:
            excerpt = first_sent
        elif len(seg_text) <= limit and seg_text in context.clip_transcript_text:
            excerpt = seg_text
        else:
            continue

        if excerpt.lower() in seen_lower:
            continue
        seen_lower.add(excerpt.lower())
        hooks.append(
            HookVariation(
                text=excerpt,
                hook_type=HookOriginType.SPOKEN,
                is_spoken=True,
                is_ai_generated=False,
                label="Exact transcript excerpt",
                source_start_time=float(s_t),
                source_end_time=float(e_t),
            )
        )

    # B. Editorial hook (clearly labeled AI-generated, never attributed to speaker)
    sentences = _split_sentences(context.clip_transcript_text)
    if sentences and len(hooks) < MAX_HOOK_VARIATIONS:
        core = _extract_topic_core(sentences[0])
        if core:
            editorial_text = _truncate_cleanly(f"A closer look at {core[0].lower() + core[1:] if len(core) > 1 else core}", limit)
            if editorial_text and editorial_text.lower() not in seen_lower:
                seen_lower.add(editorial_text.lower())
                hooks.append(
                    HookVariation(
                        text=editorial_text,
                        hook_type=HookOriginType.EDITORIAL,
                        is_spoken=False,
                        is_ai_generated=True,
                        label="AI-generated editorial hook (not spoken)",
                        source_start_time=None,
                        source_end_time=None,
                    )
                )

    return hooks[:MAX_HOOK_VARIATIONS]


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

def validate_titles_and_hooks(
    titles: Sequence[TitleVariation],
    hooks: Sequence[HookVariation],
    context: ContentGenerationInput,
    *,
    max_length: Optional[int] = None,
) -> ContentValidationResult:
    """
    Validate generated titles and hooks for length, duplicates, spoken-hook
    verbatim grounding, timestamps, and detectable unsupported clickbait claims.

    Limitation: Simple deterministic rules cannot detect every semantic
    unsupported claim.
    """
    limit = max_length or settings.content_max_title_length
    errors: List[str] = []
    warnings: List[str] = []

    if not titles:
        errors.append("No valid title variations could be generated from transcript.")
    if not hooks:
        errors.append("No valid hook variations could be generated from transcript.")

    seen_titles: set[str] = set()
    for tv in titles:
        txt = tv.title.strip()
        if not txt:
            errors.append("Title variation cannot be empty.")
        elif len(txt) > limit:
            errors.append(f"Title exceeds max length ({len(txt)} > {limit}).")
        if txt.lower() in seen_titles:
            errors.append(f"Duplicate title variation detected: '{txt}'.")
        seen_titles.add(txt.lower())
        if _UNSUPPORTED_CLICKBAIT_RE.search(txt) and not _UNSUPPORTED_CLICKBAIT_RE.search(context.clip_transcript_text):
            errors.append(f"Title contains unsupported clickbait claim: '{txt}'.")

    seen_hooks: set[str] = set()
    for hv in hooks:
        txt = hv.text.strip()
        if not txt:
            errors.append("Hook variation cannot be empty.")
        elif len(txt) > limit:
            errors.append(f"Hook exceeds max length ({len(txt)} > {limit}).")
        if txt.lower() in seen_hooks:
            errors.append(f"Duplicate hook variation detected: '{txt}'.")
        seen_hooks.add(txt.lower())

        if hv.hook_type == HookOriginType.SPOKEN:
            if not hv.is_spoken or hv.is_ai_generated:
                errors.append("Spoken hook must have is_spoken=True and is_ai_generated=False.")
            if txt not in context.clip_transcript_text:
                errors.append(f"Spoken hook is not an exact excerpt from clip transcript: '{txt}'.")
            if (
                hv.source_start_time is None
                or hv.source_end_time is None
                or hv.source_start_time < 0.0
                or hv.source_end_time <= hv.source_start_time
            ):
                errors.append(f"Spoken hook has invalid source timestamps: [{hv.source_start_time}, {hv.source_end_time}].")
        else:
            if hv.is_spoken or not hv.is_ai_generated:
                errors.append("Editorial hook must have is_spoken=False and is_ai_generated=True.")
            if _UNSUPPORTED_CLICKBAIT_RE.search(txt) and not _UNSUPPORTED_CLICKBAIT_RE.search(context.clip_transcript_text):
                errors.append(f"Editorial hook contains unsupported claim: '{txt}'.")

    return ContentValidationResult(
        is_valid=len(errors) == 0,
        errors=errors,
        warnings=warnings,
    )


# ---------------------------------------------------------------------------
# Service Entry Point
# ---------------------------------------------------------------------------

def generate_titles_and_hooks_for_clip(
    clip_id: str,
    *,
    target_platform: Optional[Union[TargetPlatform, str]] = None,
    language: Optional[str] = None,
    candidate_category: str = "unknown",
    spoken_hook_text: Optional[str] = None,
    require_candidate: bool = False,
    persist: bool = True,
) -> TitleHookGenerationResult:
    """
    Generate, validate, and optionally persist up to 3 titles and up to 3 hooks
    for an existing rendered clip using saved transcript segments.
    """
    context = prepare_content_generation_input(
        clip_id=clip_id,
        target_platform=target_platform,
        language=language,
        candidate_category=candidate_category,
        spoken_hook_text=spoken_hook_text,
    )
    if require_candidate and not context.candidate_id:
        raise ContentGenerationError(f"Clip '{clip_id}' has no associated candidate_id.")

    titles = generate_title_variations(context)
    hooks = generate_hook_variations(context)
    validation = validate_titles_and_hooks(titles, hooks, context)

    if not validation.is_valid:
        raise ContentValidationError("; ".join(validation.errors))

    primary_title = titles[0]
    primary_hook = hooks[0]

    record: Optional[ClipContentRecord] = None
    if persist:
        draft = GeneratedContentDraft(
            target_platform=context.target_platform,
            language=context.language,
            generation_method=GenerationMethod.DETERMINISTIC_TEMPLATE,
            title=primary_title.title,
            title_style=primary_title.style,
            title_variations=titles,
            hook=primary_hook.text,
            is_hook_spoken=primary_hook.is_spoken,
            hook_type=primary_hook.hook_type,
            hook_source_start=primary_hook.source_start_time,
            hook_source_end=primary_hook.source_end_time,
            hook_variations=hooks,
            caption="",
            description="",
            hashtags=[],
        )
        repo = SQLiteContentRepository()
        record = repo.save_content(context, draft, status=ContentGenerationStatus.COMPLETED)

    return TitleHookGenerationResult(
        clip_id=context.clip_id,
        video_id=context.video_id,
        candidate_id=context.candidate_id,
        titles=titles,
        hooks=hooks,
        validation=validation,
        record=record,
    )
