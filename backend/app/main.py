from fastapi import FastAPI
from app.core.config import settings
from app.api.routes.health import router as health_router

app = FastAPI(
    title=settings.app_name,
    description="AI-powered video clipping platform",
    version=settings.app_version
)

app.include_router(health_router)

@app.get("/")
def root():
    return {
        "message": f"Welcome to {settings.app_name} API",
        "status": "running",
        "version": settings.app_version
    }
