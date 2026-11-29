"""
Unified One-Click Clipping Jobs & Clip Serving API Routes.
"""

from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile, status
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel

from app.api.routes.videos import YouTubeIngestRequest, ingest_youtube_video, upload_video
from app.core.config import settings
from app.db.database import get_clipping_job, get_render_job_item_by_id
from app.services.storage import build_thumbnail_key, get_storage_backend
from app.services.thumbnail_service import generate_video_thumbnail
from app.services.clipping_orchestrator import (
    ALLOWED_CLIP_COUNTS,
    ClippingConflictError,
    ClippingNotFoundError,
    ClippingQueueFullError,
    ClippingValidationError,
    ClippingWorkerUnavailableError,
    build_clipping_job_status_payload,
    cancel_clipping_job,
    retry_clipping_job,
    submit_clipping_job_for_video,
)

router = APIRouter(tags=["clipping"])


class ClipResultItemResponse(BaseModel):
    item_id: str
    clip_id: Optional[str] = None
    burned_clip_id: Optional[str] = None
    candidate_id: str
    item_index: int
    start_time: float
    end_time: float
    duration_seconds: float
    file_size: Optional[int] = None
    output_filename: Optional[str] = None
    source_filename: str
    subtitles_burned: bool
    status: str
    error_message: Optional[str] = None
    stream_url: Optional[str] = None
    download_url: Optional[str] = None
    thumbnail_url: Optional[str] = None


class ClippingJobResponse(BaseModel):
    job_id: str
    video_id: str
    render_job_id: Optional[str] = None
    status: str
    current_stage: str
    progress_percentage: float
    requested_clip_count: int
    found_clip_count: Optional[int] = None
    completed_clip_count: int = 0
    failed_clip_count: int = 0
    remaining_clip_count: int = 0
    priority_clips_ready: bool = False
    is_background_processing: bool = False
    transcription_progress: Optional[Dict[str, Any]] = None
    incremental_detection: Optional[Dict[str, Any]] = None
    status_message: Optional[str] = None
    error_message: Optional[str] = None
    created_at: str
    started_at: Optional[str] = None
    completed_at: Optional[str] = None
    updated_at: str
    clips: List[ClipResultItemResponse]


class YouTubeClippingJobRequest(BaseModel):
    url: str
    confirm_rights: bool = False
    requested_clip_count: int = 10


@router.post(
    "/api/clipping-jobs",
    response_model=ClippingJobResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Upload a video and start the unified one-click AI clipping pipeline",
)
async def create_clipping_job_endpoint(
    file: UploadFile = File(...),
    requested_clip_count: int = Form(10),
) -> Dict[str, Any]:
    if requested_clip_count not in ALLOWED_CLIP_COUNTS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"requested_clip_count must be one of {sorted(ALLOWED_CLIP_COUNTS)}.",
        )

    upload_result = await upload_video(file)
    video_id = upload_result["video_id"]

    try:
        job_row = submit_clipping_job_for_video(
            video_id=video_id,
            requested_clip_count=requested_clip_count,
        )
    except ClippingValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except ClippingNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except ClippingQueueFullError as exc:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc))
    except ClippingWorkerUnavailableError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))

    return build_clipping_job_status_payload(job_row)


@router.post(
    "/api/clipping-jobs/youtube",
    response_model=ClippingJobResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Ingest a YouTube video by URL and start the unified AI clipping pipeline",
)
async def create_youtube_clipping_job_endpoint(
    payload: YouTubeClippingJobRequest,
) -> Dict[str, Any]:
    if payload.requested_clip_count not in ALLOWED_CLIP_COUNTS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"requested_clip_count must be one of {sorted(ALLOWED_CLIP_COUNTS)}.",
        )

    ingest_result = await ingest_youtube_video(
        YouTubeIngestRequest(url=payload.url, confirm_rights=payload.confirm_rights)
    )
    video_id = ingest_result["video_id"]

    try:
        job_row = submit_clipping_job_for_video(
            video_id=video_id,
            requested_clip_count=payload.requested_clip_count,
        )
    except ClippingValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except ClippingNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except ClippingQueueFullError as exc:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc))
    except ClippingWorkerUnavailableError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))

    return build_clipping_job_status_payload(job_row)


@router.get(
    "/api/clipping-jobs/{job_id}",
    response_model=ClippingJobResponse,
    status_code=status.HTTP_200_OK,
    summary="Get unified clipping job progress and finished clips",
)
def get_clipping_job_endpoint(job_id: str) -> Dict[str, Any]:
    job = get_clipping_job(job_id)
    if not job:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Clipping job '{job_id}' not found.",
        )
    return build_clipping_job_status_payload(job)


@router.post(
    "/api/clipping-jobs/{job_id}/cancel",
    response_model=ClippingJobResponse,
    status_code=status.HTTP_200_OK,
    summary="Cancel a queued or active unified clipping job",
)
def cancel_clipping_job_endpoint(job_id: str) -> Dict[str, Any]:
    try:
        updated = cancel_clipping_job(job_id)
        return build_clipping_job_status_payload(updated)
    except ClippingNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except ClippingConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))


@router.post(
    "/api/clipping-jobs/{job_id}/retry",
    response_model=ClippingJobResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Retry a failed or partially completed unified clipping job",
)
def retry_clipping_job_endpoint(job_id: str) -> Dict[str, Any]:
    try:
        updated = retry_clipping_job(job_id)
        return build_clipping_job_status_payload(updated)
    except ClippingNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except ClippingConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    except ClippingWorkerUnavailableError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))


def _resolve_rendered_clip_file(item_id: str) -> tuple[Path, str]:
    item = get_render_job_item_by_id(item_id)
    if not item or item.get("status") != "completed" or not item.get("final_output_filename"):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Rendered clip not found or not yet completed.",
        )
    fname = Path(str(item["final_output_filename"])).name
    rendered_dir_resolved = settings.rendered_dir.resolve()
    clip_path = (rendered_dir_resolved / fname).resolve()
    if not clip_path.is_relative_to(rendered_dir_resolved) or not clip_path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Rendered clip file is missing from storage.",
        )
    return clip_path, fname


@router.get(
    "/api/clips/{item_id}/stream",
    status_code=status.HTTP_200_OK,
    summary="Stream a finished rendered MP4 clip with HTTP Range support",
)
def stream_rendered_clip(item_id: str, request: Request):
    clip_path, _ = _resolve_rendered_clip_file(item_id)
    file_size = clip_path.stat().st_size
    range_header = request.headers.get("range")

    if not range_header:
        return FileResponse(
            path=clip_path,
            media_type="video/mp4",
            headers={"Accept-Ranges": "bytes"},
        )

    # Parse single byte range: bytes=start-end
    try:
        units, rng = range_header.strip().split("=", 1)
        if units.lower() != "bytes":
            raise ValueError("Unsupported range unit")
        start_str, end_str = rng.split("-", 1)
        start = int(start_str) if start_str else 0
        end = int(end_str) if end_str else file_size - 1
        if start < 0 or end >= file_size or start > end:
            raise ValueError("Range out of bounds")
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_416_RANGE_NOT_SATISFIABLE,
            detail="Invalid byte range.",
            headers={"Content-Range": f"bytes */{file_size}"},
        )

    chunk_len = (end - start) + 1

    def iter_file():
        with open(clip_path, "rb") as f:
            f.seek(start)
            remaining = chunk_len
            while remaining > 0:
                chunk = f.read(min(64 * 1024, remaining))
                if not chunk:
                    break
                remaining -= len(chunk)
                yield chunk

    return StreamingResponse(
        iter_file(),
        status_code=status.HTTP_206_PARTIAL_CONTENT,
        media_type="video/mp4",
        headers={
            "Content-Range": f"bytes {start}-{end}/{file_size}",
            "Accept-Ranges": "bytes",
            "Content-Length": str(chunk_len),
        },
    )


@router.get(
    "/api/clips/{item_id}/download",
    status_code=status.HTTP_200_OK,
    summary="Download a finished rendered MP4 clip",
)
def download_rendered_clip(item_id: str):
    clip_path, fname = _resolve_rendered_clip_file(item_id)
    return FileResponse(
        path=clip_path,
        media_type="video/mp4",
        filename=fname,
    )


@router.get(
    "/api/clips/{item_id}/thumbnail",
    status_code=status.HTTP_200_OK,
    summary="Get the JPEG thumbnail for a finished rendered clip",
)
def get_rendered_clip_thumbnail(item_id: str):
    clip_path, _ = _resolve_rendered_clip_file(item_id)
    storage = get_storage_backend()
    thumb_key = build_thumbnail_key(f"clip_{item_id}.jpg")
    thumb_path = storage.get_local_path(thumb_key)
    if not storage.exists(thumb_key):
        thumb_path.parent.mkdir(parents=True, exist_ok=True)
        item = get_render_job_item_by_id(item_id)
        dur = item.get("final_duration_seconds") if item else None
        ok, err = generate_video_thumbnail(clip_path, dur, thumb_path)
        if not ok or not storage.exists(thumb_key):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=err or "Clip thumbnail unavailable.",
            )
    return FileResponse(
        path=thumb_path,
        media_type="image/jpeg",
    )
