import json
from typing import Any, Dict, Optional

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel

from app.db.database import cancel_queued_transcription_job, get_transcription_job

router = APIRouter(prefix="/api/jobs", tags=["jobs"])


class JobErrorResponse(BaseModel):
    detail: str


class JobStatusResponse(BaseModel):
    job_id: str
    video_id: str
    status: str
    progress: int
    current_stage: str
    language_requested: Optional[str] = None
    error_message: Optional[str] = None
    transcript_id: Optional[str] = None
    transcription_progress: Optional[Dict[str, Any]] = None
    created_at: str
    started_at: Optional[str] = None
    completed_at: Optional[str] = None
    updated_at: str


class JobCancelResponse(BaseModel):
    status: str
    message: str
    job_id: str
    video_id: str
    current_stage: str


def _format_job_response(job: Dict[str, Any]) -> Dict[str, Any]:
    chunk_progress = None
    raw_cp = job.get("chunk_progress_json")
    if raw_cp:
        try:
            chunk_progress = json.loads(raw_cp)
        except Exception:
            chunk_progress = None
    return {
        "job_id": job["id"],
        "video_id": job["video_id"],
        "status": job["status"],
        "progress": job["progress"],
        "current_stage": job["current_stage"],
        "language_requested": job["language_requested"],
        "error_message": job["error_message"],
        "transcript_id": job["transcript_id"],
        "transcription_progress": chunk_progress,
        "created_at": str(job["created_at"]),
        "started_at": str(job["started_at"]) if job["started_at"] is not None else None,
        "completed_at": str(job["completed_at"]) if job["completed_at"] is not None else None,
        "updated_at": str(job["updated_at"]),
    }


@router.get(
    "/{job_id}",
    response_model=JobStatusResponse,
    status_code=status.HTTP_200_OK,
    summary="Get transcription job status",
    description="Retrieve current status, honest stage progress, error details, and timestamps for a transcription job.",
    responses={
        404: {"model": JobErrorResponse, "description": "Job not found"},
    },
)
def get_job_status(job_id: str) -> Dict[str, Any]:
    job = get_transcription_job(job_id)
    if not job:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Job with ID '{job_id}' not found.",
        )
    return _format_job_response(job)


@router.post(
    "/{job_id}/cancel",
    response_model=JobCancelResponse,
    status_code=status.HTTP_200_OK,
    summary="Cancel a queued transcription job",
    description=(
        "Cancels a transcription job if it is still queued. Running jobs cannot be "
        "force-killed safely and return 409 Conflict."
    ),
    responses={
        404: {"model": JobErrorResponse, "description": "Job not found"},
        409: {"model": JobErrorResponse, "description": "Job is currently running or already finished"},
    },
)
def cancel_job(job_id: str) -> Dict[str, Any]:
    job = get_transcription_job(job_id)
    if not job:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Job with ID '{job_id}' not found.",
        )

    if job["status"] == "processing":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Running transcription job cannot be safely cancelled while in progress.",
        )

    if job["status"] != "queued":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Job is already '{job['status']}' and cannot be cancelled.",
        )

    cancelled = cancel_queued_transcription_job(job_id)
    if not cancelled:
        latest = get_transcription_job(job_id)
        current_status = latest["status"] if latest else "unknown"
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Job transitioned to '{current_status}' before cancellation could complete.",
        )

    return {
        "status": cancelled["status"],
        "message": f"Job '{job_id}' cancelled before execution.",
        "job_id": cancelled["id"],
        "video_id": cancelled["video_id"],
        "current_stage": cancelled["current_stage"],
    }
