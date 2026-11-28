"""Exported Pydantic schemas for the CV & JD Extraction API."""

from app.schemas.common import ErrorResponse, ExtractionMetadata, HealthResponse
from app.schemas.cv import CVData, CVExtractionResponse
from app.schemas.document import (
    DocumentExtractionSummary,
    DocumentTextResponse,
    PageExtractionResult,
)
from app.schemas.jd import JDData, JDExtractionResponse, JDExtractRequest, JobSourceInfo

__all__ = [
    "CVData",
    "CVExtractionResponse",
    "DocumentExtractionSummary",
    "DocumentTextResponse",
    "ErrorResponse",
    "ExtractionMetadata",
    "HealthResponse",
    "JDData",
    "JDExtractRequest",
    "JDExtractionResponse",
    "JobSourceInfo",
    "PageExtractionResult",
]
