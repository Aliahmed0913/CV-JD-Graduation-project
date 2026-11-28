"""FastAPI dependency providers and reusable Annotated aliases."""

from functools import lru_cache
from typing import Annotated

import httpx
from fastapi import Depends, Request

from app.config import Settings, get_settings
from app.services.cv_extractor import CVExtractionService
from app.services.document_parser import DocumentParserService
from app.services.jd_extractor import JDExtractionService
from app.services.job_scraper import JobScraperService
from app.services.ocr import OCRService

SettingsDep = Annotated[Settings, Depends(get_settings)]


@lru_cache(maxsize=1)
def _cached_ocr_service(backend: str, tesseract_cmd: str | None) -> OCRService:
    return OCRService(backend_preference=backend, tesseract_cmd=tesseract_cmd)  # type: ignore[arg-type]


def get_ocr_service(settings: SettingsDep) -> OCRService:
    """Provide the shared lazy-initialized OCR engine."""
    normalized_backend = "rapidocr" if settings.ocr_backend == "auto" and not settings.tesseract_cmd else settings.ocr_backend
    return _cached_ocr_service(normalized_backend, settings.tesseract_cmd)


OCRServiceDep = Annotated[OCRService, Depends(get_ocr_service)]


def get_document_parser(settings: SettingsDep, ocr_service: OCRServiceDep) -> DocumentParserService:
    """Provide the PDF/DOCX/DOC parser with concurrency-bounded OCR support."""
    return DocumentParserService(
        ocr_service=ocr_service,
        max_upload_size_bytes=settings.max_upload_size_bytes,
        min_native_chars_per_page=settings.min_native_chars_per_page,
        pdf_ocr_render_scale=settings.pdf_ocr_render_scale,
    )


# Limit concurrent document parsing/OCR executions across upload routes
DocumentParserDep = Annotated[
    DocumentParserService,
    Depends(get_document_parser, max_concurrency=4),
]


def get_job_scraper(request: Request, settings: SettingsDep) -> JobScraperService:
    """Provide the async job posting scraper backed by the app's pooled HTTPX client."""
    shared_client: httpx.AsyncClient | None = getattr(request.app.state, "http_client", None)
    return JobScraperService(
        http_client=shared_client,
        timeout_seconds=settings.http_timeout_seconds,
        user_agent=settings.http_user_agent,
        allow_private_network_urls=settings.allow_private_network_urls,
    )


JobScraperDep = Annotated[JobScraperService, Depends(get_job_scraper)]


def get_cv_extractor(settings: SettingsDep) -> CVExtractionService:
    """Provide the structured CV extraction service."""
    return CVExtractionService(onet_data_dir=settings.onet_data_dir)


CVExtractorDep = Annotated[CVExtractionService, Depends(get_cv_extractor)]


def get_jd_extractor(settings: SettingsDep) -> JDExtractionService:
    """Provide the structured Job Description extraction service."""
    return JDExtractionService(onet_data_dir=settings.onet_data_dir)


JDExtractorDep = Annotated[JDExtractionService, Depends(get_jd_extractor)]
