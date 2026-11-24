from contextlib import asynccontextmanager
from fastapi import FastAPI
from app.core.config import settings
from app.api.routes.health import router as health_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Initialize managed storage directories on application startup
    settings.init_storage()
    yield


app = FastAPI(
    title=settings.app_name,
    description="AI-powered video clipping platform",
    version=settings.app_version,
    lifespan=lifespan,
)

app.include_router(health_router)


@app.get("/")
def root():
    return {
        "message": f"Welcome to {settings.app_name} API",
        "status": "running",
        "version": settings.app_version,
    }
