"""Public backend service for extracting and validating CV and JD JSON."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from utils.contract_validator import assert_valid
from utils.cv_jd_extractor import extract_cv_data, extract_jd_data
from utils.document_reader import read_uploaded_document


ROOT = Path(__file__).resolve().parents[1]


def _contract(name: str) -> dict[str, Any]:
    """Load a checked-in JSON contract template."""
    path = ROOT / "schemas" / name
    with path.open(encoding="utf-8") as source:
        return json.load(source)


def extract_cv(cv_file: Any) -> dict[str, Any]:
    """Read a PDF/DOCX path or uploaded file and return contract-valid CV JSON."""
    document = read_uploaded_document(cv_file)
    if not document["text"].strip():
        raise ValueError("No readable text was extracted from the CV. Check the document or PDF OCR setup.")
    result = extract_cv_data(
        document["text"],
        pages_processed=document["pages_processed"],
        extraction_warnings=document["extraction_warnings"],
    )
    assert_valid(result, _contract("CV_json_contract.json"))
    return result


def extract_jd(jd_text: str) -> dict[str, Any]:
    """Extract and validate a job description supplied as copied text."""
    result = extract_jd_data(jd_text)
    assert_valid(result, _contract("JD_json_contract.json"))
    return result


def extract_documents(cv_file: Any, jd_text: str) -> dict[str, dict[str, Any]]:
    """Extract both inputs and return two separate contract-shaped objects."""
    return {"cv": extract_cv(cv_file), "jd": extract_jd(jd_text)}
