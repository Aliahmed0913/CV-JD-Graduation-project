"""FastAPI application factory and lifespan management."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI

from app.api.v1.cv import router as cv_router
from app.api.v1.documents import router as documents_router
from app.api.v1.health import router as health_router
from app.api.v1.jd import router as jd_router
from app.api.v1.pipeline import router as pipeline_router
from app.config import PROJECT_ROOT, Settings, get_settings
from app.exceptions import register_exception_handlers

FRONTEND_DIR = PROJECT_ROOT / "frontend"


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Manage shared pooled HTTPX client across application startup and shutdown."""
    settings = get_settings()
    async with httpx.AsyncClient(
        timeout=settings.http_timeout_seconds,
        follow_redirects=True,
    ) as http_client:
        app.state.http_client = http_client
        yield


def create_app(settings: Settings | None = None) -> FastAPI:
    """Construct and configure the FastAPI application."""
    cfg = settings or get_settings()
    # Allow 1 MiB multipart framing overhead above the per-file byte limit
    max_body = cfg.max_upload_size_bytes + (1024 * 1024)

    application = FastAPI(
        title=cfg.app_name,
        version=cfg.app_version,
        description=(
            "Modular FastAPI backend for extracting Job Descriptions from LinkedIn and hiring "
            "platforms, and extracting text + structured data from PDF/Word documents with "
            "automatic OCR fallback for non-native (scanned/image) content."
        ),
        lifespan=lifespan,
        max_body_size=max_body,
    )

    register_exception_handlers(application)

    application.include_router(health_router)
    application.include_router(documents_router)
    application.include_router(cv_router)
    application.include_router(jd_router)
    application.include_router(pipeline_router)

    if FRONTEND_DIR.is_dir():
        application.frontend("/", directory=FRONTEND_DIR)

    return application


app = create_app()
