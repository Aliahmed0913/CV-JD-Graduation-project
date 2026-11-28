"""Health and OCR capability inspection endpoint."""

from fastapi import APIRouter

from app.dependencies import OCRServiceDep, SettingsDep
from app.schemas.common import HealthResponse
from app.services.document_parser import SUPPORTED_EXTENSIONS

router = APIRouter(prefix="/api/v1/health", tags=["Health"])


@router.get("", summary="Check API health and OCR readiness")
def get_health(settings: SettingsDep, ocr_service: OCRServiceDep) -> HealthResponse:
    """Return service status, supported file extensions, and active OCR engine."""
    return HealthResponse(
        status="ok",
        service=settings.app_name,
        version=settings.app_version,
        supported_document_formats=sorted(SUPPORTED_EXTENSIONS.keys()),
        ocr_available=ocr_service.is_available,
        ocr_engine=ocr_service.engine_name,
    )
