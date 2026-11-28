"""Job Description extraction endpoints from LinkedIn/hiring platform URLs, text, HTML, or files."""

from typing import Annotated

from asyncer import asyncify
from fastapi import APIRouter, File, Query, UploadFile

from app.dependencies import DocumentParserDep, JDExtractorDep, JobScraperDep
from app.schemas.jd import JDExtractionResponse, JDExtractRequest, JobSourceInfo
from app.services.job_scraper import ScrapedJobPosting

router = APIRouter(prefix="/api/v1/jd", tags=["Job Description Extraction"])


@router.post(
    "/extract",
    summary="Extract job description from a LinkedIn/hiring platform URL, text, or HTML",
)
async def extract_jd_endpoint(
    request: JDExtractRequest,
    job_scraper: JobScraperDep,
    jd_extractor: JDExtractorDep,
) -> JDExtractionResponse:
    """Fetch a public job posting URL (or parse supplied text/HTML) and extract structured JD data."""
    posting = await job_scraper.resolve_job_input(
        url=str(request.url) if request.url else None,
        text=request.text,
        html=request.html,
    )
    return await asyncify(jd_extractor.extract_from_posting)(posting)


def _parse_and_extract_jd_file(
    payload: bytes,
    filename: str,
    force_ocr: bool,
    document_parser: DocumentParserDep,
    jd_extractor: JDExtractorDep,
) -> JDExtractionResponse:
    parsed_doc = document_parser.parse_bytes(
        payload=payload,
        filename=filename,
        force_ocr=force_ocr,
    )
    posting = ScrapedJobPosting(
        text=parsed_doc.text,
        source=JobSourceInfo(source_type="file"),
        warnings=parsed_doc.warnings,
    )
    return jd_extractor.extract_from_posting(posting, pages_processed=parsed_doc.pages_processed)


@router.post(
    "/extract-file",
    summary="Extract job description from an uploaded PDF or Word document",
)
async def extract_jd_file_endpoint(
    file: Annotated[
        UploadFile,
        File(description="Job description document in PDF (.pdf), DOCX (.docx), or DOC (.doc) format."),
    ],
    document_parser: DocumentParserDep,
    jd_extractor: JDExtractorDep,
    force_ocr: Annotated[
        bool,
        Query(description="Force OCR even if native text exists."),
    ] = False,
) -> JDExtractionResponse:
    """Extract text (native or OCR) and structured JD fields from an uploaded document."""
    payload = await file.read()
    filename = file.filename or "job_description"
    return await asyncify(_parse_and_extract_jd_file)(
        payload=payload,
        filename=filename,
        force_ocr=force_ocr,
        document_parser=document_parser,
        jd_extractor=jd_extractor,
    )
