"""PDF and DOCX text extraction with optional OCR for image-only PDF pages."""
import logging

try:
    from config import TESSERACT_CMD, POPPLER_PATH
except ImportError:
    TESSERACT_CMD = None
    POPPLER_PATH = None

logger = logging.getLogger(__name__)

def extract_text_from_pdf(file_path, extraction_warnings=None):
    """Extract PDF text and append OCR limitations to an optional warning list."""
    warnings = extraction_warnings if extraction_warnings is not None else []
    text_parts = []

    try:
        import pdfplumber

        with pdfplumber.open(file_path) as pdf:
            for page_num, page in enumerate(pdf.pages):
                page_text = page.extract_text() or ""

                if not page_text.strip():
                    try:
                        convert_kwargs = {
                            "first_page": page_num + 1,
                            "last_page": page_num + 1,
                        }
                        from pdf2image import convert_from_path
                        import pytesseract
                        if TESSERACT_CMD:
                            pytesseract.pytesseract.tesseract_cmd = TESSERACT_CMD
                        if POPPLER_PATH:
                            convert_kwargs["poppler_path"] = POPPLER_PATH

                        images = convert_from_path(file_path, **convert_kwargs)
                        if images:
                            page_text = pytesseract.image_to_string(images[0]) or ""
                    except Exception as exc:
                        logger.warning("OCR fallback failed for %s page %s: %s", file_path, page_num + 1, exc)
                        warnings.append(f"OCR failed on PDF page {page_num + 1}: {exc}")
                        page_text = ""

                    if not page_text.strip() and not any(
                        warning.startswith(f"OCR failed on PDF page {page_num + 1}:") for warning in warnings
                    ):
                        warnings.append(f"No readable text was extracted from PDF page {page_num + 1}.")

                text_parts.append(page_text)
    except Exception as exc:
        logger.warning("Unable to extract text from PDF %s: %s", file_path, exc)
        warnings.append(f"Unable to extract PDF text: {exc}")
        return ""

    return "\n".join(text_parts)


def extract_text_from_docx(file_path):
    from docx import Document
    doc = Document(file_path)
    text_parts = []
    for paragraph in doc.paragraphs:
        if paragraph.text.strip():
            text_parts.append(paragraph.text.strip())

    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                cell_text = (cell.text or "").strip()
                if cell_text.strip():
                    text_parts.append(cell_text)

    return "\n".join(text_parts)
