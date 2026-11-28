"""PDF, DOCX, and DOC text extraction with automatic OCR fallback for non-native text."""

from __future__ import annotations

import io
import logging
import re
import zipfile
from pathlib import Path

import pypdfium2 as pdfium
from docx import Document as LoadDocx
from docx.document import Document as DocxDocument
from docx.table import Table
from docx.text.paragraph import Paragraph

from app.exceptions import (
    DocumentTooLargeError,
    EmptyDocumentError,
    UnsupportedDocumentFormatError,
)
from app.schemas.document import DocumentFormat, DocumentTextResponse, PageExtractionResult
from app.services.ocr import OCRService

logger = logging.getLogger(__name__)

SUPPORTED_EXTENSIONS: dict[str, DocumentFormat] = {
    ".pdf": "pdf",
    ".docx": "docx",
    ".doc": "doc",
}
CID_ARTIFACT_RE = re.compile(r"\(cid:\d+\)")
MULTI_BLANK_RE = re.compile(r"\n{3,}")
RTF_CONTROL_RE = re.compile(r"\\[a-z]+-?\d*\s?|[{}]|\\\n", re.I)
PRINTABLE_ASCII_RUN_RE = re.compile(rb"[\x20-\x7e\r\n\t]{20,}")


def normalize_extracted_text(text: str) -> str:
    """Normalize line endings, strip null bytes, and collapse excessive blank lines."""
    cleaned = text.replace("\x00", "").replace("\r\n", "\n").replace("\r", "\n")
    lines = [line.rstrip() for line in cleaned.split("\n")]
    joined = "\n".join(lines).strip()
    return MULTI_BLANK_RE.sub("\n\n", joined)


def _non_whitespace_count(text: str) -> int:
    return sum(1 for ch in text if not ch.isspace())


def _has_garbled_encoding(text: str) -> bool:
    if not text:
        return False
    if len(CID_ARTIFACT_RE.findall(text)) >= 3:
        return True
    replacement_count = text.count("\ufffd")
    return replacement_count > 0 and (replacement_count / max(len(text), 1)) > 0.15


def _pdf_page_has_images(page: pdfium.PdfPage) -> bool:
    """Check whether a PDF page contains embedded raster image objects (type == 3)."""
    try:
        return any(getattr(obj, "type", None) == 3 for obj in page.get_objects(max_depth=2))
    except Exception:
        return True


def _extract_table_rows(table: Table) -> list[str]:
    """Extract table text row-by-row while deduplicating merged Word cells."""
    row_lines: list[str] = []
    for row in table.rows:
        seen_tc_ids: set[int] = set()
        cells_text: list[str] = []
        for cell in row.cells:
            tc_id = id(cell._tc)
            if tc_id in seen_tc_ids:
                continue
            seen_tc_ids.add(tc_id)
            value = " ".join(part.strip() for part in (cell.text or "").splitlines() if part.strip())
            if value:
                cells_text.append(value)
        if cells_text:
            row_lines.append(" | ".join(cells_text))
    return row_lines


def _extract_docx_header_footer_lines(doc: DocxDocument) -> list[str]:
    """Extract unique header and footer lines where CVs often store contact details."""
    seen: set[str] = set()
    collected: list[str] = []
    for section in doc.sections:
        paragraphs = [*section.header.paragraphs, *section.footer.paragraphs]
        for paragraph in paragraphs:
            line = paragraph.text.strip()
            if line and line not in seen:
                seen.add(line)
                collected.append(line)
    return collected


def _extract_docx_body_lines(doc: DocxDocument) -> list[str]:
    """Iterate paragraphs and tables in true document reading order."""
    lines: list[str] = []
    for block in doc.iter_inner_content():
        if isinstance(block, Paragraph):
            text = block.text.strip()
            if text:
                lines.append(text)
        elif isinstance(block, Table):
            lines.extend(_extract_table_rows(block))
    return lines


def _extract_docx_image_blobs(doc: DocxDocument) -> list[bytes]:
    """Collect embedded raster images from a DOCX package for OCR fallback."""
    blobs: list[bytes] = []
    seen_partnames: set[str] = set()
    for rel in doc.part.rels.values():
        if rel.is_external or "image" not in rel.reltype:
            continue
        partname = str(getattr(rel.target_part, "partname", ""))
        if partname in seen_partnames:
            continue
        seen_partnames.add(partname)
        blob = getattr(rel.target_part, "blob", b"")
        if blob:
            blobs.append(blob)
    return blobs


class DocumentParserService:
    """Extracts text from PDF, DOCX, and DOC files with OCR fallback for non-native content."""

    def __init__(
        self,
        ocr_service: OCRService,
        *,
        max_upload_size_bytes: int = 20 * 1024 * 1024,
        min_native_chars_per_page: int = 25,
        pdf_ocr_render_scale: float = 2.5,
    ) -> None:
        self._ocr = ocr_service
        self._max_size = max_upload_size_bytes
        self._min_native_chars = min_native_chars_per_page
        self._render_scale = pdf_ocr_render_scale

    def parse_file_path(self, file_path: str | Path, *, force_ocr: bool = False) -> DocumentTextResponse:
        """Read a local PDF/DOCX/DOC file from disk and extract its text."""
        path = Path(file_path)
        if not path.is_file():
            raise EmptyDocumentError(f"Document not found: {path.name}")
        return self.parse_bytes(payload=path.read_bytes(), filename=path.name, force_ocr=force_ocr)

    def parse_bytes(
        self,
        payload: bytes,
        filename: str,
        *,
        force_ocr: bool = False,
        require_non_empty: bool = True,
    ) -> DocumentTextResponse:
        """Validate and parse raw uploaded bytes into native or OCR-extracted text."""
        suffix = Path(filename or "").suffix.casefold()
        file_format = SUPPORTED_EXTENSIONS.get(suffix)
        if file_format is None:
            raise UnsupportedDocumentFormatError(
                f"Unsupported file type '{suffix or 'unknown'}'. Supported formats: PDF (.pdf), Word (.docx, .doc).",
                details={"filename": filename, "supported_formats": list(SUPPORTED_EXTENSIONS)},
            )
        if not payload:
            raise EmptyDocumentError("The uploaded document is empty.", details={"filename": filename})
        if len(payload) > self._max_size:
            raise DocumentTooLargeError(
                f"Document exceeds maximum allowed size of {self._max_size} bytes.",
                details={"filename": filename, "size_bytes": len(payload), "max_bytes": self._max_size},
            )

        if file_format == "pdf":
            pages, pages_processed, warnings = self._parse_pdf(payload, force_ocr=force_ocr)
        elif file_format == "docx":
            pages, pages_processed, warnings = self._parse_docx(payload, force_ocr=force_ocr)
        else:
            pages, pages_processed, warnings = self._parse_legacy_doc(payload, force_ocr=force_ocr)

        combined_text = normalize_extracted_text("\n\n".join(p.text for p in pages if p.text.strip()))
        if require_non_empty and not combined_text:
            raise EmptyDocumentError(
                "No readable text could be extracted from the document (native or OCR).",
                details={"filename": filename, "warnings": warnings},
            )

        ocr_applied = any(p.extraction_method in {"ocr", "hybrid"} for p in pages)
        is_native_text = bool(combined_text) and not ocr_applied
        words = combined_text.split()
        return DocumentTextResponse(
            filename=filename,
            file_format=file_format,
            text=combined_text,
            is_native_text=is_native_text,
            ocr_applied=ocr_applied,
            ocr_engine=self._ocr.engine_name if ocr_applied else None,
            pages_processed=pages_processed,
            character_count=len(combined_text),
            word_count=len(words),
            pages=pages,
            warnings=warnings,
        )

    def _parse_pdf(
        self,
        payload: bytes,
        *,
        force_ocr: bool,
    ) -> tuple[list[PageExtractionResult], int, list[str]]:
        warnings: list[str] = []
        pages: list[PageExtractionResult] = []
        try:
            pdf = pdfium.PdfDocument(payload)
        except Exception as exc:
            raise EmptyDocumentError(f"Invalid or corrupted PDF file: {exc}") from exc

        try:
            page_count = len(pdf)
            for idx in range(page_count):
                page = pdf[idx]
                page_result = self._extract_single_pdf_page(
                    page=page,
                    page_number=idx + 1,
                    force_ocr=force_ocr,
                    warnings=warnings,
                )
                pages.append(page_result)
        finally:
            pdf.close()

        return pages, page_count, warnings

    def _extract_single_pdf_page(
        self,
        *,
        page: pdfium.PdfPage,
        page_number: int,
        force_ocr: bool,
        warnings: list[str],
    ) -> PageExtractionResult:
        textpage = page.get_textpage()
        try:
            raw_native = textpage.get_text_bounded() or ""
        finally:
            textpage.close()

        native_text = normalize_extracted_text(raw_native)
        needs_ocr = force_ocr or self._should_ocr_pdf_page(page, native_text)
        if not needs_ocr:
            return PageExtractionResult(
                page_number=page_number,
                text=native_text,
                extraction_method="native",
                character_count=len(native_text),
            )

        ocr_text = self._ocr_pdf_page(page, page_number=page_number, warnings=warnings)
        if native_text and ocr_text and not force_ocr and not _has_garbled_encoding(native_text):
            merged = normalize_extracted_text(f"{native_text}\n{ocr_text}")
            return PageExtractionResult(
                page_number=page_number,
                text=merged,
                extraction_method="hybrid",
                character_count=len(merged),
            )

        final_text = ocr_text or native_text
        method = "ocr" if ocr_text else "native"
        if not final_text:
            warnings.append(f"No readable text extracted from PDF page {page_number}.")
        return PageExtractionResult(
            page_number=page_number,
            text=final_text,
            extraction_method=method,
            character_count=len(final_text),
        )

    def _should_ocr_pdf_page(self, page: pdfium.PdfPage, native_text: str) -> bool:
        if not native_text:
            return True
        if _has_garbled_encoding(native_text):
            return True
        if _non_whitespace_count(native_text) < self._min_native_chars:
            return _pdf_page_has_images(page)
        return False

    def _ocr_pdf_page(self, page: pdfium.PdfPage, *, page_number: int, warnings: list[str]) -> str:
        try:
            bitmap = page.render(scale=self._render_scale)
            try:
                pil_image = bitmap.to_pil().copy()
            finally:
                bitmap.close()
            raw_ocr = self._ocr.extract_text_from_image(pil_image)
            return normalize_extracted_text(raw_ocr)
        except Exception as exc:
            logger.warning("OCR failed on PDF page %d: %s", page_number, exc)
            warnings.append(f"OCR failed on PDF page {page_number}: {exc}")
            return ""

    def _parse_docx(
        self,
        payload: bytes,
        *,
        force_ocr: bool,
    ) -> tuple[list[PageExtractionResult], None, list[str]]:
        warnings: list[str] = []
        try:
            doc = LoadDocx(io.BytesIO(payload))
        except Exception as exc:
            raise EmptyDocumentError(f"Invalid or corrupted DOCX file: {exc}") from exc

        header_lines = _extract_docx_header_footer_lines(doc)
        body_lines = _extract_docx_body_lines(doc)
        native_text = normalize_extracted_text("\n".join([*header_lines, *body_lines]))
        image_blobs = _extract_docx_image_blobs(doc)

        needs_ocr = force_ocr or (
            _non_whitespace_count(native_text) < self._min_native_chars and bool(image_blobs)
        )
        if not needs_ocr:
            return (
                [
                    PageExtractionResult(
                        page_number=1,
                        text=native_text,
                        extraction_method="native",
                        character_count=len(native_text),
                    )
                ],
                None,
                warnings,
            )

        ocr_chunks = self._ocr_image_blobs(image_blobs, warnings=warnings)
        ocr_text = normalize_extracted_text("\n\n".join(ocr_chunks))
        if native_text and ocr_text and not force_ocr:
            combined = normalize_extracted_text(f"{native_text}\n\n{ocr_text}")
            method = "hybrid"
        elif ocr_text:
            combined = ocr_text
            method = "ocr"
        else:
            combined = native_text
            method = "native"

        return (
            [
                PageExtractionResult(
                    page_number=1,
                    text=combined,
                    extraction_method=method,
                    character_count=len(combined),
                )
            ],
            None,
            warnings,
        )

    def _ocr_image_blobs(self, blobs: list[bytes], *, warnings: list[str]) -> list[str]:
        chunks: list[str] = []
        for index, blob in enumerate(blobs, start=1):
            try:
                text = self._ocr.extract_text_from_image(blob)
                if text.strip():
                    chunks.append(text.strip())
            except Exception as exc:
                logger.warning("OCR failed on embedded DOCX image %d: %s", index, exc)
                warnings.append(f"OCR failed on embedded image {index}: {exc}")
        return chunks

    def _parse_legacy_doc(
        self,
        payload: bytes,
        *,
        force_ocr: bool,
    ) -> tuple[list[PageExtractionResult], None, list[str]]:
        """Extract text from legacy .doc files (OOXML-in-disguise, RTF, or OLE2 binary streams)."""
        if zipfile.is_zipfile(io.BytesIO(payload)):
            return self._parse_docx(payload, force_ocr=force_ocr)

        warnings = ["Legacy .doc format detected; convert to .docx or .pdf for richest layout fidelity."]
        if payload.lstrip().startswith(b"{\\rtf"):
            decoded = payload.decode("latin-1", errors="ignore")
            plain = normalize_extracted_text(RTF_CONTROL_RE.sub(" ", decoded))
            return (
                [
                    PageExtractionResult(
                        page_number=1,
                        text=plain,
                        extraction_method="native",
                        character_count=len(plain),
                    )
                ],
                None,
                warnings,
            )

        extracted = self._extract_ole_doc_strings(payload)
        return (
            [
                PageExtractionResult(
                    page_number=1,
                    text=extracted,
                    extraction_method="native",
                    character_count=len(extracted),
                )
            ],
            None,
            warnings,
        )

    @staticmethod
    def _extract_ole_doc_strings(payload: bytes) -> str:
        utf16_runs = re.findall(rb"(?:[\x20-\x7e\r\n\t]\x00){15,}", payload)
        decoded_utf16 = [chunk.decode("utf-16le", errors="ignore") for chunk in utf16_runs]
        ascii_runs = [
            chunk.decode("latin-1", errors="ignore")
            for chunk in PRINTABLE_ASCII_RUN_RE.findall(payload)
        ]
        noise_tokens = ("Microsoft Word", "Word.Document", "Normal.dot", "Root Entry", "CompObj")
        lines = [
            segment.strip()
            for segment in [*decoded_utf16, *ascii_runs]
            if segment.strip() and not any(tok in segment for tok in noise_tokens)
        ]
        return normalize_extracted_text("\n".join(lines))
