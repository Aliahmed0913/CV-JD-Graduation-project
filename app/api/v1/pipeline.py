"""Combined CV + Job Description extraction endpoint for the graduation project pipeline."""

from typing import Annotated

from asyncer import asyncify
from fastapi import APIRouter, File, Form, UploadFile
from pydantic import BaseModel, HttpUrl

from app.api.v1.cv import _parse_and_extract_cv
from app.dependencies import CVExtractorDep, DocumentParserDep, JDExtractorDep, JobScraperDep
from app.exceptions import EmptyDocumentError
from app.schemas.cv import CVExtractionResponse
from app.schemas.jd import JDExtractionResponse

router = APIRouter(prefix="/api/v1/extractions", tags=["Combined CV & JD Pipeline"])


class CombinedExtractionResponse(BaseModel):
    """Unified response returning both CV and JD extraction outputs."""

    cv: CVExtractionResponse
    jd: JDExtractionResponse


@router.post(
    "/cv-jd",
    summary="Extract both an uploaded CV file and a Job Description (URL or text) in one request",
)
async def extract_cv_and_jd(
    cv_file: Annotated[
        UploadFile,
        File(description="Candidate CV file (.pdf, .docx, or .doc)."),
    ],
    document_parser: DocumentParserDep,
    cv_extractor: CVExtractorDep,
    job_scraper: JobScraperDep,
    jd_extractor: JDExtractorDep,
    jd_url: Annotated[
        HttpUrl | None,
        Form(description="LinkedIn or hiring platform job URL."),
    ] = None,
    jd_text: Annotated[
        str | None,
        Form(description="Copied job description text (or fallback text if URL requires login)."),
    ] = None,
    force_ocr: Annotated[
        bool,
        Form(description="Force OCR on the uploaded CV document."),
    ] = False,
) -> CombinedExtractionResponse:
    """Process a candidate CV document alongside a job URL or text for downstream matching."""
    if jd_url is None and not (jd_text and jd_text.strip()):
        raise EmptyDocumentError("Provide at least one of 'jd_url' or 'jd_text' alongside 'cv_file'.")

    cv_bytes = await cv_file.read()
    cv_filename = cv_file.filename or "candidate_cv"

    posting = await job_scraper.resolve_job_input(
        url=str(jd_url) if jd_url else None,
        text=jd_text,
    )
    cv_response = await asyncify(_parse_and_extract_cv)(
        payload=cv_bytes,
        filename=cv_filename,
        force_ocr=force_ocr,
        document_parser=document_parser,
        cv_extractor=cv_extractor,
    )
    jd_response = await asyncify(jd_extractor.extract_from_posting)(posting)
    return CombinedExtractionResponse(cv=cv_response, jd=jd_response)
