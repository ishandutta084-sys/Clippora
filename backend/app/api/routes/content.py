"""
FastAPI routes for Phase 6.6: Content Generation API.
"""

from typing import List, Optional

from fastapi import APIRouter, HTTPException, Query, status
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from app.services.content_generation.content_orchestrator import (
    BatchContentGenerationResult,
    ContentNotFoundError,
    FullClipContentBundle,
    InvalidVariationSelectionError,
    delete_single_content_version,
    generate_full_content_for_clip,
    get_clip_content_versions,
    get_single_content_bundle,
    update_preferred_content_selection,
)
from app.services.content_generation.models import (
    CaptionStyle,
    ContentClipNotFoundError,
    ContentTranscriptNotFoundError,
    ContentValidationError,
    EmptyContentTranscriptError,
    InvalidPlatformError,
)

router = APIRouter(tags=["content"])


class ContentErrorResponse(BaseModel):
    detail: str


class GenerateContentRequest(BaseModel):
    platforms: Optional[List[str]] = None
    language: str = "en"
    variation_count: int = Field(default=3, ge=1, le=3)
    candidate_category: str = "unknown"
    spoken_hook_text: Optional[str] = None
    caption_styles: Optional[List[CaptionStyle]] = None
    include_short_description: bool = True
    target_hashtag_count: Optional[int] = Field(default=None, ge=1, le=30)


class UpdateContentSelectionRequest(BaseModel):
    title_variation_id: Optional[str] = None
    hook_variation_id: Optional[str] = None
    caption_variation_id: Optional[str] = None
    description_variation_id: Optional[str] = None


class DeleteContentResponse(BaseModel):
    status: str
    content_id: str
    message: str


@router.post(
    "/api/clips/{clip_id}/content/generate",
    response_model=BatchContentGenerationResult,
    status_code=status.HTTP_201_CREATED,
    summary="Generate grounded social media content for a rendered clip",
    responses={
        404: {"model": ContentErrorResponse},
        422: {"model": ContentErrorResponse},
    },
)
async def generate_clip_content_endpoint(
    clip_id: str,
    payload: GenerateContentRequest,
) -> BatchContentGenerationResult:
    try:
        return await run_in_threadpool(
            generate_full_content_for_clip,
            clip_id,
            platforms=payload.platforms,
            language=payload.language,
            variation_count=payload.variation_count,
            candidate_category=payload.candidate_category,
            spoken_hook_text=payload.spoken_hook_text,
            caption_styles=payload.caption_styles,
            include_short_description=payload.include_short_description,
            target_hashtag_count=payload.target_hashtag_count,
        )
    except (ContentClipNotFoundError, ContentTranscriptNotFoundError) as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except (
        EmptyContentTranscriptError,
        InvalidPlatformError,
        ContentValidationError,
    ) as exc:
        raise HTTPException(
            status_code=getattr(status, "HTTP_422_UNPROCESSABLE_CONTENT", 422),
            detail=str(exc),
        )


@router.get(
    "/api/clips/{clip_id}/content",
    response_model=List[FullClipContentBundle],
    status_code=status.HTTP_200_OK,
    summary="List saved content versions for a rendered clip",
    responses={
        404: {"model": ContentErrorResponse},
        422: {"model": ContentErrorResponse},
    },
)
def list_clip_content_endpoint(
    clip_id: str,
    platform: Optional[str] = Query(default=None),
    version: Optional[int] = Query(default=None, ge=1),
) -> List[FullClipContentBundle]:
    try:
        return get_clip_content_versions(clip_id, platform=platform, version=version)
    except ContentClipNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except InvalidPlatformError as exc:
        raise HTTPException(
            status_code=getattr(status, "HTTP_422_UNPROCESSABLE_CONTENT", 422),
            detail=str(exc),
        )


@router.get(
    "/api/content/{content_id}",
    response_model=FullClipContentBundle,
    status_code=status.HTTP_200_OK,
    summary="Retrieve a single content record with variations and platform packages",
    responses={404: {"model": ContentErrorResponse}},
)
def get_content_endpoint(content_id: str) -> FullClipContentBundle:
    try:
        return get_single_content_bundle(content_id)
    except ContentNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))


@router.patch(
    "/api/content/{content_id}/selection",
    response_model=FullClipContentBundle,
    status_code=status.HTTP_200_OK,
    summary="Update preferred title, hook, caption, or description from existing variations",
    responses={
        404: {"model": ContentErrorResponse},
        422: {"model": ContentErrorResponse},
    },
)
async def update_content_selection_endpoint(
    content_id: str,
    payload: UpdateContentSelectionRequest,
) -> FullClipContentBundle:
    try:
        return await run_in_threadpool(
            update_preferred_content_selection,
            content_id,
            title_variation_id=payload.title_variation_id,
            hook_variation_id=payload.hook_variation_id,
            caption_variation_id=payload.caption_variation_id,
            description_variation_id=payload.description_variation_id,
        )
    except ContentNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except InvalidVariationSelectionError as exc:
        raise HTTPException(
            status_code=getattr(status, "HTTP_422_UNPROCESSABLE_CONTENT", 422),
            detail=str(exc),
        )


@router.delete(
    "/api/content/{content_id}",
    response_model=DeleteContentResponse,
    status_code=status.HTTP_200_OK,
    summary="Delete a single content version without affecting clips, videos, or transcripts",
    responses={404: {"model": ContentErrorResponse}},
)
def delete_content_endpoint(content_id: str) -> DeleteContentResponse:
    try:
        delete_single_content_version(content_id)
        return DeleteContentResponse(
            status="deleted",
            content_id=content_id,
            message="Content version deleted successfully.",
        )
    except ContentNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
