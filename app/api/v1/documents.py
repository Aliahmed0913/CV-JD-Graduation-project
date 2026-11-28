"""Document text extraction endpoints for PDF, DOCX, and DOC with OCR fallback."""

from typing import Annotated

from asyncer import asyncify
from fastapi import APIRouter, File, Query, UploadFile

from app.dependencies import DocumentParserDep
from app.schemas.document import DocumentTextResponse

router = APIRouter(prefix="/api/v1/documents", tags=["Document Text Extraction"])


@router.post(
    "/extract-text",
    summary="Extract text from PDF or Word document with OCR fallback",
)
async def extract_document_text(
    file: Annotated[
        UploadFile,
        File(description="PDF (.pdf) or Word (.docx, .doc) document to extract text from."),
    ],
    document_parser: DocumentParserDep,
    force_ocr: Annotated[
        bool,
        Query(description="Force OCR even when native embedded text is detected."),
    ] = False,
) -> DocumentTextResponse:
    """Extract clean text from native PDFs/Word docs and run OCR automatically on non-native pages."""
    payload = await file.read()
    filename = file.filename or "uploaded_document"
    return await asyncify(document_parser.parse_bytes)(
        payload=payload,
        filename=filename,
        force_ocr=force_ocr,
    )
