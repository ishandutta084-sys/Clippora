from pathlib import Path
from threading import Event
from typing import Any, Callable, Dict, Optional

from app.core.config import settings
from app.db.database import (
    delete_video_by_id,
    get_video_by_id,
    insert_video,
    update_video_metadata,
    update_video_source_file,
    update_video_thumbnail,
)
from app.services.storage import build_thumbnail_key, build_video_key, get_storage_backend
from app.services.thumbnail_service import generate_video_thumbnail
from app.services.video_metadata import extract_video_metadata
from app.services.youtube_service import download_youtube_video


def perform_youtube_ingestion(
    *,
    canonical_url: str,
    video_id: str,
    progress_callback: Optional[Callable[[int, int], None]] = None,
    cancel_event: Optional[Event] = None,
) -> Dict[str, Any]:
    stored_filename = f"{video_id}.mp4"
    storage = get_storage_backend()
    target_path = storage.get_local_path(build_video_key(stored_filename))
    target_path.parent.mkdir(parents=True, exist_ok=True)
    existing_video = get_video_by_id(video_id)

    if existing_video and target_path.is_file():
        original_filename = existing_video["original_filename"]
        original_title = Path(original_filename).stem.replace("_", " ")
        total_bytes = target_path.stat().st_size
        download_info: Dict[str, Any] = {
            "title": Path(original_filename).stem,
            "raw_title": original_title,
            "duration": existing_video.get("duration_seconds"),
            "file_size": total_bytes,
            "file_path": target_path,
        }
    else:
        try:
            download_info = download_youtube_video(
                canonical_url=canonical_url,
                output_path=target_path,
                max_duration=settings.youtube_max_duration_seconds,
                max_size_bytes=settings.youtube_max_size_bytes,
                timeout=settings.youtube_download_timeout_seconds,
                retries=settings.youtube_retry_count,
                progress_callback=progress_callback,
                cancel_event=cancel_event,
            )
        except Exception:
            target_path.unlink(missing_ok=True)
            raise

        original_title = (
            download_info.get("raw_title")
            or download_info.get("title")
            or "YouTube Video"
        )
        original_filename = f"{download_info.get('title', 'youtube_video')}.mp4"
        total_bytes = int(download_info["file_size"])
        if existing_video:
            update_video_source_file(
                video_id=video_id,
                original_filename=original_filename,
                stored_filename=stored_filename,
                file_size=total_bytes,
                mime_type="video/mp4",
            )
        else:
            insert_video(
                video_id=video_id,
                original_filename=original_filename,
                stored_filename=stored_filename,
                file_size=total_bytes,
                mime_type="video/mp4",
                status="UPLOADED",
                metadata_status="PENDING",
                thumbnail_status="PENDING",
            )

    metadata_status = "PENDING"
    extracted_metadata = None
    metadata_error = None
    try:
        success, metadata, error = extract_video_metadata(
            target_path, timeout=settings.ffprobe_timeout_seconds
        )
        if success and metadata:
            metadata_status = "COMPLETED"
            extracted_metadata = metadata
            update_video_metadata(video_id, metadata_status, metadata=metadata)
        else:
            metadata_status = "FAILED"
            metadata_error = error or "Unknown error during metadata extraction."
            update_video_metadata(video_id, metadata_status, error=metadata_error)
    except Exception as exc:
        metadata_status = "FAILED"
        metadata_error = f"Metadata extraction failed: {exc}"
        update_video_metadata(video_id, metadata_status, error=metadata_error)

    thumbnail_status = "PENDING"
    thumbnail_url = None
    thumbnail_error = None
    thumbnail_filename = f"{video_id}.jpg"
    thumbnail_path = storage.get_local_path(build_thumbnail_key(thumbnail_filename))
    thumbnail_path.parent.mkdir(parents=True, exist_ok=True)
    duration = (
        extracted_metadata.get("duration_seconds")
        if extracted_metadata
        else download_info.get("duration")
    )
    try:
        thumbnail_ok, thumbnail_err = generate_video_thumbnail(
            video_path=target_path,
            duration=duration,
            dest_path=thumbnail_path,
            timeout=settings.ffmpeg_timeout_seconds,
        )
        if thumbnail_ok:
            thumbnail_status = "COMPLETED"
            thumbnail_url = f"/api/videos/{video_id}/thumbnail"
            update_video_thumbnail(
                video_id,
                thumbnail_status,
                thumbnail_filename=thumbnail_filename,
            )
        else:
            thumbnail_status = "FAILED"
            thumbnail_error = thumbnail_err or "Thumbnail extraction failed."
            update_video_thumbnail(
                video_id, thumbnail_status, error=thumbnail_error
            )
    except Exception as exc:
        thumbnail_status = "FAILED"
        thumbnail_error = f"Thumbnail generation error: {exc}"
        update_video_thumbnail(video_id, thumbnail_status, error=thumbnail_error)

    resolved_duration = (
        extracted_metadata.get("duration_seconds")
        if extracted_metadata
        and extracted_metadata.get("duration_seconds") is not None
        else download_info.get("duration")
    )
    return {
        "status": "SUCCESS",
        "video_id": video_id,
        "original_title": original_title,
        "original_filename": original_filename,
        "downloaded_filename": stored_filename,
        "file_size": total_bytes,
        "duration": resolved_duration,
        "mime_type": "video/mp4",
        "processing_status": "UPLOADED",
        "metadata_status": metadata_status,
        "metadata": extracted_metadata,
        "metadata_error": metadata_error,
        "thumbnail_status": thumbnail_status,
        "thumbnail_url": thumbnail_url,
        "thumbnail_error": thumbnail_error,
    }


def cleanup_youtube_ingestion(video_id: str) -> None:
    storage = get_storage_backend()
    for key in (build_video_key(f"{video_id}.mp4"), build_thumbnail_key(f"{video_id}.jpg")):
        path = storage.get_local_path(key)
        path.unlink(missing_ok=True)
    delete_video_by_id(video_id)
