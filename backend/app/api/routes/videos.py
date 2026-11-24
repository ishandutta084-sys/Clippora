import uuid
from pathlib import Path
from typing import Dict, Any, Optional
from fastapi import APIRouter, UploadFile, File, HTTPException, status
from fastapi.responses import FileResponse
from pydantic import BaseModel
from app.core.config import settings
from app.db.database import (
    insert_video,
    update_video_metadata,
    update_video_thumbnail,
    get_video_by_id,
)
from app.services.video_metadata import extract_video_metadata
from app.services.thumbnail_service import generate_video_thumbnail

router = APIRouter(prefix="/api/videos", tags=["videos"])

# 64 KB streaming buffer
CHUNK_SIZE = 64 * 1024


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


def is_valid_mp4_signature(header: bytes) -> bool:
    """
    Validate ISO Base Media File Format (ISOBMFF) MP4 container header.
    MP4 files begin with a 4-byte box length followed by the 'ftyp' box type identifier at byte offset 4..8.
    """
    if len(header) < 12:
        return False
    return header[4:8] == b"ftyp"


@router.post(
    "/upload",
    response_model=VideoUploadResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload an MP4 video",
    description="Accepts an MP4 video, validates format & container signature, streams to local storage, extracts technical metadata, and generates a thumbnail.",
)
async def upload_video(file: UploadFile = File(...)) -> Dict[str, Any]:
    # 1. Validate original filename presence
    if not file.filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No filename provided in upload payload.",
        )

    # 2. Validate file extension (MVP supports .mp4 only)
    ext = Path(file.filename).suffix.lower()
    if ext not in settings.allowed_extensions:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file extension '{ext}'. Only MP4 videos (.mp4) are allowed.",
        )

    # 3. Validate content type (header validation)
    content_type = file.content_type or ""
    allowed_mimes = ["video/mp4", "application/mp4"]
    if content_type.lower() not in allowed_mimes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid MIME type '{content_type}'. Must be 'video/mp4'.",
        )

    # 4. Generate unique identifiers and safe storage filename
    video_id = str(uuid.uuid4())
    stored_filename = f"{video_id}.mp4"
    target_path = settings.videos_dir / stored_filename

    total_bytes = 0
    first_chunk = True

    try:
        # Stream file in chunks directly to disk
        with open(target_path, "wb") as out_file:
            while chunk := await file.read(CHUNK_SIZE):
                # 5. Check first chunk for empty file and MP4 container signature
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

                # 6. Enforce maximum upload size limit during streaming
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

        # Handle case where file was 0 bytes
        if total_bytes == 0:
            target_path.unlink(missing_ok=True)
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Uploaded file is empty (0 bytes).",
            )

    except HTTPException:
        # Clean up partial or invalid file
        target_path.unlink(missing_ok=True)
        raise
    except Exception as e:
        # Clean up on any unexpected write/IO error
        target_path.unlink(missing_ok=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"An error occurred while saving the video file: {str(e)}",
        )

    # 7. Record initial upload metadata in SQLite database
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
        # If database insertion fails, remove stored file to avoid orphan files
        target_path.unlink(missing_ok=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to record video metadata in database: {str(e)}",
        )

    # 8. Trigger metadata extraction via FFprobe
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
        # Do not delete uploaded file if extraction fails
        metadata_status_val = "FAILED"
        metadata_error = f"Metadata extraction failed: {str(e)}"
        update_video_metadata(
            video_id=video_id,
            metadata_status=metadata_status_val,
            error=metadata_error,
        )

    # 9. Trigger thumbnail generation via FFmpeg
    thumbnail_status_val = "PENDING"
    thumbnail_url_val = None
    thumbnail_error_val = None
    thumbnail_filename = f"{video_id}.jpg"
    dest_thumbnail_path = settings.thumbnails_dir / thumbnail_filename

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
        # Failure in thumbnail generation must not delete the video or fail the upload
        thumbnail_status_val = "FAILED"
        thumbnail_error_val = f"Thumbnail generation error: {str(e)}"
        update_video_thumbnail(
            video_id=video_id,
            thumbnail_status=thumbnail_status_val,
            error=thumbnail_error_val,
        )

    # 10. Return structured response (never expose absolute local storage paths)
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

    # Reconstruct metadata object if metadata extraction was completed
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

    # Prevent directory traversal by strictly using the basename
    safe_filename = Path(video["thumbnail_filename"]).name
    thumbnail_path = settings.thumbnails_dir / safe_filename

    if not thumbnail_path.exists() or not thumbnail_path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Thumbnail file is missing from local storage.",
        )

    return FileResponse(
        path=thumbnail_path,
        media_type="image/jpeg",
        filename=f"{video_id}.jpg",
    )
