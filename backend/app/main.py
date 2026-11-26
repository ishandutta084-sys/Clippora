from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.core.config import settings
from app.db.database import init_db
from app.api.routes.content import router as content_router
from app.api.routes.health import router as health_router
from app.api.routes.jobs import router as jobs_router
from app.api.routes.rendering import router as rendering_router
from app.api.routes.transcription import router as transcription_router
from app.api.routes.videos import router as videos_router
from app.services.batch_rendering_service import get_rendering_worker
from app.services.transcription_worker import get_transcription_worker


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Initialize managed storage directories on application startup
    settings.init_storage()
    # Initialize SQLite database schema
    init_db()
    # Start bounded local transcription and rendering workers
    worker = get_transcription_worker()
    render_worker = get_rendering_worker()
    worker.start()
    render_worker.start()
    try:
        yield
    finally:
        # Gracefully shut down worker executors on application exit
        render_worker.shutdown(wait=True)
        worker.shutdown(wait=True)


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


@app.get("/")
def root():
    return {
        "message": f"Welcome to {settings.app_name} API",
        "status": "running",
        "version": settings.app_version,
    }
