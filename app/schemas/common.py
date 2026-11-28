"""Shared Pydantic models for metadata, health status, and error envelopes."""

from typing import Literal

from pydantic import BaseModel, Field


class ExtractionMetadata(BaseModel):
    """Contract-compatible metadata block attached to structured CV and JD outputs."""

    document_language: str | None = None
    pages_processed: int | None = None
    extraction_warnings: list[str] = Field(default_factory=list)


class ErrorDetail(BaseModel):
    """Structured API error body."""

    code: str
    message: str
    details: dict[str, object] = Field(default_factory=dict)


class ErrorResponse(BaseModel):
    """Top-level error response envelope."""

    error: ErrorDetail


class HealthResponse(BaseModel):
    """Service readiness and capability summary."""

    status: Literal["ok"] = "ok"
    service: str
    version: str
    supported_document_formats: list[str]
    ocr_available: bool
    ocr_engine: str | None = None
