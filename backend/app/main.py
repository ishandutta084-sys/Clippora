from contextlib import asynccontextmanager
from fastapi import FastAPI
from app.core.config import settings
from app.db.database import init_db
from app.api.routes.health import router as health_router
from app.api.routes.jobs import router as jobs_router
from app.api.routes.transcription import router as transcription_router
from app.api.routes.videos import router as videos_router
from app.services.transcription_worker import get_transcription_worker


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Initialize managed storage directories on application startup
    settings.init_storage()
    # Initialize SQLite database schema
    init_db()
    # Start bounded local transcription worker (does not load Whisper weights)
    worker = get_transcription_worker()
    worker.start()
    try:
        yield
    finally:
        # Gracefully shut down worker executor on application exit
        worker.shutdown(wait=True)


app = FastAPI(
    title=settings.app_name,
    description="AI-powered video clipping platform API",
    version=settings.app_version,
    lifespan=lifespan,
)

# Register API routers
app.include_router(health_router)
app.include_router(videos_router)
app.include_router(transcription_router)
app.include_router(jobs_router)


@app.get("/")
def root():
    return {
        "message": f"Welcome to {settings.app_name} API",
        "status": "running",
        "version": settings.app_version,
    }
