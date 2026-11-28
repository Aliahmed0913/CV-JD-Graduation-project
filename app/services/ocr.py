"""OCR engine abstraction supporting pure-Python RapidOCR and optional Tesseract."""

from __future__ import annotations

import gc
import importlib.util
import io
import logging
import shutil
import threading
from collections.abc import Callable
from typing import Literal, Protocol

import numpy as np
from PIL import Image, ImageOps

logger = logging.getLogger(__name__)

MAX_OCR_IMAGE_DIMENSION = 1024


def _trim_whitespace_margins(image: Image.Image, padding: int = 24) -> Image.Image:
    """Crop surrounding blank white margins so OCR focuses compute and RAM on text regions."""
    inverted = ImageOps.invert(image.convert("L"))
    bbox = inverted.getbbox()
    if bbox is None:
        return image
    left = max(0, bbox[0] - padding)
    top = max(0, bbox[1] - padding)
    right = min(image.width, bbox[2] + padding)
    bottom = min(image.height, bbox[3] + padding)
    return image.crop((left, top, right, bottom))


class OCREngineProtocol(Protocol):
    """Protocol implemented by pluggable OCR backends."""

    name: str

    def extract_text(self, image: Image.Image) -> str:
        raise NotImplementedError


class RapidOCRBackend:
    """Zero-system-dependency ONNX OCR backend powered by rapidocr-onnxruntime."""

    name = "rapidocr"

    def __init__(self) -> None:
        from rapidocr_onnxruntime import RapidOCR

        self._engine = RapidOCR(
            intra_op_num_threads=2,
            inter_op_num_threads=1,
            max_side_len=1024,
            det_limit_side_len=640,
            det_limit_type="max",
            use_cls=False,
        )
        self._lock = threading.Lock()

    def extract_text(self, image: Image.Image) -> str:
        rgb_image = _trim_whitespace_margins(image.convert("RGB"))
        if max(rgb_image.size) > MAX_OCR_IMAGE_DIMENSION:
            rgb_image.thumbnail((MAX_OCR_IMAGE_DIMENSION, MAX_OCR_IMAGE_DIMENSION))
        array = np.asarray(rgb_image)
        with self._lock:
            result, _ = self._engine(array)
        gc.collect()
        if not result:
            return ""
        lines = [str(item[1]).strip() for item in result if len(item) >= 2 and str(item[1]).strip()]
        return "\n".join(lines)


class TesseractOCRBackend:
    """Optional Tesseract OCR backend when pytesseract and the binary are installed."""

    name = "tesseract"

    def __init__(self, tesseract_cmd: str | None = None) -> None:
        import pytesseract

        resolved_cmd = tesseract_cmd or shutil.which("tesseract")
        if not resolved_cmd:
            raise RuntimeError("Tesseract executable was not found on PATH.")
        pytesseract.pytesseract.tesseract_cmd = resolved_cmd
        self._pytesseract = pytesseract

    def extract_text(self, image: Image.Image) -> str:
        rgb_image = image.convert("RGB")
        text = self._pytesseract.image_to_string(rgb_image)
        return (text or "").strip()


class OCRService:
    """Lazy, thread-safe OCR service used when PDF pages or Word docs lack native text."""

    def __init__(
        self,
        backend_preference: Literal["auto", "rapidocr", "tesseract"] = "auto",
        tesseract_cmd: str | None = None,
    ) -> None:
        self._preference = backend_preference
        self._tesseract_cmd = tesseract_cmd
        self._backend: OCREngineProtocol | None = None
        self._init_lock = threading.Lock()

    def _detect_installed_engine_name(self) -> str | None:
        """Lightweight package/binary check without loading heavy ONNX models into RAM."""
        has_rapid = importlib.util.find_spec("rapidocr_onnxruntime") is not None
        has_tess = importlib.util.find_spec("pytesseract") is not None and bool(
            self._tesseract_cmd or shutil.which("tesseract")
        )
        if self._preference == "rapidocr":
            return "rapidocr" if has_rapid else None
        if self._preference == "tesseract":
            return "tesseract" if has_tess else None
        if has_rapid:
            return "rapidocr"
        return "tesseract" if has_tess else None

    def _ensure_backend(self) -> OCREngineProtocol | None:
        if self._backend is not None:
            return self._backend
        with self._init_lock:
            if self._backend is not None:
                return self._backend
            self._backend = self._build_backend()
            return self._backend

    def _build_backend(self) -> OCREngineProtocol | None:
        for backend_name, builder in self._candidate_builders():
            try:
                return builder()
            except Exception as exc:
                logger.warning("OCR backend '%s' failed to initialize: %s", backend_name, exc)
        return None

    def _candidate_builders(self) -> list[tuple[str, Callable[[], OCREngineProtocol]]]:
        rapid: tuple[str, Callable[[], OCREngineProtocol]] = ("rapidocr", RapidOCRBackend)
        tess: tuple[str, Callable[[], OCREngineProtocol]] = (
            "tesseract",
            lambda: TesseractOCRBackend(self._tesseract_cmd),
        )
        if self._preference == "rapidocr":
            return [rapid]
        if self._preference == "tesseract":
            return [tess]
        return [rapid, tess]

    @property
    def is_available(self) -> bool:
        return self._backend is not None or self._detect_installed_engine_name() is not None

    @property
    def engine_name(self) -> str | None:
        if self._backend is not None:
            return self._backend.name
        return self._detect_installed_engine_name()

    def extract_text_from_image(self, image_source: Image.Image | bytes) -> str:
        """Run OCR on a PIL Image or raw image bytes."""
        backend = self._ensure_backend()
        if backend is None:
            raise RuntimeError(
                "No OCR engine is available. Install 'rapidocr-onnxruntime' or configure Tesseract."
            )
        if isinstance(image_source, bytes):
            with Image.open(io.BytesIO(image_source)) as opened:
                opened.load()
                return backend.extract_text(opened)
        return backend.extract_text(image_source)
