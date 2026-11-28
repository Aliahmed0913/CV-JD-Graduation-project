"""Domain exceptions and FastAPI exception handlers."""

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse


class ExtractionAppError(Exception):
    """Base error for predictable domain failures."""

    status_code: int = status.HTTP_400_BAD_REQUEST
    error_code: str = "extraction_error"

    def __init__(self, message: str, *, details: dict[str, object] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or {}


class UnsupportedDocumentFormatError(ExtractionAppError):
    """Raised when an uploaded file extension or MIME type is unsupported."""

    status_code = status.HTTP_415_UNSUPPORTED_MEDIA_TYPE
    error_code = "unsupported_document_format"


class EmptyDocumentError(ExtractionAppError):
    """Raised when an uploaded document or text input contains no readable text."""

    status_code = status.HTTP_422_UNPROCESSABLE_CONTENT
    error_code = "empty_document"


class DocumentTooLargeError(ExtractionAppError):
    """Raised when an uploaded document exceeds configured size limits."""

    status_code = status.HTTP_413_CONTENT_TOO_LARGE
    error_code = "document_too_large"


class InvalidJobUrlError(ExtractionAppError):
    """Raised when a job URL is malformed or points to a disallowed private address."""

    status_code = status.HTTP_422_UNPROCESSABLE_CONTENT
    error_code = "invalid_job_url"


class PlatformAccessBlockedError(ExtractionAppError):
    """Raised when a hiring platform blocks unauthenticated server fetching."""

    status_code = status.HTTP_502_BAD_GATEWAY
    error_code = "platform_access_blocked"


def register_exception_handlers(app: FastAPI) -> None:
    """Attach structured JSON error handlers for domain exceptions."""

    @app.exception_handler(ExtractionAppError)
    async def handle_extraction_error(_request: Request, exc: ExtractionAppError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": {
                    "code": exc.error_code,
                    "message": exc.message,
                    "details": exc.details,
                }
            },
        )
