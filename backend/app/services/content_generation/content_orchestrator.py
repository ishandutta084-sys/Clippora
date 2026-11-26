"""
Content Generation Orchestration Service for Clippora (Phase 6, Task 6.6).

Coordinates Tasks 6.1–6.5 (context preparation, titles & hooks, captions &
descriptions, hashtags, and platform formatting) with multi-record rollback on
failure, preferred variation selection updates, retrieval, and safe deletion.
"""

import logging
import re
from typing import Any, Dict, List, Optional, Sequence, Union

from pydantic import BaseModel, Field

from app.core.config import settings
from app.db.database import (
    delete_clip_content_by_id,
    get_clip_by_id,
    list_platform_packages_by_content_id,
    update_clip_content_selection,
)
from app.services.content_generation.caption_description_service import (
    generate_caption_variations,
    generate_description_variations,
    validate_captions_and_descriptions,
)
from app.services.content_generation.deterministic_provider import (
    SQLiteContentRepository,
    _row_to_record,
    prepare_content_generation_input,
    resolve_target_platform,
)
from app.services.content_generation.hashtag_service import (
    DeterministicHashtagGenerator,
    validate_hashtags,
)
from app.services.content_generation.models import (
    CaptionStyle,
    ClipContentRecord,
    ContentClipNotFoundError,
    ContentGenerationError,
    ContentGenerationStatus,
    ContentValidationError,
    GeneratedContentDraft,
    GenerationMethod,
    PlatformContentPackage,
    TargetPlatform,
)
from app.services.content_generation.platform_formatter import (
    _row_to_package,
    format_content_for_platform,
)
from app.services.content_generation.title_hook_service import (
    generate_hook_variations,
    generate_title_variations,
    validate_titles_and_hooks,
)

logger = logging.getLogger(__name__)

_LANG_RE = re.compile(r"^[a-zA-Z]{2,5}(?:-[a-zA-Z0-9]{2,4})?$")


class ContentNotFoundError(ContentGenerationError):
    """Raised when a requested content_id does not exist."""
    pass


class InvalidVariationSelectionError(ContentGenerationError):
    """Raised when a selected variation_id does not belong to the content record."""
    pass


class FullClipContentBundle(BaseModel):
    """A persisted ClipContentRecord paired with its formatted platform packages."""

    content: ClipContentRecord
    packages: List[PlatformContentPackage] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)


class BatchContentGenerationResult(BaseModel):
    """Result of generating content and platform packages for a clip."""

    clip_id: str
    video_id: str
    results: List[FullClipContentBundle]


def _validate_language(language: Optional[str]) -> str:
    lang = (language or settings.content_default_language).strip()
    if not _LANG_RE.match(lang):
        raise ContentValidationError(
            f"Invalid language code '{language}'. Expected ISO code such as 'en' or 'en-US'."
        )
    return lang.lower()


def generate_full_content_for_clip(
    clip_id: str,
    *,
    platforms: Optional[Sequence[Union[TargetPlatform, str]]] = None,
    language: Optional[str] = None,
    variation_count: int = 3,
    candidate_category: str = "unknown",
    spoken_hook_text: Optional[str] = None,
    caption_styles: Optional[Sequence[CaptionStyle]] = None,
    include_short_description: bool = True,
    target_hashtag_count: Optional[int] = None,
) -> BatchContentGenerationResult:
    """
    Execute the complete Phase 6.1–6.5 generation pipeline for a rendered clip
    across one or more target platforms, rolling back created records if any
    platform fails.
    """
    if variation_count < 1 or variation_count > 3:
        raise ContentValidationError("variation_count must be between 1 and 3.")

    resolved_lang = _validate_language(language)

    raw_platforms = list(platforms) if platforms is not None else list(settings.content_supported_platforms)
    if not raw_platforms:
        raise ContentValidationError("At least one target platform must be specified.")

    resolved_platforms: List[TargetPlatform] = []
    seen_plats: set[TargetPlatform] = set()
    for p in raw_platforms:
        tp = resolve_target_platform(p)
        if tp not in seen_plats:
            seen_plats.add(tp)
            resolved_platforms.append(tp)

    repo = SQLiteContentRepository()
    created_content_ids: List[str] = []
    bundles: List[FullClipContentBundle] = []

    try:
        for tp in resolved_platforms:
            context = prepare_content_generation_input(
                clip_id=clip_id,
                target_platform=tp,
                language=resolved_lang,
                candidate_category=candidate_category,
                spoken_hook_text=spoken_hook_text,
            )

            titles = generate_title_variations(context)[:variation_count]
            hooks = generate_hook_variations(context)[:variation_count]
            th_val = validate_titles_and_hooks(titles, hooks, context)
            if not th_val.is_valid:
                raise ContentValidationError("; ".join(th_val.errors))

            captions = generate_caption_variations(
                context,
                styles=caption_styles,
                avoid_title=titles[0].title,
            )[:variation_count]
            descriptions = generate_description_variations(
                context,
                include_short=include_short_description,
            )
            cd_val = validate_captions_and_descriptions(captions, descriptions, context)
            if not cd_val.is_valid:
                raise ContentValidationError("; ".join(cd_val.errors))

            ht_gen = DeterministicHashtagGenerator()
            ht_items = ht_gen.generate_grouped(
                context,
                supporting_title=titles[0].title,
                supporting_description=descriptions[0].description,
                target_count=target_hashtag_count,
            )
            ht_val = validate_hashtags(ht_items)
            if not ht_val.is_valid:
                raise ContentValidationError("; ".join(ht_val.errors))

            warnings = list(th_val.warnings) + list(cd_val.warnings) + list(ht_val.warnings)

            draft = GeneratedContentDraft(
                target_platform=tp,
                language=resolved_lang,
                generation_method=GenerationMethod.DETERMINISTIC_TEMPLATE,
                title=titles[0].title,
                title_style=titles[0].style,
                title_variations=titles,
                hook=hooks[0].text,
                is_hook_spoken=hooks[0].is_spoken,
                hook_type=hooks[0].hook_type,
                hook_source_start=hooks[0].source_start_time,
                hook_source_end=hooks[0].source_end_time,
                hook_variations=hooks,
                caption=captions[0].caption,
                caption_style=captions[0].style,
                caption_variations=captions,
                description=descriptions[0].description,
                description_style=descriptions[0].style,
                description_variations=descriptions,
                hashtags=[it.tag for it in ht_items],
                hashtag_items=ht_items,
            )
            record = repo.save_content(context, draft, status=ContentGenerationStatus.COMPLETED)
            created_content_ids.append(record.content_id)

            package = format_content_for_platform(record.content_id, tp, persist=True)
            warnings.extend(package.validation.warnings)

            bundles.append(
                FullClipContentBundle(
                    content=record,
                    packages=[package],
                    warnings=warnings,
                )
            )
    except Exception:
        # Roll back any content records created in this failed generation call
        for cid_to_del in created_content_ids:
            delete_clip_content_by_id(cid_to_del)
        raise

    return BatchContentGenerationResult(
        clip_id=clip_id,
        video_id=bundles[0].content.video_id,
        results=bundles,
    )


def get_clip_content_versions(
    clip_id: str,
    *,
    platform: Optional[Union[TargetPlatform, str]] = None,
    version: Optional[int] = None,
) -> List[FullClipContentBundle]:
    """List saved content versions (with platform packages) for a rendered clip."""
    clip = get_clip_by_id(clip_id)
    if not clip:
        raise ContentClipNotFoundError(f"Rendered clip '{clip_id}' not found.")

    tp = resolve_target_platform(platform) if platform is not None else None
    repo = SQLiteContentRepository()
    records = repo.list_content_by_clip_id(clip_id, target_platform=tp)
    if version is not None:
        records = [r for r in records if r.version_number == version]

    bundles: List[FullClipContentBundle] = []
    for rec in records:
        pkgs = [_row_to_package(r) for r in list_platform_packages_by_content_id(rec.content_id)]
        bundles.append(FullClipContentBundle(content=rec, packages=pkgs))
    return bundles


def get_single_content_bundle(content_id: str) -> FullClipContentBundle:
    """Retrieve one ClipContentRecord and its platform packages by content_id."""
    repo = SQLiteContentRepository()
    rec = repo.get_content_by_id(content_id)
    if not rec:
        raise ContentNotFoundError(f"Content record '{content_id}' not found.")
    pkgs = [_row_to_package(r) for r in list_platform_packages_by_content_id(content_id)]
    return FullClipContentBundle(content=rec, packages=pkgs)


def update_preferred_content_selection(
    content_id: str,
    *,
    title_variation_id: Optional[str] = None,
    hook_variation_id: Optional[str] = None,
    caption_variation_id: Optional[str] = None,
    description_variation_id: Optional[str] = None,
) -> FullClipContentBundle:
    """
    Update the preferred title, hook, caption, and/or description from existing
    variations belonging to `content_id`, and re-format the platform package.
    """
    repo = SQLiteContentRepository()
    rec = repo.get_content_by_id(content_id)
    if not rec:
        raise ContentNotFoundError(f"Content record '{content_id}' not found.")

    if not any((title_variation_id, hook_variation_id, caption_variation_id, description_variation_id)):
        raise InvalidVariationSelectionError("At least one variation ID must be provided.")

    update_kwargs: Dict[str, Any] = {}

    if title_variation_id is not None:
        match_t = next((t for t in rec.title_variations if t.variation_id == title_variation_id), None)
        if not match_t:
            raise InvalidVariationSelectionError(
                f"title_variation_id '{title_variation_id}' does not belong to content '{content_id}'."
            )
        update_kwargs["title"] = match_t.title
        update_kwargs["title_style"] = match_t.style.value

    if hook_variation_id is not None:
        match_h = next((h for h in rec.hook_variations if h.variation_id == hook_variation_id), None)
        if not match_h:
            raise InvalidVariationSelectionError(
                f"hook_variation_id '{hook_variation_id}' does not belong to content '{content_id}'."
            )
        update_kwargs["hook"] = match_h.text
        update_kwargs["is_hook_spoken"] = match_h.is_spoken
        update_kwargs["hook_type"] = match_h.hook_type.value
        update_kwargs["hook_source_start"] = match_h.source_start_time
        update_kwargs["hook_source_end"] = match_h.source_end_time

    if caption_variation_id is not None:
        match_c = next((c for c in rec.caption_variations if c.variation_id == caption_variation_id), None)
        if not match_c:
            raise InvalidVariationSelectionError(
                f"caption_variation_id '{caption_variation_id}' does not belong to content '{content_id}'."
            )
        update_kwargs["caption"] = match_c.caption
        update_kwargs["caption_style"] = match_c.style.value

    if description_variation_id is not None:
        match_d = next((d for d in rec.description_variations if d.variation_id == description_variation_id), None)
        if not match_d:
            raise InvalidVariationSelectionError(
                f"description_variation_id '{description_variation_id}' does not belong to content '{content_id}'."
            )
        update_kwargs["description"] = match_d.description
        update_kwargs["description_style"] = match_d.style.value

    updated_row = update_clip_content_selection(content_id, **update_kwargs)
    if not updated_row:
        raise ContentNotFoundError(f"Content record '{content_id}' not found.")

    updated_rec = _row_to_record(updated_row)

    # Re-format platform package using existing formatter so packages stay consistent
    # (clear variations temporarily in formatter view? No, formatter prefers primary if we pass a view,
    #  or even cleaner: pass a copy with variations ordered so selected is first!)
    selected_view = updated_rec.model_copy(deep=True)
    if title_variation_id is not None:
        selected_view.title_variations = [
            t for t in selected_view.title_variations if t.variation_id == title_variation_id
        ]
    if hook_variation_id is not None:
        selected_view.hook_variations = [
            h for h in selected_view.hook_variations if h.variation_id == hook_variation_id
        ]
    if caption_variation_id is not None:
        selected_view.caption_variations = [
            c for c in selected_view.caption_variations if c.variation_id == caption_variation_id
        ]
    if description_variation_id is not None:
        selected_view.description_variations = [
            d for d in selected_view.description_variations if d.variation_id == description_variation_id
        ]

    from app.services.content_generation.platform_formatter import PlatformContentFormatter
    from app.db.database import create_platform_package_record
    import json, uuid

    new_pkg = PlatformContentFormatter().format_record(selected_view, updated_rec.target_platform)
    pkg_row = create_platform_package_record(
        package_id=str(uuid.uuid4()),
        video_id=new_pkg.video_id,
        clip_id=new_pkg.clip_id,
        source_content_id=updated_rec.content_id,
        source_content_version=updated_rec.version_number,
        target_platform=new_pkg.target_platform.value,
        selected_title=new_pkg.selected_title,
        selected_hook=new_pkg.selected_hook,
        hook_type=new_pkg.hook_type.value if new_pkg.hook_type else None,
        formatted_caption=new_pkg.formatted_caption,
        formatted_description=new_pkg.formatted_description,
        hashtags_json=json.dumps(new_pkg.hashtags),
        combined_text=new_pkg.combined_text,
        validation_status="valid" if new_pkg.validation.is_valid else "invalid",
        validation_warnings_json=json.dumps(new_pkg.validation.warnings),
    )

    all_pkgs = [_row_to_package(r) for r in list_platform_packages_by_content_id(content_id)]
    return FullClipContentBundle(content=updated_rec, packages=all_pkgs)


def delete_single_content_version(content_id: str) -> bool:
    """Delete one content version without deleting the clip, video, or transcript."""
    deleted = delete_clip_content_by_id(content_id)
    if not deleted:
        raise ContentNotFoundError(f"Content record '{content_id}' not found.")
    return True
