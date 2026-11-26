"""
Platform-Specific Content Formatting Engine for Clippora (Phase 6, Task 6.5).

Formats existing generated content (`ClipContentRecord`) into platform-ready
packages for Instagram Reels, YouTube Shorts, and TikTok using configurable
formatting profiles and strict validation without modifying source content.
"""

import json
import re
import uuid
from typing import List, Optional, Sequence, Union

from app.core.config import settings
from app.db.database import (
    create_platform_package_record,
    get_platform_package_by_id,
    list_platform_packages_by_clip_id,
)
from app.services.content_generation.deterministic_provider import (
    SQLiteContentRepository,
    resolve_target_platform,
)
from app.services.content_generation.models import (
    CaptionStyle,
    ClipContentRecord,
    ContentGenerationError,
    ContentValidationError,
    ContentValidationResult,
    DescriptionStyle,
    HookOriginType,
    PlatformContentPackage,
    PlatformFormattingProfile,
    TargetPlatform,
    TitleStyle,
)

_VALID_TAG_RE = re.compile(r"^#[A-Za-z0-9]+$")


# ---------------------------------------------------------------------------
# Configurable Platform Profiles
# ---------------------------------------------------------------------------

def get_platform_profile(platform: Union[TargetPlatform, str]) -> PlatformFormattingProfile:
    """Return the configurable formatting profile for the requested platform."""
    target = resolve_target_platform(platform)

    if target == TargetPlatform.INSTAGRAM_REELS:
        return PlatformFormattingProfile(
            platform=TargetPlatform.INSTAGRAM_REELS,
            max_title_length=settings.content_max_title_length,
            max_caption_length=settings.platform_instagram_max_caption_length,
            max_description_length=settings.content_max_description_length,
            max_hashtags=settings.platform_instagram_max_hashtags,
            preferred_title_styles=[TitleStyle.CURIOSITY, TitleStyle.STORYTELLING, TitleStyle.EDUCATIONAL],
            preferred_caption_styles=[CaptionStyle.ENGAGING_CONVERSATIONAL, CaptionStyle.STORYTELLING, CaptionStyle.INFORMATIVE_EDUCATIONAL],
            caption_first=True,
        )

    if target == TargetPlatform.YOUTUBE_SHORTS:
        return PlatformFormattingProfile(
            platform=TargetPlatform.YOUTUBE_SHORTS,
            max_title_length=settings.platform_youtube_max_title_length,
            max_caption_length=settings.content_max_caption_length,
            max_description_length=settings.platform_youtube_max_description_length,
            max_hashtags=settings.platform_youtube_max_hashtags,
            preferred_title_styles=[TitleStyle.EDUCATIONAL, TitleStyle.QUESTION, TitleStyle.BOLD_STATEMENT],
            preferred_caption_styles=[CaptionStyle.INFORMATIVE_EDUCATIONAL, CaptionStyle.MINIMAL_DIRECT],
            caption_first=False,
        )

    # TIKTOK
    return PlatformFormattingProfile(
        platform=TargetPlatform.TIKTOK,
        max_title_length=settings.content_max_title_length,
        max_caption_length=settings.platform_tiktok_max_caption_length,
        max_description_length=settings.content_max_description_length,
        max_hashtags=settings.platform_tiktok_max_hashtags,
        preferred_title_styles=[TitleStyle.CURIOSITY, TitleStyle.QUESTION, TitleStyle.BOLD_STATEMENT],
        preferred_caption_styles=[CaptionStyle.ENGAGING_CONVERSATIONAL, CaptionStyle.THOUGHT_PROVOKING, CaptionStyle.MINIMAL_DIRECT],
        caption_first=True,
    )


# ---------------------------------------------------------------------------
# Selection, Normalization & Formatting
# ---------------------------------------------------------------------------

def _normalize_whitespace(text: str) -> str:
    return " ".join((text or "").strip().split())


def _select_best_title(record: ClipContentRecord, profile: PlatformFormattingProfile) -> str:
    if record.title_variations:
        for pref in profile.preferred_title_styles:
            for tv in record.title_variations:
                if tv.style == pref and tv.title.strip():
                    return _normalize_whitespace(tv.title)
        return _normalize_whitespace(record.title_variations[0].title)
    return _normalize_whitespace(record.title or "")


def _select_best_hook(record: ClipContentRecord) -> tuple[str, Optional[HookOriginType]]:
    if record.hook_variations:
        # Prefer spoken excerpt first for authenticity, then editorial
        spoken = next((h for h in record.hook_variations if h.hook_type == HookOriginType.SPOKEN), None)
        chosen = spoken or record.hook_variations[0]
        return _normalize_whitespace(chosen.text), chosen.hook_type
    return _normalize_whitespace(record.hook or ""), record.hook_type


def _select_best_caption(record: ClipContentRecord, profile: PlatformFormattingProfile) -> str:
    if record.caption_variations:
        for pref in profile.preferred_caption_styles:
            for cv in record.caption_variations:
                if cv.style == pref and cv.caption.strip():
                    return _normalize_whitespace(cv.caption)
        return _normalize_whitespace(record.caption_variations[0].caption)
    return _normalize_whitespace(record.caption or "")


def _select_best_description(record: ClipContentRecord, profile: PlatformFormattingProfile) -> str:
    if record.description_variations:
        std = next((d for d in record.description_variations if d.style == DescriptionStyle.STANDARD), None)
        chosen = std or record.description_variations[0]
        return _normalize_whitespace(chosen.description)
    return _normalize_whitespace(record.description or "")


def _clean_and_deduplicate_hashtags(
    hashtags: Sequence[str],
    max_hashtags: int,
) -> tuple[List[str], List[str]]:
    """Validate, deduplicate case-insensitively, and cap hashtags to profile max."""
    cleaned: List[str] = []
    warnings: List[str] = []
    seen_lower: set[str] = set()

    for raw in hashtags:
        tag = (raw or "").strip()
        if not tag:
            continue
        if not _VALID_TAG_RE.match(tag):
            warnings.append(f"Skipped invalid hashtag '{tag}'.")
            continue
        if tag.lower() in seen_lower:
            continue
        seen_lower.add(tag.lower())
        cleaned.append(tag)
        if len(cleaned) >= max_hashtags:
            break

    if len(hashtags) > len(cleaned) and len(cleaned) == max_hashtags:
        warnings.append(f"Hashtags capped at {max_hashtags} for platform profile.")

    return cleaned, warnings


def validate_platform_package(
    package: PlatformContentPackage,
    profile: PlatformFormattingProfile,
) -> ContentValidationResult:
    """Validate required fields, length limits, and hashtag constraints for a platform."""
    errors: List[str] = []
    warnings: List[str] = list(package.validation.warnings if package.validation else [])

    if package.target_platform == TargetPlatform.YOUTUBE_SHORTS:
        if not package.selected_title:
            errors.append("YouTube Shorts package requires a non-empty title.")
        elif len(package.selected_title) > profile.max_title_length:
            errors.append(
                f"Title exceeds YouTube Shorts max length ({len(package.selected_title)} > {profile.max_title_length})."
            )
        if not package.formatted_description:
            errors.append("YouTube Shorts package requires a non-empty description.")
        elif len(package.formatted_description) > profile.max_description_length:
            errors.append(
                f"Description exceeds YouTube Shorts max length ({len(package.formatted_description)} > {profile.max_description_length})."
            )
    else:
        if not package.formatted_caption:
            errors.append(f"{package.target_platform.value} package requires a non-empty caption.")
        elif len(package.formatted_caption) > profile.max_caption_length:
            errors.append(
                f"Caption exceeds {package.target_platform.value} max length ({len(package.formatted_caption)} > {profile.max_caption_length})."
            )

    if len(package.hashtags) > profile.max_hashtags:
        errors.append(
            f"Hashtag count ({len(package.hashtags)}) exceeds {package.target_platform.value} max ({profile.max_hashtags})."
        )

    seen_tags: set[str] = set()
    for tag in package.hashtags:
        if not _VALID_TAG_RE.match(tag):
            errors.append(f"Invalid hashtag format in package: '{tag}'.")
        if tag.lower() in seen_tags:
            errors.append(f"Duplicate hashtag in package: '{tag}'.")
        seen_tags.add(tag.lower())

    if not package.combined_text.strip():
        errors.append("Combined copy-ready text cannot be empty.")

    return ContentValidationResult(
        is_valid=len(errors) == 0,
        errors=errors,
        warnings=warnings,
    )


class PlatformContentFormatter:
    """Reusable formatter converting existing `ClipContentRecord`s into platform packages."""

    def format_record(
        self,
        record: ClipContentRecord,
        platform: Union[TargetPlatform, str],
    ) -> PlatformContentPackage:
        profile = get_platform_profile(platform)

        title = _select_best_title(record, profile)
        hook, hook_type = _select_best_hook(record)
        caption = _select_best_caption(record, profile)
        description = _select_best_description(record, profile)
        tags, tag_warnings = _clean_and_deduplicate_hashtags(record.hashtags, profile.max_hashtags)
        tag_line = " ".join(tags)

        if profile.platform == TargetPlatform.INSTAGRAM_REELS:
            # Caption-first with readable spacing and opening hook if distinct
            blocks: List[str] = []
            if hook and hook.lower() not in caption.lower():
                blocks.append(hook)
            if caption:
                blocks.append(caption)
            if tag_line:
                blocks.append(tag_line)
            combined_text = "\n\n".join(blocks)
        elif profile.platform == TargetPlatform.YOUTUBE_SHORTS:
            blocks = [b for b in (title, description, tag_line) if b]
            combined_text = "\n\n".join(blocks)
        else:
            # TIKTOK: conversational caption + strong opening line + niche tags
            blocks = []
            if hook and hook.lower() not in caption.lower():
                blocks.append(hook)
            if caption:
                blocks.append(caption)
            if tag_line:
                blocks.append(tag_line)
            combined_text = "\n\n".join(blocks)

        pkg = PlatformContentPackage(
            clip_id=record.clip_id,
            video_id=record.video_id,
            source_content_id=record.content_id,
            source_content_version=record.version_number,
            target_platform=profile.platform,
            selected_title=title,
            selected_hook=hook,
            hook_type=hook_type,
            formatted_caption=caption,
            formatted_description=description,
            hashtags=tags,
            combined_text=combined_text,
            validation=ContentValidationResult(is_valid=True, warnings=tag_warnings),
        )
        pkg.validation = validate_platform_package(pkg, profile)
        return pkg


# ---------------------------------------------------------------------------
# Service Entry Point & Persistence
# ---------------------------------------------------------------------------

def format_content_for_platform(
    content_id: str,
    target_platform: Union[TargetPlatform, str],
    *,
    persist: bool = True,
) -> PlatformContentPackage:
    """
    Format an existing `ClipContentRecord` (`content_id`) for a target platform
    without regenerating content or overwriting the source record.
    """
    if not content_id or not str(content_id).strip():
        raise ContentGenerationError("content_id cannot be empty.")

    repo = SQLiteContentRepository()
    record = repo.get_content_by_id(content_id)
    if not record:
        raise ContentGenerationError(f"Generated content '{content_id}' not found.")

    formatter = PlatformContentFormatter()
    package = formatter.format_record(record, target_platform)

    if not package.validation.is_valid:
        raise ContentValidationError("; ".join(package.validation.errors))

    if persist:
        pkg_id = str(uuid.uuid4())
        row = create_platform_package_record(
            package_id=pkg_id,
            video_id=package.video_id,
            clip_id=package.clip_id,
            source_content_id=package.source_content_id,
            source_content_version=package.source_content_version,
            target_platform=package.target_platform.value,
            selected_title=package.selected_title,
            selected_hook=package.selected_hook,
            hook_type=package.hook_type.value if package.hook_type else None,
            formatted_caption=package.formatted_caption,
            formatted_description=package.formatted_description,
            hashtags_json=json.dumps(package.hashtags),
            combined_text=package.combined_text,
            validation_status="valid",
            validation_warnings_json=json.dumps(package.validation.warnings),
        )
        package.package_id = row["id"]
        package.package_version = int(row["package_version"])
        package.created_at = row["created_at"]

    return package


def get_saved_platform_package(package_id: str) -> Optional[PlatformContentPackage]:
    """Retrieve a persisted PlatformContentPackage by ID."""
    row = get_platform_package_by_id(package_id)
    if not row:
        return None
    return _row_to_package(row)


def list_saved_platform_packages(
    clip_id: str,
    target_platform: Optional[Union[TargetPlatform, str]] = None,
) -> List[PlatformContentPackage]:
    """List persisted PlatformContentPackages for a clip."""
    plat_val = resolve_target_platform(target_platform).value if target_platform is not None else None
    return [_row_to_package(r) for r in list_platform_packages_by_clip_id(clip_id, target_platform=plat_val)]


def _row_to_package(row: dict) -> PlatformContentPackage:
    return PlatformContentPackage(
        package_id=row["id"],
        clip_id=row["clip_id"],
        video_id=row["video_id"],
        source_content_id=row["source_content_id"],
        source_content_version=int(row["source_content_version"]),
        package_version=int(row["package_version"]),
        target_platform=TargetPlatform(row["target_platform"]),
        selected_title=row.get("selected_title") or "",
        selected_hook=row.get("selected_hook") or "",
        hook_type=HookOriginType(row["hook_type"]) if row.get("hook_type") else None,
        formatted_caption=row.get("formatted_caption") or "",
        formatted_description=row.get("formatted_description") or "",
        hashtags=json.loads(row.get("hashtags") or "[]"),
        combined_text=row["combined_text"],
        validation=ContentValidationResult(
            is_valid=(row["validation_status"] == "valid"),
            warnings=json.loads(row.get("validation_warnings") or "[]"),
        ),
        created_at=row["created_at"],
    )
