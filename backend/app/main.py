"""Main FastAPI application entry point."""

import os
import sys

# Ensure the parent directory is in the path for imports
if __name__ == "__main__" and __package__ is None:
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.api.v1.endpoints import router as api_router
from database.base import init_db

# Create app
app = FastAPI(
    title=settings.PROJECT_NAME,
    description="Backend API for AI Multilingual Audio Translator & Dubbing Studio",
    version=settings.VERSION,
    docs_url="/docs",
    redoc_url="/redoc",
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.BACKEND_CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include API router
app.include_router(api_router, prefix="/api/v1")

# Initialize database on startup
@app.on_event("startup")
async def startup_event():
    init_db()


@app.get("/", include_in_schema=False)
async def root():
    """Root endpoint."""
    return {
        "message": "AI Multilingual Audio Translator & Dubbing Studio",
        "version": settings.VERSION,
        "status": "running",
        "docs_url": "/docs",
        "api_prefix": "/api/v1",
    }


@app.get("/health", include_in_schema=False)
async def health():
    """Health check endpoint."""
    # Lazy import of ModelManager
    try:
        from backend.ai.Model_manager import ModelManager
        manager = ModelManager.get_instance()
        return {
            "status": "healthy",
            "service": settings.PROJECT_NAME,
            "version": settings.VERSION,
            "device": manager.device,
            "cuda_available": manager.is_cuda_available(),
        }
    except (ImportError, ModuleNotFoundError):
        # Return basic health if ModelManager not available
        return {
            "status": "healthy",
            "service": settings.PROJECT_NAME,
            "version": settings.VERSION,
            "device": "unknown",
            "cuda_available": False,
        }


if __name__ == "__main__":
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        access_log=True,
    )