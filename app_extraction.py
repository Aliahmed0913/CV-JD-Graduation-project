"""Streamlit UI for CV + pasted Job Description structured extraction.

Run from the root of the existing resume-screening-system repository after
copying this file and the included utils/ + schemas/ folders into that repo.
"""
from __future__ import annotations

import json
from pathlib import Path

import streamlit as st

from utils.contract_validator import assert_valid
from utils.cv_jd_extractor import extract_cv_data, extract_jd_data
from utils.document_reader import read_uploaded_document

ROOT = Path(__file__).resolve().parent
CV_CONTRACT_PATH = ROOT / "schemas" / "CV_json_contract.json"
JD_CONTRACT_PATH = ROOT / "schemas" / "JD_json_contract.json"


def load_contract(path: Path) -> dict:
    if not path.exists():
        raise FileNotFoundError(f"JSON contract not found: {path}")
    with path.open("r", encoding="utf-8") as file:
        return json.load(file)


def json_bytes(data: dict) -> bytes:
    return json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8")


st.set_page_config(page_title="CV & Job Description Extraction", page_icon="📄", layout="wide")
st.title("CV & Job Description Extraction")
st.caption("Rule-based NLP extraction • No LLM API • No model training")
st.info(
    "Upload a candidate CV and paste the job description. The app extracts only information "
    "supported by the supplied text and returns JSON matching your team's contracts."
)

left, right = st.columns([1, 1], gap="large")
with left:
    st.subheader("Candidate CV")
    cv_upload = st.file_uploader("Upload CV (PDF or DOCX)", type=["pdf", "docx"], key="cv_upload")
    if cv_upload:
        st.caption(f"Selected: {cv_upload.name}")

with right:
    st.subheader("Job Description")
    jd_text = st.text_area(
        "Paste the complete job description",
        height=260,
        placeholder=(
            "Paste the job title, role summary, responsibilities, required and preferred skills, "
            "experience, education, and certifications here..."
        ),
        key="jd_text",
    )
    st.caption(f"{len(jd_text)} characters")

process = st.button("Extract CV and JD JSON", type="primary", use_container_width=True)

if process:
    if cv_upload is None:
        st.error("Please upload a CV first.")
    elif not jd_text.strip():
        st.error("Please paste the job description first.")
    else:
        try:
            with st.spinner("Reading documents and extracting structured information..."):
                cv_document = read_uploaded_document(cv_upload)
                cv_json = extract_cv_data(
                    cv_document["text"],
                    pages_processed=cv_document["pages_processed"],
                    extraction_warnings=cv_document["extraction_warnings"],
                )
                jd_json = extract_jd_data(jd_text, pages_processed=None, extraction_warnings=[])

                cv_contract = load_contract(CV_CONTRACT_PATH)
                jd_contract = load_contract(JD_CONTRACT_PATH)
                assert_valid(cv_json, cv_contract)
                assert_valid(jd_json, jd_contract)

            st.session_state["cv_json_result"] = cv_json
            st.session_state["jd_json_result"] = jd_json
            st.session_state["cv_raw_text"] = cv_document["text"]
            st.session_state["cv_filename"] = cv_document["filename"]
            st.success("Both JSON objects were extracted and passed contract-shape validation.")
        except Exception as exc:
            st.error(f"Extraction failed: {exc}")

if "cv_json_result" in st.session_state and "jd_json_result" in st.session_state:
    cv_json = st.session_state["cv_json_result"]
    jd_json = st.session_state["jd_json_result"]
    st.divider()
    st.subheader("Extraction results")
    cv_tab, jd_tab, raw_tab = st.tabs(["CV JSON", "JD JSON", "Extracted CV text"])

    with cv_tab:
        st.json(cv_json, expanded=False)
        st.download_button(
            "Download CV JSON",
            data=json_bytes(cv_json),
            file_name="cv_extracted.json",
            mime="application/json",
            key="download_cv_json",
        )
    with jd_tab:
        st.json(jd_json, expanded=False)
        st.download_button(
            "Download JD JSON",
            data=json_bytes(jd_json),
            file_name="jd_extracted.json",
            mime="application/json",
            key="download_jd_json",
        )
    with raw_tab:
        st.text_area("Raw text returned by the existing PDF/DOCX parser", st.session_state["cv_raw_text"], height=420)

    cv_warnings = cv_json["extraction_metadata"]["extraction_warnings"]
    jd_warnings = jd_json["extraction_metadata"]["extraction_warnings"]
    all_warnings = [("CV", x) for x in cv_warnings] + [("JD", x) for x in jd_warnings]
    if all_warnings:
        with st.expander("Extraction notes and limitations"):
            for document_name, warning in all_warnings:
                st.warning(f"{document_name}: {warning}")

st.divider()
st.caption(
    "This is a first-pass rule-based extractor. It does not train a model or use an LLM. "
    "Review the extracted JSON before using it for candidate decisions; ambiguous fields may remain null or empty."
)
