"""
FastAPI routes for Phase 5, Task 5.7: Batch Rendering & Export Management.
"""

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, status
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from pydantic import BaseModel

from app.core.config import settings
from app.db.database import get_render_job, list_render_job_items
from app.services.storage import InvalidStorageKeyError, build_export_key, get_storage_backend
from app.services.batch_rendering_service import (
    BatchConflictError,
    BatchExportResult,
    BatchJobNotFoundError,
    BatchRenderRequest,
    BatchValidationError,
    BatchVideoNotFoundError,
    ExportUnavailableError,
    RenderQueueFullError,
    RenderWorkerUnavailableError,
    cancel_batch_render_job,
    create_and_queue_batch_render,
    prepare_batch_export_zip,
    retry_failed_batch_items,
)

router = APIRouter(prefix="/api/render/batches", tags=["rendering"])


class RenderErrorResponse(BaseModel):
    detail: str


class RenderJobResponse(BaseModel):
    job_id: str
    video_id: str
    status: str
    total_clips: int
    completed_clips: int
    failed_clips: int
    progress_percentage: float
    current_stage: str
    export_zip_filename: Optional[str] = None
    export_zip_size: Optional[int] = None
    error_summary: Optional[str] = None
    created_at: str
    started_at: Optional[str] = None
    completed_at: Optional[str] = None
    updated_at: str
    status_url: str


class RenderJobItemResponse(BaseModel):
    item_id: str
    job_id: str
    video_id: str
    candidate_id: str
    item_index: int
    start_time: float
    end_time: float
    status: str
    current_stage: str
    extracted_clip_id: Optional[str] = None
    variant_id: Optional[str] = None
    subtitle_id: Optional[str] = None
    burned_clip_id: Optional[str] = None
    final_output_filename: Optional[str] = None
    final_file_size: Optional[int] = None
    final_duration_seconds: Optional[float] = None
    error_message: Optional[str] = None
    created_at: str
    updated_at: str


class BatchExportResponse(BaseModel):
    job_id: str
    video_id: str
    archive_filename: str
    archive_size: int
    exported_clip_count: int
    download_url: str
    manifest: Dict[str, Any]


def _format_job(job: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "job_id": job["id"],
        "video_id": job["video_id"],
        "status": job["status"],
        "total_clips": job["total_clips"],
        "completed_clips": job["completed_clips"],
        "failed_clips": job["failed_clips"],
        "progress_percentage": job["progress_percentage"],
        "current_stage": job["current_stage"],
        "export_zip_filename": job.get("export_zip_filename"),
        "export_zip_size": job.get("export_zip_size"),
        "error_summary": job.get("error_summary"),
        "created_at": str(job["created_at"]),
        "started_at": str(job["started_at"]) if job.get("started_at") is not None else None,
        "completed_at": str(job["completed_at"]) if job.get("completed_at") is not None else None,
        "updated_at": str(job["updated_at"]),
        "status_url": f"/api/render/batches/{job['id']}",
    }


def _format_item(item: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "item_id": item["id"],
        "job_id": item["job_id"],
        "video_id": item["video_id"],
        "candidate_id": item["candidate_id"],
        "item_index": item["item_index"],
        "start_time": item["start_time"],
        "end_time": item["end_time"],
        "status": item["status"],
        "current_stage": item["current_stage"],
        "extracted_clip_id": item.get("extracted_clip_id"),
        "variant_id": item.get("variant_id"),
        "subtitle_id": item.get("subtitle_id"),
        "burned_clip_id": item.get("burned_clip_id"),
        "final_output_filename": item.get("final_output_filename"),
        "final_file_size": item.get("final_file_size"),
        "final_duration_seconds": item.get("final_duration_seconds"),
        "error_message": item.get("error_message"),
        "created_at": str(item["created_at"]),
        "updated_at": str(item["updated_at"]),
    }


@router.post(
    "",
    response_model=RenderJobResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Create a batch rendering job",
    responses={
        404: {"model": RenderErrorResponse},
        422: {"model": RenderErrorResponse},
        429: {"model": RenderErrorResponse},
        503: {"model": RenderErrorResponse},
    },
)
async def create_batch_render_endpoint(payload: BatchRenderRequest) -> Dict[str, Any]:
    try:
        job = await run_in_threadpool(create_and_queue_batch_render, payload)
        return _format_job(job)
    except BatchVideoNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except BatchValidationError as exc:
        raise HTTPException(
            status_code=getattr(status, "HTTP_422_UNPROCESSABLE_CONTENT", 422),
            detail=str(exc),
        )
    except RenderQueueFullError as exc:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc))
    except RenderWorkerUnavailableError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))


@router.get(
    "/{job_id}",
    response_model=RenderJobResponse,
    status_code=status.HTTP_200_OK,
    summary="Get batch rendering job status",
    responses={404: {"model": RenderErrorResponse}},
)
def get_batch_render_status(job_id: str) -> Dict[str, Any]:
    job = get_render_job(job_id)
    if not job:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Batch render job '{job_id}' not found.",
        )
    return _format_job(job)


@router.get(
    "/{job_id}/items",
    response_model=List[RenderJobItemResponse],
    status_code=status.HTTP_200_OK,
    summary="List individual clip statuses for a batch rendering job",
    responses={404: {"model": RenderErrorResponse}},
)
def list_batch_render_items_endpoint(job_id: str) -> List[Dict[str, Any]]:
    job = get_render_job(job_id)
    if not job:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Batch render job '{job_id}' not found.",
        )
    return [_format_item(it) for it in list_render_job_items(job_id)]


@router.post(
    "/{job_id}/cancel",
    response_model=RenderJobResponse,
    status_code=status.HTTP_200_OK,
    summary="Cancel a queued batch rendering job",
    responses={
        404: {"model": RenderErrorResponse},
        409: {"model": RenderErrorResponse},
    },
)
def cancel_batch_render_endpoint(job_id: str) -> Dict[str, Any]:
    try:
        job = cancel_batch_render_job(job_id)
        return _format_job(job)
    except BatchJobNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except BatchConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))


@router.post(
    "/{job_id}/retry",
    response_model=RenderJobResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Retry failed clips in a batch rendering job",
    responses={
        404: {"model": RenderErrorResponse},
        409: {"model": RenderErrorResponse},
        429: {"model": RenderErrorResponse},
        503: {"model": RenderErrorResponse},
    },
)
async def retry_batch_render_endpoint(job_id: str) -> Dict[str, Any]:
    try:
        job = await run_in_threadpool(retry_failed_batch_items, job_id)
        return _format_job(job)
    except BatchJobNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except BatchConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    except RenderQueueFullError as exc:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc))
    except RenderWorkerUnavailableError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))


@router.post(
    "/{job_id}/export",
    response_model=BatchExportResponse,
    status_code=status.HTTP_200_OK,
    summary="Prepare a ZIP archive export for completed clips in a batch",
    responses={
        404: {"model": RenderErrorResponse},
        409: {"model": RenderErrorResponse},
    },
)
async def prepare_batch_export_endpoint(job_id: str) -> Dict[str, Any]:
    try:
        export_res: BatchExportResult = await run_in_threadpool(prepare_batch_export_zip, job_id)
        return {
            "job_id": export_res.job_id,
            "video_id": export_res.video_id,
            "archive_filename": export_res.archive_filename,
            "archive_size": export_res.archive_size,
            "exported_clip_count": export_res.exported_clip_count,
            "download_url": f"/api/render/batches/{job_id}/export/download",
            "manifest": export_res.manifest,
        }
    except BatchJobNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except ExportUnavailableError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))


@router.get(
    "/{job_id}/export/download",
    status_code=status.HTTP_200_OK,
    summary="Download prepared ZIP archive for a batch rendering job",
    responses={404: {"model": RenderErrorResponse}},
)
def download_batch_export_endpoint(job_id: str):
    job = get_render_job(job_id)
    if not job:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Batch render job '{job_id}' not found.",
        )

    fname = job.get("export_zip_filename")
    if not fname:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No ZIP export has been prepared for this batch job.",
        )

    storage = get_storage_backend()
    try:
        export_key = build_export_key(fname)
        zip_path = storage.get_local_path(export_key, must_exist=True)
    except (InvalidStorageKeyError, Exception):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Export archive file is missing from storage.",
        )

    return FileResponse(
        path=zip_path,
        media_type="application/zip",
        filename=fname,
    )
