import math
import uuid
from pathlib import Path
from threading import Event
from typing import Callable, Dict, Any, Optional, List
from fastapi import APIRouter, UploadFile, File, HTTPException, Query, status
from fastapi.responses import FileResponse
from pydantic import BaseModel
from app.core.config import settings
from app.db.database import (
    insert_video,
    update_video_metadata,
    update_video_thumbnail,
    get_video_by_id,
    list_videos,
    delete_video_by_id,
    get_storage_db_stats,
    create_youtube_ingestion_job,
    get_youtube_ingestion_job,
    retry_youtube_ingestion_job,
    request_youtube_ingestion_cancellation,
    update_youtube_ingestion_job,
)
from app.services.storage import (
    InvalidStorageKeyError,
    build_thumbnail_key,
    build_video_key,
    get_storage_backend,
)
from app.services.video_metadata import extract_video_metadata
from app.services.thumbnail_service import generate_video_thumbnail
from app.services.youtube_service import validate_youtube_url
from app.services.youtube_ingestion_service import perform_youtube_ingestion

router = APIRouter(prefix="/api/videos", tags=["videos"])

# 64 KB streaming buffer
CHUNK_SIZE = 64 * 1024

VALID_STATUSES = {"UPLOADED", "PROCESSING", "READY", "FAILED"}
VALID_METADATA_STATUSES = {"PENDING", "COMPLETED", "FAILED"}
VALID_THUMBNAIL_STATUSES = {"PENDING", "COMPLETED", "FAILED"}


def format_bytes(bytes_count: int) -> str:
    """Format byte integers into human-readable strings."""
    if bytes_count < 1024:
        return f"{bytes_count} B"
    elif bytes_count < 1024 * 1024:
        return f"{bytes_count / 1024:.1f} KB"
    elif bytes_count < 1024 * 1024 * 1024:
        return f"{bytes_count / (1024 * 1024):.1f} MB"
    else:
        return f"{bytes_count / (1024 * 1024 * 1024):.2f} GB"


class VideoMetadata(BaseModel):
    duration_seconds: Optional[float] = None
    width: Optional[int] = None
    height: Optional[int] = None
    frame_rate: Optional[float] = None
    video_codec: Optional[str] = None
    pixel_format: Optional[str] = None
    bitrate: Optional[int] = None
    audio_codec: Optional[str] = None
    audio_sample_rate: Optional[int] = None
    audio_channels: Optional[int] = None
    format_name: Optional[str] = None


class VideoUploadResponse(BaseModel):
    status: str
    video_id: str
    original_filename: str
    file_size: int
    mime_type: str
    processing_status: str
    metadata_status: str
    metadata: Optional[VideoMetadata] = None
    metadata_error: Optional[str] = None
    thumbnail_status: str
    thumbnail_url: Optional[str] = None
    thumbnail_error: Optional[str] = None


class YouTubeIngestRequest(BaseModel):
    url: str
    confirm_rights: bool = False
    requested_clip_count: Optional[int] = None


class YouTubeIngestResponse(BaseModel):
    status: str
    video_id: str
    original_title: str
    original_filename: str
    downloaded_filename: str
    file_size: int
    duration: Optional[float] = None
    mime_type: str
    processing_status: str
    metadata_status: str
    metadata: Optional[VideoMetadata] = None
    metadata_error: Optional[str] = None
    thumbnail_status: str
    thumbnail_url: Optional[str] = None
    thumbnail_error: Optional[str] = None


class YouTubeIngestionJobResponse(BaseModel):
    job_id: str
    status: str
    status_message: Optional[str] = None
    downloaded_bytes: Optional[int] = None
    total_bytes: Optional[int] = None
    progress_percentage: Optional[float] = None
    error_message: Optional[str] = None
    video_id: Optional[str] = None
    clipping_job_id: Optional[str] = None
    requested_clip_count: Optional[int] = None
    created_at: str
    updated_at: str


async def ingest_youtube_video(
    payload: YouTubeIngestRequest,
    *,
    video_id: Optional[str] = None,
    progress_callback: Optional[Callable[[int, int], None]] = None,
    cancel_event: Optional[Event] = None,
) -> Dict[str, Any]:
    if not payload.confirm_rights:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You must confirm that you have the necessary rights or permission to process this video content.",
        )
    try:
        canonical_url, _ = validate_youtube_url(payload.url)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    return perform_youtube_ingestion(
        canonical_url=canonical_url,
        video_id=video_id or str(uuid.uuid4()),
        progress_callback=progress_callback,
        cancel_event=cancel_event,
    )


class VideoDetailsResponse(BaseModel):
    video_id: str
    original_filename: str
    file_size: int
    mime_type: str
    upload_status: str
    created_at: str
    metadata_status: str
    metadata: Optional[VideoMetadata] = None
    metadata_error: Optional[str] = None
    thumbnail_status: str
    thumbnail_url: Optional[str] = None
    thumbnail_error: Optional[str] = None


class VideoListItem(BaseModel):
    video_id: str
    original_filename: str
    file_size: int
    mime_type: str
    upload_status: str
    created_at: str
    duration_seconds: Optional[float] = None
    width: Optional[int] = None
    height: Optional[int] = None
    frame_rate: Optional[float] = None
    video_codec: Optional[str] = None
    audio_codec: Optional[str] = None
    metadata_status: str
    thumbnail_status: str
    thumbnail_url: Optional[str] = None


class VideoListResponse(BaseModel):
    items: List[VideoListItem]
    total_count: int
    page: int
    limit: int
    total_pages: int


class StorageSummaryResponse(BaseModel):
    total_videos_db: int
    total_video_files: int
    total_thumbnail_files: int
    total_video_bytes: int
    total_thumbnail_bytes: int
    total_storage_bytes: int
    human_readable_total: str
    human_readable_video: str
    human_readable_thumbnail: str


class VideoDeleteResponse(BaseModel):
    status: str
    message: str
    video_id: str
    deleted_video_file: bool
    deleted_thumbnail_file: bool


def is_valid_mp4_signature(header: bytes) -> bool:
    """Validate ISO Base Media File Format (ISOBMFF) MP4 container header."""
    if len(header) < 12:
        return False
    return header[4:8] == b"ftyp"


# =========================================================================
# 1. UPLOAD ENDPOINT
# =========================================================================

@router.post(
    "/upload",
    response_model=VideoUploadResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload an MP4 video",
    description="Accepts an MP4 video, validates format & container signature, streams to local storage, extracts technical metadata, and generates a thumbnail.",
)
async def upload_video(file: UploadFile = File(...)) -> Dict[str, Any]:
    if not file.filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No filename provided in upload payload.",
        )

    ext = Path(file.filename).suffix.lower()
    if ext not in settings.allowed_extensions:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file extension '{ext}'. Only MP4 videos (.mp4) are allowed.",
        )

    content_type = file.content_type or ""
    allowed_mimes = ["video/mp4", "application/mp4"]
    if content_type.lower() not in allowed_mimes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid MIME type '{content_type}'. Must be 'video/mp4'.",
        )

    video_id = str(uuid.uuid4())
    stored_filename = f"{video_id}.mp4"
    storage = get_storage_backend()
    target_path = storage.get_local_path(build_video_key(stored_filename))
    target_path.parent.mkdir(parents=True, exist_ok=True)

    total_bytes = 0
    first_chunk = True

    try:
        with open(target_path, "wb") as out_file:
            while chunk := await file.read(CHUNK_SIZE):
                if first_chunk:
                    if len(chunk) == 0:
                        raise HTTPException(
                            status_code=status.HTTP_400_BAD_REQUEST,
                            detail="Uploaded file is empty (0 bytes).",
                        )

                    if not is_valid_mp4_signature(chunk):
                        raise HTTPException(
                            status_code=status.HTTP_400_BAD_REQUEST,
                            detail="Invalid MP4 file: file signature does not match an MP4 container (missing 'ftyp' box).",
                        )

                    first_chunk = False

                total_bytes += len(chunk)

                if total_bytes > settings.max_upload_size_bytes:
                    status_code = getattr(
                        status, "HTTP_413_CONTENT_TOO_LARGE", status.HTTP_413_REQUEST_ENTITY_TOO_LARGE
                    )
                    raise HTTPException(
                        status_code=status_code,
                        detail=(
                            f"File size exceeds maximum allowed upload size of "
                            f"{settings.max_upload_size_mb} MB."
                        ),
                    )

                out_file.write(chunk)

        if total_bytes == 0:
            target_path.unlink(missing_ok=True)
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Uploaded file is empty (0 bytes).",
            )

    except HTTPException:
        target_path.unlink(missing_ok=True)
        raise
    except Exception as e:
        target_path.unlink(missing_ok=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"An error occurred while saving the video file: {str(e)}",
        )

    # Insert baseline record
    try:
        insert_video(
            video_id=video_id,
            original_filename=file.filename,
            stored_filename=stored_filename,
            file_size=total_bytes,
            mime_type=content_type,
            status="UPLOADED",
            metadata_status="PENDING",
            thumbnail_status="PENDING",
        )
    except Exception as e:
        target_path.unlink(missing_ok=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to record video metadata in database: {str(e)}",
        )

    # Extract metadata
    metadata_status_val = "PENDING"
    extracted_metadata = None
    metadata_error = None

    try:
        success, meta_dict, err_msg = extract_video_metadata(
            target_path, timeout=settings.ffprobe_timeout_seconds
        )
        if success and meta_dict:
            metadata_status_val = "COMPLETED"
            extracted_metadata = meta_dict
            update_video_metadata(
                video_id=video_id,
                metadata_status=metadata_status_val,
                metadata=meta_dict,
            )
        else:
            metadata_status_val = "FAILED"
            metadata_error = err_msg or "Unknown error during metadata extraction."
            update_video_metadata(
                video_id=video_id,
                metadata_status=metadata_status_val,
                error=metadata_error,
            )
    except Exception as e:
        metadata_status_val = "FAILED"
        metadata_error = f"Metadata extraction failed: {str(e)}"
        update_video_metadata(
            video_id=video_id,
            metadata_status=metadata_status_val,
            error=metadata_error,
        )

    # Generate thumbnail
    thumbnail_status_val = "PENDING"
    thumbnail_url_val = None
    thumbnail_error_val = None
    thumbnail_filename = f"{video_id}.jpg"
    dest_thumbnail_path = storage.get_local_path(build_thumbnail_key(thumbnail_filename))
    dest_thumbnail_path.parent.mkdir(parents=True, exist_ok=True)

    try:
        duration = extracted_metadata.get("duration_seconds") if extracted_metadata else None
        thumb_ok, thumb_err = generate_video_thumbnail(
            video_path=target_path,
            duration=duration,
            dest_path=dest_thumbnail_path,
            timeout=settings.ffmpeg_timeout_seconds,
        )
        if thumb_ok:
            thumbnail_status_val = "COMPLETED"
            thumbnail_url_val = f"/api/videos/{video_id}/thumbnail"
            update_video_thumbnail(
                video_id=video_id,
                thumbnail_status=thumbnail_status_val,
                thumbnail_filename=thumbnail_filename,
            )
        else:
            thumbnail_status_val = "FAILED"
            thumbnail_error_val = thumb_err or "Thumbnail extraction failed."
            update_video_thumbnail(
                video_id=video_id,
                thumbnail_status=thumbnail_status_val,
                error=thumbnail_error_val,
            )
    except Exception as e:
        thumbnail_status_val = "FAILED"
        thumbnail_error_val = f"Thumbnail generation error: {str(e)}"
        update_video_thumbnail(
            video_id=video_id,
            thumbnail_status=thumbnail_status_val,
            error=thumbnail_error_val,
        )

    return {
        "status": "SUCCESS",
        "video_id": video_id,
        "original_filename": file.filename,
        "file_size": total_bytes,
        "mime_type": content_type,
        "processing_status": "UPLOADED",
        "metadata_status": metadata_status_val,
        "metadata": extracted_metadata,
        "metadata_error": metadata_error,
        "thumbnail_status": thumbnail_status_val,
        "thumbnail_url": thumbnail_url_val,
        "thumbnail_error": thumbnail_error_val,
    }


# =========================================================================
# 1b. YOUTUBE INGESTION ENDPOINT
# =========================================================================

@router.post(
    "/youtube",
    response_model=YouTubeIngestionJobResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Queue YouTube video ingestion",
)
def submit_youtube_ingestion_job(
    payload: YouTubeIngestRequest,
) -> Dict[str, Any]:
    if not payload.confirm_rights:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You must confirm that you have the necessary rights or permission to process this video content.",
        )
    if payload.requested_clip_count is not None and payload.requested_clip_count not in {
        10,
        30,
        50,
        100,
    }:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="requested_clip_count must be one of [10, 30, 50, 100].",
        )

    try:
        canonical_url, _ = validate_youtube_url(payload.url)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        )

    try:
        job, _ = create_youtube_ingestion_job(
            job_id=str(uuid.uuid4()),
            canonical_url=canonical_url,
            video_id=str(uuid.uuid4()),
            requested_clip_count=payload.requested_clip_count,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))

    if job["status"] in ("queued", "ingested"):
        from app.services.workers import (
            WorkerQueueFullError,
            WorkerUnavailableError,
            get_worker_dispatcher,
        )

        try:
            get_worker_dispatcher().dispatch_youtube_ingestion_job(job["id"])
        except WorkerQueueFullError:
            pass
        except WorkerUnavailableError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=str(exc),
            )

    return build_youtube_ingestion_job_payload(job)


def build_youtube_ingestion_job_payload(
    job: Dict[str, Any],
) -> Dict[str, Any]:
    downloaded = job.get("downloaded_bytes")
    total = job.get("total_bytes")
    percentage = (
        round((downloaded / total) * 100, 1)
        if downloaded is not None and total and total > 0
        else None
    )
    is_ingested = job["status"] == "ingested"
    return {
        "job_id": job["id"],
        "status": job["status"].upper(),
        "status_message": job.get("status_message"),
        "downloaded_bytes": downloaded,
        "total_bytes": total,
        "progress_percentage": percentage,
        "error_message": job.get("error_message"),
        "video_id": job["video_id"] if is_ingested else None,
        "clipping_job_id": job.get("clipping_job_id"),
        "requested_clip_count": job.get("requested_clip_count"),
        "created_at": str(job["created_at"]),
        "updated_at": str(job["updated_at"]),
    }


@router.get(
    "/youtube/jobs/{job_id}",
    response_model=YouTubeIngestionJobResponse,
    status_code=status.HTTP_200_OK,
)
def get_youtube_ingestion_job_endpoint(job_id: str) -> Dict[str, Any]:
    job = get_youtube_ingestion_job(job_id)
    if not job:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"YouTube ingestion job '{job_id}' not found.",
        )
    return build_youtube_ingestion_job_payload(job)


@router.post(
    "/youtube/jobs/{job_id}/retry",
    response_model=YouTubeIngestionJobResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def retry_youtube_ingestion_job_endpoint(job_id: str) -> Dict[str, Any]:
    job = get_youtube_ingestion_job(job_id)
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ingestion job not found.")
    if job["status"] == "ingested" and job["auto_start_clipping"] and not job["clipping_job_id"]:
        job = update_youtube_ingestion_job(
            job_id,
            status_message="Starting clipping.",
            clear_error=True,
        )
    else:
        job = retry_youtube_ingestion_job(job_id)
    if not job:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only failed or cancelled ingestion jobs can be retried.",
        )
    from app.services.workers import (
        WorkerQueueFullError,
        WorkerUnavailableError,
        get_worker_dispatcher,
    )

    try:
        get_worker_dispatcher().dispatch_youtube_ingestion_job(job_id)
    except WorkerQueueFullError:
        pass
    except WorkerUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        )
    return build_youtube_ingestion_job_payload(job)


@router.post(
    "/youtube/jobs/{job_id}/cancel",
    response_model=YouTubeIngestionJobResponse,
    status_code=status.HTTP_200_OK,
)
def cancel_youtube_ingestion_job_endpoint(job_id: str) -> Dict[str, Any]:
    job = request_youtube_ingestion_cancellation(job_id)
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ingestion job not found.")
    if job["status"] == "downloading":
        from app.services.workers import get_worker_dispatcher

        get_worker_dispatcher().cancel_job("youtube_ingestion", job_id)
    return build_youtube_ingestion_job_payload(job)


# =========================================================================
# 2. STORAGE SUMMARY ENDPOINT (Registered before /{video_id} to prevent path shadowing)
# =========================================================================

@router.get(
    "/storage/summary",
    response_model=StorageSummaryResponse,
    status_code=status.HTTP_200_OK,
    summary="Get storage usage summary",
    description="Returns aggregate file counts, disk byte usage, and human-readable capacity metrics.",
)
def get_storage_summary() -> Dict[str, Any]:
    db_stats = get_storage_db_stats()
    total_videos_db = db_stats.get("total_count", 0)

    video_files_count = 0
    video_files_bytes = 0
    if settings.videos_dir.exists():
        for f in settings.videos_dir.iterdir():
            if f.is_file():
                video_files_count += 1
                video_files_bytes += f.stat().st_size

    thumb_files_count = 0
    thumb_files_bytes = 0
    if settings.thumbnails_dir.exists():
        for f in settings.thumbnails_dir.iterdir():
            if f.is_file():
                thumb_files_count += 1
                thumb_files_bytes += f.stat().st_size

    total_storage = video_files_bytes + thumb_files_bytes

    return {
        "total_videos_db": total_videos_db,
        "total_video_files": video_files_count,
        "total_thumbnail_files": thumb_files_count,
        "total_video_bytes": video_files_bytes,
        "total_thumbnail_bytes": thumb_files_bytes,
        "total_storage_bytes": total_storage,
        "human_readable_total": format_bytes(total_storage),
        "human_readable_video": format_bytes(video_files_bytes),
        "human_readable_thumbnail": format_bytes(thumb_files_bytes),
    }


# =========================================================================
# 3. VIDEO LISTING & SEARCH ENDPOINT
# =========================================================================

@router.get(
    "",
    response_model=VideoListResponse,
    status_code=status.HTTP_200_OK,
    summary="List, search, and filter video library",
    description="Retrieve paginated video records with optional search and status filtering.",
)
def get_video_library(
    page: int = Query(1, ge=1, description="Page number, 1-indexed"),
    limit: int = Query(20, ge=1, le=100, description="Items per page (max 100)"),
    search: Optional[str] = Query(None, description="Search term for original filename"),
    status_filter: Optional[str] = Query(None, alias="status", description="Filter by upload status"),
    metadata_status: Optional[str] = Query(None, description="Filter by metadata status"),
    thumbnail_status: Optional[str] = Query(None, description="Filter by thumbnail status"),
) -> Dict[str, Any]:
    # Defensive normalization for direct Python invocations
    if not isinstance(search, str):
        search = None
    if not isinstance(status_filter, str):
        status_filter = None
    if not isinstance(metadata_status, str):
        metadata_status = None
    if not isinstance(thumbnail_status, str):
        thumbnail_status = None

    # Validate filter values against schema constraints
    if status_filter and status_filter.upper() not in VALID_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid status filter '{status_filter}'. Allowed: {sorted(VALID_STATUSES)}",
        )
    if metadata_status and metadata_status.upper() not in VALID_METADATA_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid metadata_status filter '{metadata_status}'. Allowed: {sorted(VALID_METADATA_STATUSES)}",
        )
    if thumbnail_status and thumbnail_status.upper() not in VALID_THUMBNAIL_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid thumbnail_status filter '{thumbnail_status}'. Allowed: {sorted(VALID_THUMBNAIL_STATUSES)}",
        )

    rows, total_count = list_videos(
        page=page,
        limit=limit,
        search=search.strip() if search else None,
        status=status_filter.upper() if status_filter else None,
        metadata_status=metadata_status.upper() if metadata_status else None,
        thumbnail_status=thumbnail_status.upper() if thumbnail_status else None,
    )

    items = []
    for r in rows:
        v_id = r["id"]
        t_status = r["thumbnail_status"] or "PENDING"
        t_url = f"/api/videos/{v_id}/thumbnail" if t_status == "COMPLETED" else None

        items.append(
            VideoListItem(
                video_id=v_id,
                original_filename=r["original_filename"],
                file_size=r["file_size"],
                mime_type=r["mime_type"],
                upload_status=r["status"],
                created_at=str(r["created_at"]),
                duration_seconds=r["duration_seconds"],
                width=r["width"],
                height=r["height"],
                frame_rate=r["frame_rate"],
                video_codec=r["video_codec"],
                audio_codec=r["audio_codec"],
                metadata_status=r["metadata_status"] or "PENDING",
                thumbnail_status=t_status,
                thumbnail_url=t_url,
            )
        )

    total_pages = math.ceil(total_count / limit) if total_count > 0 else 0

    return {
        "items": items,
        "total_count": total_count,
        "page": page,
        "limit": limit,
        "total_pages": total_pages,
    }


# =========================================================================
# 4. VIDEO DETAILS ENDPOINT
# =========================================================================

@router.get(
    "/{video_id}",
    response_model=VideoDetailsResponse,
    status_code=status.HTTP_200_OK,
    summary="Get video details and metadata",
    description="Retrieve stored metadata, technical extraction status, and thumbnail URL for a video ID.",
)
def get_video_details(video_id: str) -> Dict[str, Any]:
    video = get_video_by_id(video_id)
    if not video:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Video with ID '{video_id}' not found.",
        )

    metadata = None
    if video["metadata_status"] == "COMPLETED":
        metadata = {
            "duration_seconds": video["duration_seconds"],
            "width": video["width"],
            "height": video["height"],
            "frame_rate": video["frame_rate"],
            "video_codec": video["video_codec"],
            "pixel_format": video["pixel_format"],
            "bitrate": video["bitrate"],
            "audio_codec": video["audio_codec"],
            "audio_sample_rate": video["audio_sample_rate"],
            "audio_channels": video["audio_channels"],
            "format_name": video["format_name"],
        }

    thumbnail_status_val = video["thumbnail_status"] or "PENDING"
    thumbnail_url_val = (
        f"/api/videos/{video_id}/thumbnail"
        if thumbnail_status_val == "COMPLETED"
        else None
    )

    return {
        "video_id": video["id"],
        "original_filename": video["original_filename"],
        "file_size": video["file_size"],
        "mime_type": video["mime_type"],
        "upload_status": video["status"],
        "created_at": str(video["created_at"]),
        "metadata_status": video["metadata_status"] or "PENDING",
        "metadata": metadata,
        "metadata_error": video["metadata_error"],
        "thumbnail_status": thumbnail_status_val,
        "thumbnail_url": thumbnail_url_val,
        "thumbnail_error": video["thumbnail_error"],
    }


# =========================================================================
# 5. THUMBNAIL RETRIEVAL ENDPOINT
# =========================================================================

@router.get(
    "/{video_id}/thumbnail",
    response_class=FileResponse,
    status_code=status.HTTP_200_OK,
    summary="Retrieve video thumbnail",
    description="Retrieve the representative JPEG thumbnail image for a video.",
)
def get_video_thumbnail(video_id: str):
    video = get_video_by_id(video_id)
    if not video:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Video with ID '{video_id}' not found.",
        )

    if video["thumbnail_status"] != "COMPLETED" or not video["thumbnail_filename"]:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Thumbnail has not been generated for this video.",
        )

    safe_filename = Path(video["thumbnail_filename"]).name
    storage = get_storage_backend()
    thumb_key = build_thumbnail_key(safe_filename)
    if not storage.exists(thumb_key):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Thumbnail file is missing from local storage.",
        )
    thumbnail_path = storage.get_local_path(thumb_key, must_exist=True)

    return FileResponse(
        path=thumbnail_path,
        media_type="image/jpeg",
        filename=f"{video_id}.jpg",
    )


# =========================================================================
# 6. DELETE VIDEO ENDPOINT
# =========================================================================

@router.delete(
    "/{video_id}",
    response_model=VideoDeleteResponse,
    status_code=status.HTTP_200_OK,
    summary="Delete video and associated storage assets",
    description="Safely removes video file, thumbnail image, and database record.",
)
def delete_video(video_id: str) -> Dict[str, Any]:
    video = get_video_by_id(video_id)
    if not video:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Video with ID '{video_id}' not found.",
        )

    deleted_video_file = False
    deleted_thumbnail_file = False
    storage = get_storage_backend()

    # 1. Resolve and remove stored video file safely via StorageBackend
    stored_name = Path(video["stored_filename"]).name
    try:
        video_key = build_video_key(stored_name)
    except InvalidStorageKeyError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Path traversal detected in stored video filename.",
        )
    deleted_video_file = storage.delete(video_key)

    # 2. Resolve and remove stored thumbnail file safely via StorageBackend
    if video["thumbnail_filename"]:
        thumb_name = Path(video["thumbnail_filename"]).name
        try:
            thumb_key = build_thumbnail_key(thumb_name)
            deleted_thumbnail_file = storage.delete(thumb_key)
        except InvalidStorageKeyError:
            deleted_thumbnail_file = False

    # 3. Remove SQLite database record
    db_deleted = delete_video_by_id(video_id)
    if not db_deleted:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to remove video record from database.",
        )

    return {
        "status": "SUCCESS",
        "message": f"Video '{video_id}' and associated assets successfully deleted.",
        "video_id": video_id,
        "deleted_video_file": deleted_video_file,
        "deleted_thumbnail_file": deleted_thumbnail_file,
    }
