"""Application settings loaded from environment variables or .env."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Typed runtime configuration for document parsing, OCR, and job scraping."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "CV & Job Description Extraction API"
    app_version: str = "1.0.0"
    api_v1_prefix: str = "/api/v1"
    debug: bool = False

    # Upload & body limits (default: 20 MiB)
    max_upload_size_bytes: int = Field(default=20 * 1024 * 1024, ge=1024)
    min_native_chars_per_page: int = Field(
        default=25,
        ge=1,
        description="Minimum non-whitespace characters on a PDF page before OCR fallback runs.",
    )
    pdf_ocr_render_scale: float = Field(
        default=1.8,
        ge=1.0,
        le=4.0,
        description="Render scale (~130 DPI at 1.8x) when rasterizing non-native PDF pages for OCR.",
    )

    # OCR engine settings
    ocr_backend: Literal["auto", "rapidocr", "tesseract"] = "auto"
    tesseract_cmd: str | None = None
    ocr_max_concurrency: int = Field(default=2, ge=1, le=16)

    # Job platform HTTP scraping settings
    http_timeout_seconds: float = Field(default=15.0, ge=1.0, le=60.0)
    http_user_agent: str = (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    )
    allow_private_network_urls: bool = False

    # Optional O*NET vocabulary directory
    onet_data_dir: Path = PROJECT_ROOT / "data" / "onet_processed"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
