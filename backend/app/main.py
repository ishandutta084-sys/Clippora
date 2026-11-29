from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.core.config import settings
from app.db.database import (
    init_db,
    recover_stale_jobs,
    recover_stale_youtube_ingestion_jobs,
)
from app.api.routes.clipping import router as clipping_router
from app.api.routes.content import router as content_router
from app.api.routes.health import router as health_router
from app.api.routes.jobs import router as jobs_router
from app.api.routes.rendering import router as rendering_router
from app.api.routes.transcription import router as transcription_router
from app.api.routes.videos import router as videos_router
from app.services.storage import get_storage_backend
from app.services.workers import get_worker_dispatcher


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Validate provider-independent runtime configuration (STORAGE_BACKEND, WORKER_MODE)
    settings.validate_runtime_configuration()
    # Initialize managed storage directories and active storage backend
    settings.init_storage()
    get_storage_backend()
    # Initialize SQLite database schema
    init_db()
    # Recover any jobs interrupted by a prior unexpected server restart
    recover_stale_jobs()
    recover_stale_youtube_ingestion_jobs()
    # Start bounded worker dispatcher (local ThreadPoolExecutors in Phase 9.1)
    dispatcher = get_worker_dispatcher()
    dispatcher.start()
    dispatcher.dispatch_pending_youtube_ingestion_jobs()
    try:
        yield
    finally:
        # Gracefully shut down worker executors on application exit
        dispatcher.shutdown(wait=True)


app = FastAPI(
    title=settings.app_name,
    description="AI-powered video clipping platform API",
    version=settings.app_version,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_allowed_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)

# Register API routers
app.include_router(health_router)
app.include_router(videos_router)
app.include_router(transcription_router)
app.include_router(jobs_router)
app.include_router(rendering_router)
app.include_router(content_router)
app.include_router(clipping_router)


@app.get("/")
def root():
    return {
        "message": f"Welcome to {settings.app_name} API",
        "status": "running",
        "version": settings.app_version,
    }
