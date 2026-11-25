import logging
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Body, HTTPException, status
from pydantic import BaseModel, Field

from app.core.config import settings
from app.db.database import (
    create_transcription_job,
    delete_transcript_by_video_id,
    get_transcript_by_video_id,
    get_transcript_with_segments,
    get_video_by_id,
    update_transcription_job_stage,
)
from app.services.transcription_service import (
    UnsupportedLanguageError,
    validate_language_code,
)
from app.services.transcription_worker import (
    QueueFullError,
    WorkerSubmissionError,
    WorkerUnavailableError,
    get_transcription_worker,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/videos", tags=["transcription"])


class ErrorDetailResponse(BaseModel):
    detail: str


class TranscribeRequest(BaseModel):
    language: Optional[str] = Field(
        default=None,
        description="Optional ISO-639-1 language code override (e.g. 'en'). Omit or pass null for automatic language detection.",
    )


class JobSubmissionResponse(BaseModel):
    job_id: str
    video_id: str
    status: str
    progress: int
    current_stage: str
    status_url: str


class TranscriptSegmentResponse(BaseModel):
    segment_index: int
    start_time: float
    end_time: float
    text: str
    avg_log_probability: Optional[float] = None
    no_speech_probability: Optional[float] = None


class TranscriptDetailResponse(BaseModel):
    video_id: str
    transcript_id: str
    language: Optional[str] = None
    language_probability: Optional[float] = None
    audio_duration: float
    processing_duration: float
    transcription_status: str
    created_at: str
    updated_at: str
    full_text: str
    segment_count: int
    segments: List[TranscriptSegmentResponse]


class TranscriptDeleteResponse(BaseModel):
    status: str
    message: str
    video_id: str
    transcript_id: str


@router.post(
    "/{video_id}/transcribe",
    response_model=JobSubmissionResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Queue a background transcription job for a stored video",
    description=(
        "Validates video and optional language override, creates or reuses an active "
        "queued/processing transcription job, enqueues it on the bounded local worker, "
        "and returns HTTP 202 Accepted with the job status URL."
    ),
    responses={
        400: {"model": ErrorDetailResponse, "description": "Invalid language code or video path"},
        404: {"model": ErrorDetailResponse, "description": "Video record or stored video file not found"},
        503: {"model": ErrorDetailResponse, "description": "Transcription queue is full or worker unavailable"},
    },
)
def transcribe_video(
    video_id: str,
    payload: Optional[TranscribeRequest] = Body(default=None),
) -> Dict[str, Any]:
    video = get_video_by_id(video_id)
    if not video:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Video with ID '{video_id}' not found.",
        )

    requested_language = payload.language if payload is not None else None
    try:
        normalized_language = validate_language_code(requested_language)
    except UnsupportedLanguageError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    stored_name = Path(video["stored_filename"]).name
    allowed_videos_dir = settings.videos_dir.resolve()
    video_path = (allowed_videos_dir / stored_name).resolve()

    if not video_path.is_relative_to(allowed_videos_dir):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid stored video reference.",
        )

    if not video_path.exists() or not video_path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Stored video file is missing from local storage.",
        )

    new_job_id = str(uuid.uuid4())
    try:
        job_row, created_new = create_transcription_job(
            job_id=new_job_id,
            video_id=video_id,
            language_requested=normalized_language,
        )
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Video with ID '{video_id}' not found.",
        ) from exc

    if created_new:
        worker = get_transcription_worker()
        try:
            worker.submit_job(
                job_id=job_row["id"],
                video_id=video_id,
                video_path=video_path,
                language=normalized_language,
            )
        except QueueFullError as exc:
            update_transcription_job_stage(
                job_row["id"],
                status="failed",
                progress=0,
                current_stage="failed",
                error_message="Transcription queue is full.",
                set_completed=True,
            )
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=str(exc),
            ) from exc
        except (WorkerUnavailableError, WorkerSubmissionError) as exc:
            update_transcription_job_stage(
                job_row["id"],
                status="failed",
                progress=0,
                current_stage="failed",
                error_message="Failed to submit job to transcription worker.",
                set_completed=True,
            )
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=str(exc),
            ) from exc

    return {
        "job_id": job_row["id"],
        "video_id": job_row["video_id"],
        "status": job_row["status"],
        "progress": job_row["progress"],
        "current_stage": job_row["current_stage"],
        "status_url": f"/api/jobs/{job_row['id']}",
    }


@router.get(
    "/{video_id}/transcript",
    response_model=TranscriptDetailResponse,
    status_code=status.HTTP_200_OK,
    summary="Retrieve video transcript",
    description="Retrieve transcript metadata, full text, and ordered timestamped segments for a video.",
    responses={
        404: {"model": ErrorDetailResponse, "description": "Video or transcript not found"},
    },
)
def get_video_transcript(video_id: str) -> Dict[str, Any]:
    video = get_video_by_id(video_id)
    if not video:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Video with ID '{video_id}' not found.",
        )

    transcript = get_transcript_with_segments(video_id)
    if not transcript:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Transcript for video '{video_id}' not found.",
        )

    segments = transcript.get("segments", [])
    return {
        "video_id": transcript["video_id"],
        "transcript_id": transcript["id"],
        "language": transcript["language"],
        "language_probability": transcript["language_probability"],
        "audio_duration": transcript["audio_duration"],
        "processing_duration": transcript["processing_duration"],
        "transcription_status": transcript["status"],
        "created_at": str(transcript["created_at"]),
        "updated_at": str(transcript["updated_at"]),
        "full_text": transcript["full_text"],
        "segment_count": len(segments),
        "segments": [
            {
                "segment_index": seg["segment_index"],
                "start_time": seg["start_time"],
                "end_time": seg["end_time"],
                "text": seg["text"],
                "avg_log_probability": seg["avg_log_probability"],
                "no_speech_probability": seg["no_speech_probability"],
            }
            for seg in segments
        ],
    }


@router.delete(
    "/{video_id}/transcript",
    response_model=TranscriptDeleteResponse,
    status_code=status.HTTP_200_OK,
    summary="Delete video transcript",
    description="Delete the saved transcript and its segments for a video without deleting the original video.",
    responses={
        404: {"model": ErrorDetailResponse, "description": "Video or transcript not found"},
        500: {"model": ErrorDetailResponse, "description": "Database deletion failed"},
    },
)
def delete_video_transcript(video_id: str) -> Dict[str, Any]:
    video = get_video_by_id(video_id)
    if not video:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Video with ID '{video_id}' not found.",
        )

    existing = get_transcript_by_video_id(video_id)
    if not existing:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Transcript for video '{video_id}' not found.",
        )

    deleted = delete_transcript_by_video_id(video_id)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to delete transcript from database.",
        )

    return {
        "status": "SUCCESS",
        "message": f"Transcript for video '{video_id}' successfully deleted.",
        "video_id": video_id,
        "transcript_id": existing["id"],
    }
