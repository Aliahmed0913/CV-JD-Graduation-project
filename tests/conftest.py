"""Shared pytest fixtures for synthetic native/scanned PDFs, Word docs, and FastAPI TestClient."""

from __future__ import annotations

import io
from collections.abc import Iterator
from pathlib import Path

import httpx
import pytest
from docx import Document as CreateDocx
from docx.shared import Inches
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.pagesizes import letter
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from app.main import create_app

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def render_text_image_png(lines: list[str], *, width: int = 800, height: int = 420) -> bytes:
    """Render high-contrast text lines onto a PNG image (zero native text layer)."""
    image = Image.new("RGB", (width, height), color=(255, 255, 255))
    draw = ImageDraw.Draw(image)
    try:
        font = ImageFont.truetype("arial.ttf", size=28)
    except OSError:
        font = ImageFont.load_default(size=24)

    y_pos = 40
    for line in lines:
        draw.text((40, y_pos), line, fill=(0, 0, 0), font=font)
        y_pos += 44

    buf = io.BytesIO()
    image.save(buf, format="PNG")
    return buf.getvalue()


def build_native_pdf_bytes(lines: list[str]) -> bytes:
    """Create a genuine text-native PDF document in memory."""
    buf = io.BytesIO()
    pdf = canvas.Canvas(buf, pagesize=letter)
    pdf.setFont("Helvetica", 12)
    y_pos = 730
    for line in lines:
        pdf.drawString(54, y_pos, line)
        y_pos -= 20
    pdf.showPage()
    pdf.save()
    return buf.getvalue()


def build_scanned_pdf_bytes(lines: list[str]) -> bytes:
    """Create an image-only (scanned/non-native) PDF containing zero native text glyphs."""
    png_bytes = render_text_image_png(lines)
    buf = io.BytesIO()
    pdf = canvas.Canvas(buf, pagesize=letter)
    img_reader = ImageReader(io.BytesIO(png_bytes))
    pdf.drawImage(img_reader, 18, 250, width=576, height=384)
    pdf.showPage()
    pdf.save()
    return buf.getvalue()


def build_mixed_pdf_bytes(native_lines: list[str], scanned_lines: list[str]) -> bytes:
    """Create a 2-page PDF where page 1 is native text and page 2 is a scanned image."""
    png_bytes = render_text_image_png(scanned_lines)
    buf = io.BytesIO()
    pdf = canvas.Canvas(buf, pagesize=letter)

    pdf.setFont("Helvetica", 12)
    y_pos = 730
    for line in native_lines:
        pdf.drawString(54, y_pos, line)
        y_pos -= 20
    pdf.showPage()

    img_reader = ImageReader(io.BytesIO(png_bytes))
    pdf.drawImage(img_reader, 18, 250, width=576, height=384)
    pdf.showPage()
    pdf.save()
    return buf.getvalue()


def build_native_docx_bytes(paragraphs: list[str], table_rows: list[list[str]] | None = None) -> bytes:
    """Create a native Word .docx file with optional table rows."""
    doc = CreateDocx()
    for text in paragraphs:
        doc.add_paragraph(text)
    if table_rows:
        col_count = max(len(r) for r in table_rows)
        table = doc.add_table(rows=len(table_rows), cols=col_count)
        for r_idx, row in enumerate(table_rows):
            for c_idx, val in enumerate(row):
                table.cell(r_idx, c_idx).text = val
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def build_scanned_docx_bytes(lines: list[str]) -> bytes:
    """Create an image-only Word .docx file with zero native paragraph text."""
    png_bytes = render_text_image_png(lines)
    doc = CreateDocx()
    doc.add_picture(io.BytesIO(png_bytes), width=Inches(6.0))
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


@pytest.fixture(scope="module")
def api_client() -> Iterator[TestClient]:
    """Provide a deterministic, offline-safe FastAPI TestClient."""
    app = create_app()

    def offline_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, text="Simulated offline rate limit in test suite")

    with TestClient(app) as client:
        app.state.http_client = httpx.AsyncClient(transport=httpx.MockTransport(offline_handler))
        yield client


@pytest.fixture(scope="session")
def sample_linkedin_jd_text() -> str:
    """Load the checked-in LinkedIn Python Application Engineer sample job post."""
    path = PROJECT_ROOT / "samples" / "linkedin_python_engineer_jd.txt"
    return path.read_text(encoding="utf-8")
