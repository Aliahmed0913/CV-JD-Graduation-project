"""CV file upload and structured resume extraction endpoint."""

from typing import Annotated

from asyncer import asyncify
from fastapi import APIRouter, File, Query, UploadFile

from app.dependencies import CVExtractorDep, DocumentParserDep
from app.schemas.cv import CVExtractionResponse
from app.schemas.document import DocumentExtractionSummary

router = APIRouter(prefix="/api/v1/cv", tags=["CV Extraction"])


def _parse_and_extract_cv(
    payload: bytes,
    filename: str,
    force_ocr: bool,
    document_parser: DocumentParserDep,
    cv_extractor: CVExtractorDep,
) -> CVExtractionResponse:
    parsed_doc = document_parser.parse_bytes(
        payload=payload,
        filename=filename,
        force_ocr=force_ocr,
    )
    structured = cv_extractor.extract(
        parsed_doc.text,
        pages_processed=parsed_doc.pages_processed,
        extraction_warnings=parsed_doc.warnings,
    )
    summary = DocumentExtractionSummary(
        filename=parsed_doc.filename,
        file_format=parsed_doc.file_format,
        is_native_text=parsed_doc.is_native_text,
        ocr_applied=parsed_doc.ocr_applied,
        ocr_engine=parsed_doc.ocr_engine,
        pages_processed=parsed_doc.pages_processed,
        character_count=parsed_doc.character_count,
        word_count=parsed_doc.word_count,
    )
    return CVExtractionResponse(
        document=summary,
        raw_text=parsed_doc.text,
        structured_cv=structured,
    )


@router.post(
    "/extract",
    summary="Extract raw text and structured CV JSON from PDF or Word resume",
)
async def extract_cv_endpoint(
    file: Annotated[
        UploadFile,
        File(description="Candidate CV in PDF (.pdf), DOCX (.docx), or DOC (.doc) format."),
    ],
    document_parser: DocumentParserDep,
    cv_extractor: CVExtractorDep,
    force_ocr: Annotated[
        bool,
        Query(description="Force OCR rasterization on every page/image."),
    ] = False,
) -> CVExtractionResponse:
    """Parse an uploaded CV (native text or OCR fallback) into the project's CV JSON contract."""
    payload = await file.read()
    filename = file.filename or "candidate_cv"
    return await asyncify(_parse_and_extract_cv)(
        payload=payload,
        filename=filename,
        force_ocr=force_ocr,
        document_parser=document_parser,
        cv_extractor=cv_extractor,
    )
