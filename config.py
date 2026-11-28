import os
import shutil

DEFAULT_TESSERACT_CMD = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
TESSERACT_CMD = (
    os.environ.get("TESSERACT_CMD")
    or shutil.which("tesseract")
    or DEFAULT_TESSERACT_CMD
)

POPPLER_PATH = os.environ.get("POPPLER_PATH")
if not POPPLER_PATH:
    poppler_bin = shutil.which("pdftoppm") or shutil.which("pdfinfo")
    POPPLER_PATH = os.path.dirname(poppler_bin) if poppler_bin else None

# Keep OCR fallback optional so the app can still work in environments without
# a Windows-only installation path.
if os.name == "nt" and not TESSERACT_CMD:
    TESSERACT_CMD = DEFAULT_TESSERACT_CMD
