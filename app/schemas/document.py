"""Pydantic schemas for PDF and Word document text extraction."""

from typing import Literal

from pydantic import BaseModel, Field

DocumentFormat = Literal["pdf", "docx", "doc"]
PageExtractionMethod = Literal["native", "ocr", "hybrid"]


class PageExtractionResult(BaseModel):
    """Extracted text and method used for a single page or document section."""

    page_number: int = Field(ge=1)
    text: str
    extraction_method: PageExtractionMethod
    character_count: int = Field(ge=0)


class DocumentExtractionSummary(BaseModel):
    """Compact summary of how a document's text was obtained."""

    filename: str
    file_format: DocumentFormat
    is_native_text: bool
    ocr_applied: bool
    ocr_engine: str | None = None
    pages_processed: int | None = None
    character_count: int = Field(ge=0)
    word_count: int = Field(ge=0)


class DocumentTextResponse(DocumentExtractionSummary):
    """Full response for PDF/DOCX/DOC text extraction with native vs. OCR breakdown."""

    text: str
    pages: list[PageExtractionResult] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
