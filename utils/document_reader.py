"""Read uploaded or local PDF/DOCX documents using this project's parser."""
from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any

from pdf_parser import extract_text_from_docx, extract_text_from_pdf


def read_uploaded_document(uploaded_file: Any) -> dict[str, Any]:
    if isinstance(uploaded_file, (str, Path)):
        source_path = Path(uploaded_file)
        filename = source_path.name
        suffix = source_path.suffix.casefold()
        if suffix not in {".pdf", ".docx"}:
            raise ValueError("Supported file types are PDF and DOCX.")
        if not source_path.is_file() or source_path.stat().st_size == 0:
            raise ValueError("The uploaded document is empty or unavailable.")
        temp_path = source_path
        cleanup = False
    else:
        filename = getattr(uploaded_file, "name", "uploaded_document")
        suffix = Path(filename).suffix.casefold()
        if suffix not in {".pdf", ".docx"}:
            raise ValueError("Supported file types are PDF and DOCX.")

        payload = uploaded_file.getvalue() if hasattr(uploaded_file, "getvalue") else uploaded_file.read()
        if not payload:
            raise ValueError("The uploaded document is empty.")

        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as temp:
            temp.write(payload)
            temp_path = Path(temp.name)
        cleanup = True

    try:
        if suffix == ".pdf":
            parser_warnings: list[str] = []
            extracted_text = extract_text_from_pdf(str(temp_path), extraction_warnings=parser_warnings)
            try:
                import pdfplumber
                with pdfplumber.open(str(temp_path)) as pdf:
                    pages_processed = len(pdf.pages)
            except Exception:
                pages_processed = None
        else:
            extracted_text = extract_text_from_docx(str(temp_path))
            pages_processed = None  # DOCX files do not store a reliable page count.
    finally:
        try:
            if cleanup:
                temp_path.unlink(missing_ok=True)
        except OSError:
            pass

    warnings: list[str] = []
    if suffix == ".pdf":
        warnings.extend(parser_warnings)
    if not extracted_text or not extracted_text.strip():
        warnings.append("No readable text was extracted. The PDF may be scanned; OCR requires Tesseract and Poppler.")
    if suffix == ".docx":
        warnings.append("pages_processed is null because DOCX does not provide a reliable page count.")
    return {
        "text": extracted_text,
        "pages_processed": pages_processed,
        "extraction_warnings": warnings,
        "filename": filename,
    }
