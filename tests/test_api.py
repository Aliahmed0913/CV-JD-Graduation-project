"""End-to-end FastAPI route tests covering health, document OCR, CV, JD, and combined pipeline."""

from __future__ import annotations

from fastapi.testclient import TestClient

from tests.conftest import (
    build_native_docx_bytes,
    build_native_pdf_bytes,
    build_scanned_pdf_bytes,
)
from tests.test_job_scraper import USER_LINKEDIN_URL


def test_frontend_workbench_served_at_root(api_client: TestClient) -> None:
    res_html = api_client.get("/")
    assert res_html.status_code == 200
    assert "CV &amp; JD Extraction Workbench" in res_html.text

    res_css = api_client.get("/styles.css")
    assert res_css.status_code == 200
    assert "--primary" in res_css.text

    res_js = api_client.get("/app.js")
    assert res_js.status_code == 200
    assert "/api/v1/jd/extract" in res_js.text


def test_health_endpoint(api_client: TestClient) -> None:
    res = api_client.get("/api/v1/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["ocr_available"] is True
    assert body["ocr_engine"] == "rapidocr"
    assert ".pdf" in body["supported_document_formats"]
    assert ".docx" in body["supported_document_formats"]


def test_document_extract_text_native_and_ocr(api_client: TestClient) -> None:
    native_pdf = build_native_pdf_bytes(["Native PDF Line One", "FastAPI Backend Project"])
    res_native = api_client.post(
        "/api/v1/documents/extract-text",
        files={"file": ("native.pdf", native_pdf, "application/pdf")},
    )
    assert res_native.status_code == 200
    data_native = res_native.json()
    assert data_native["is_native_text"] is True
    assert data_native["ocr_applied"] is False
    assert "FastAPI Backend Project" in data_native["text"]

    scanned_pdf = build_scanned_pdf_bytes(["Scanned OCR Heading", "Python FastAPI Cloud"])
    res_ocr = api_client.post(
        "/api/v1/documents/extract-text",
        files={"file": ("scanned.pdf", scanned_pdf, "application/pdf")},
    )
    assert res_ocr.status_code == 200
    data_ocr = res_ocr.json()
    assert data_ocr["is_native_text"] is False
    assert data_ocr["ocr_applied"] is True
    assert data_ocr["ocr_engine"] == "rapidocr"
    assert "python" in data_ocr["text"].casefold()


def test_document_rejects_unsupported_extension(api_client: TestClient) -> None:
    res = api_client.post(
        "/api/v1/documents/extract-text",
        files={"file": ("archive.zip", b"PK\x03\x04dummy", "application/zip")},
    )
    assert res.status_code == 415
    assert res.json()["error"]["code"] == "unsupported_document_format"


def test_cv_extract_endpoint(api_client: TestClient) -> None:
    docx_bytes = build_native_docx_bytes(
        [
            "Nour El-Din",
            "nour@example.com | +20 101 555 9999",
            "Location: Cairo, Egypt",
            "SKILLS",
            "Python, FastAPI, SQL, Docker",
            "EDUCATION",
            "B.Sc. in Computer Science | Cairo University",
        ]
    )
    res = api_client.post(
        "/api/v1/cv/extract",
        files={"file": ("nour_cv.docx", docx_bytes, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
    )
    assert res.status_code == 200
    payload = res.json()
    assert payload["document"]["file_format"] == "docx"
    assert payload["structured_cv"]["personal_information"]["full_name"] == "Nour El-Din"
    skill_names = {s["name"] for s in payload["structured_cv"]["skills"]}
    assert {"Python", "FastAPI", "SQL", "Docker"}.issubset(skill_names)


def test_jd_extract_endpoint_with_linkedin_url_and_sample_post(
    api_client: TestClient,
    sample_linkedin_jd_text: str,
) -> None:
    res = api_client.post(
        "/api/v1/jd/extract",
        json={
            "url": USER_LINKEDIN_URL,
            "text": sample_linkedin_jd_text,
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["source"]["platform"] == "linkedin"
    assert body["source"]["external_job_id"] == "4492927711"
    assert body["source"]["canonical_url"] == "https://www.linkedin.com/jobs/view/4492927711"
    assert body["structured_jd"]["job_information"]["job_title"] == "Python Application Engineer"
    req_skills = {s["name"] for s in body["structured_jd"]["skills"]["required"]}
    assert {"Python", "FastAPI", "Flask", "Django", "SQL"}.issubset(req_skills)


def test_combined_cv_jd_pipeline_endpoint(
    api_client: TestClient,
    sample_linkedin_jd_text: str,
) -> None:
    cv_pdf = build_native_pdf_bytes(
        [
            "Eoin Murphy",
            "eoin.murphy@example.ie | +353 85 999 0000",
            "SKILLS",
            "Python, FastAPI, AWS, SQL, Docker",
        ]
    )
    res = api_client.post(
        "/api/v1/extractions/cv-jd",
        files={"cv_file": ("eoin_cv.pdf", cv_pdf, "application/pdf")},
        data={"jd_text": sample_linkedin_jd_text},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["cv"]["structured_cv"]["personal_information"]["email"] == "eoin.murphy@example.ie"
    assert body["jd"]["structured_jd"]["job_information"]["job_title"] == "Python Application Engineer"
