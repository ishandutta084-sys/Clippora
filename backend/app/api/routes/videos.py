import uuid
from pathlib import Path
from typing import Dict, Any
from fastapi import APIRouter, UploadFile, File, HTTPException, status
from pydantic import BaseModel
from app.core.config import settings
from app.db.database import insert_video

router = APIRouter(prefix="/api/videos", tags=["videos"])

# 64 KB streaming buffer
CHUNK_SIZE = 64 * 1024


class VideoUploadResponse(BaseModel):
    status: str
    video_id: str
    original_filename: str
    file_size: int
    mime_type: str
    processing_status: str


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
    description="Accepts an MP4 video, validates format & container signature, and streams to local storage.",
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

    # 7. Record metadata in SQLite database
    try:
        insert_video(
            video_id=video_id,
            original_filename=file.filename,
            stored_filename=stored_filename,
            file_size=total_bytes,
            mime_type=content_type,
            status="UPLOADED",
        )
    except Exception as e:
        # If database insertion fails, remove stored file to avoid orphan files
        target_path.unlink(missing_ok=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to record video metadata in database: {str(e)}",
        )

    # 8. Return structured response (without exposing internal filesystem paths)
    return {
        "status": "SUCCESS",
        "video_id": video_id,
        "original_filename": file.filename,
        "file_size": total_bytes,
        "mime_type": content_type,
        "processing_status": "UPLOADED",
    }
