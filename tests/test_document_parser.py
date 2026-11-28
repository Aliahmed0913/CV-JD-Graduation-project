"""Tests for PDF, DOCX, and DOC native text extraction and OCR fallback."""

from __future__ import annotations

import pytest

from app.dependencies import _cached_ocr_service
from app.exceptions import EmptyDocumentError, UnsupportedDocumentFormatError
from app.services.document_parser import DocumentParserService
from tests.conftest import (
    build_mixed_pdf_bytes,
    build_native_docx_bytes,
    build_native_pdf_bytes,
    build_scanned_docx_bytes,
    build_scanned_pdf_bytes,
)


@pytest.fixture(scope="module")
def parser_service() -> DocumentParserService:
    ocr = _cached_ocr_service("rapidocr", None)
    return DocumentParserService(ocr_service=ocr, pdf_ocr_render_scale=1.8)


def test_native_pdf_extracts_without_ocr(parser_service: DocumentParserService) -> None:
    payload = build_native_pdf_bytes(
        [
            "Sarah Connor",
            "Senior Python Backend Engineer",
            "Experience with FastAPI, PostgreSQL, and Docker.",
        ]
    )
    result = parser_service.parse_bytes(payload, "native_cv.pdf")

    assert result.file_format == "pdf"
    assert result.is_native_text is True
    assert result.ocr_applied is False
    assert result.ocr_engine is None
    assert result.pages_processed == 1
    assert result.pages[0].extraction_method == "native"
    assert "Sarah Connor" in result.text
    assert "FastAPI" in result.text


def test_scanned_non_native_pdf_uses_ocr_fallback(parser_service: DocumentParserService) -> None:
    payload = build_scanned_pdf_bytes(
        [
            "SCANNED RESUME DOCUMENT",
            "Python Developer FastAPI AWS",
            "Dublin Ireland",
        ]
    )
    result = parser_service.parse_bytes(payload, "scanned_cv.pdf")

    assert result.file_format == "pdf"
    assert result.is_native_text is False
    assert result.ocr_applied is True
    assert result.ocr_engine == "rapidocr"
    assert result.pages_processed == 1
    assert result.pages[0].extraction_method == "ocr"
    lowered = result.text.casefold()
    assert "scanned" in lowered
    assert "python" in lowered
    assert "fastapi" in lowered


def test_mixed_pdf_applies_ocr_only_to_scanned_pages(parser_service: DocumentParserService) -> None:
    payload = build_mixed_pdf_bytes(
        native_lines=["Page One Native Text", "Backend Engineering Summary"],
        scanned_lines=["Page Two Scanned Image", "Certified Cloud Architect"],
    )
    result = parser_service.parse_bytes(payload, "mixed.pdf")

    assert result.pages_processed == 2
    assert result.ocr_applied is True
    assert result.is_native_text is False
    assert result.pages[0].extraction_method == "native"
    assert result.pages[1].extraction_method == "ocr"
    assert "Page One Native Text" in result.text
    assert "Scanned" in result.text


def test_native_docx_preserves_reading_order_and_tables(parser_service: DocumentParserService) -> None:
    payload = build_native_docx_bytes(
        paragraphs=["Alex Morgan", "SKILLS"],
        table_rows=[["Python", "FastAPI"], ["PostgreSQL", "Docker"]],
    )
    result = parser_service.parse_bytes(payload, "resume.docx")

    assert result.file_format == "docx"
    assert result.is_native_text is True
    assert result.ocr_applied is False
    assert result.pages_processed is None
    assert "Alex Morgan" in result.text
    assert "Python | FastAPI" in result.text


def test_scanned_image_docx_uses_ocr_fallback(parser_service: DocumentParserService) -> None:
    payload = build_scanned_docx_bytes(
        [
            "IMAGE EMBEDDED WORD DOC",
            "Software Engineer Django SQL",
        ]
    )
    result = parser_service.parse_bytes(payload, "scanned_word.docx")

    assert result.file_format == "docx"
    assert result.is_native_text is False
    assert result.ocr_applied is True
    assert result.ocr_engine == "rapidocr"
    assert result.pages[0].extraction_method == "ocr"
    assert "python" in result.text.casefold() or "software" in result.text.casefold()
    assert "django" in result.text.casefold()


def test_legacy_rtf_doc_and_validation_errors(parser_service: DocumentParserService) -> None:
    rtf_bytes = b"{\\rtf1\\ansi Alex Johnson\\par Python Developer with FastAPI experience.}"
    doc_result = parser_service.parse_bytes(rtf_bytes, "legacy_resume.doc")
    assert doc_result.file_format == "doc"
    assert "Alex Johnson" in doc_result.text

    with pytest.raises(UnsupportedDocumentFormatError):
        parser_service.parse_bytes(b"plain text", "notes.txt")

    with pytest.raises(EmptyDocumentError):
        parser_service.parse_bytes(b"", "empty.pdf")
