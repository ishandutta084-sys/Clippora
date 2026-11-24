from contextlib import asynccontextmanager
from fastapi import FastAPI
from app.core.config import settings
from app.db.database import init_db
from app.api.routes.health import router as health_router
from app.api.routes.videos import router as videos_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Initialize managed storage directories on application startup
    settings.init_storage()
    # Initialize SQLite database schema
    init_db()
    yield


app = FastAPI(
    title=settings.app_name,
    description="AI-powered video clipping platform API",
    version=settings.app_version,
    lifespan=lifespan,
)

# Register API routers
app.include_router(health_router)
app.include_router(videos_router)


@app.get("/")
def root():
    return {
        "message": f"Welcome to {settings.app_name} API",
        "status": "running",
        "version": settings.app_version,
    }
