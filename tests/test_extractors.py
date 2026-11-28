"""Tests for structured CV and JD extraction and JSON contract conformance."""

from __future__ import annotations

import json
from pathlib import Path

from app.schemas.jd import JobSourceInfo
from app.services.cv_extractor import CVExtractionService
from app.services.jd_extractor import JDExtractionService
from app.services.job_scraper import ScrapedJobPosting

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _assert_matches_contract_keys(actual: object, contract: object, path: str = "$") -> None:
    if isinstance(contract, dict):
        assert isinstance(actual, dict), f"{path}: expected dict"
        assert set(actual.keys()) == set(contract.keys()), (
            f"{path}: key mismatch {set(actual.keys()) ^ set(contract.keys())}"
        )
        for key in contract:
            _assert_matches_contract_keys(actual[key], contract[key], f"{path}.{key}")
    elif isinstance(contract, list):
        assert isinstance(actual, list), f"{path}: expected list"
        if contract and actual:
            for idx, item in enumerate(actual):
                _assert_matches_contract_keys(item, contract[0], f"{path}[{idx}]")


def test_sample_linkedin_python_application_engineer_post_extraction(
    sample_linkedin_jd_text: str,
) -> None:
    jd_contract = json.loads((PROJECT_ROOT / "schemas" / "JD_json_contract.json").read_text(encoding="utf-8"))
    extractor = JDExtractionService()
    posting = ScrapedJobPosting(
        text=sample_linkedin_jd_text,
        source=JobSourceInfo(
            source_type="text",
            platform="linkedin",
            canonical_url="https://www.linkedin.com/jobs/view/4492927711",
            external_job_id="4492927711",
        ),
    )

    response = extractor.extract_from_posting(posting)
    jd = response.structured_jd
    dumped = jd.model_dump()
    _assert_matches_contract_keys(dumped, jd_contract)

    assert jd.job_information.job_title == "Python Application Engineer"
    assert jd.job_information.location == "Dublin, Ireland"
    assert jd.job_information.work_arrangement == "Hybrid"
    assert jd.job_information.employment_type == "Permanent"

    required_skills = {item.name for item in jd.skills.required}
    preferred_skills = {item.name for item in jd.skills.preferred}

    assert {"Python", "FastAPI", "Flask", "Django", "LLM", "AI", "APIs", "Databases", "SQL"}.issubset(
        required_skills
    )
    assert "AWS" in preferred_skills
    assert any("Irish/EU passport" in req for req in jd.additional_requirements.other_requirements)
    assert "Problem Solving" in jd.additional_requirements.soft_skills or "Problem-Solving" in jd.additional_requirements.soft_skills
    assert len(jd.responsibilities) >= 5

    assert any("PRSA" in b for b in response.benefits)
    assert any("Medical insurance" in b for b in response.benefits)
    assert response.contact.name == "Gabriel Ellis"
    assert response.contact.email == "gabriel.ellis@archer.ie"
    assert response.contact.phone == "016498531"


def test_cv_extractor_matches_cv_json_contract() -> None:
    cv_contract = json.loads((PROJECT_ROOT / "schemas" / "CV_json_contract.json").read_text(encoding="utf-8"))
    cv_text = """
    Liam O'Connor
    liam.oconnor@example.ie | +353 87 123 4567
    Location: Dublin, Ireland
    https://www.linkedin.com/in/liam-oconnor
    https://github.com/liam-oconnor

    PROFESSIONAL SUMMARY
    Mid-level Python Backend Engineer with 4+ years of experience building cloud APIs and LLM integrations.

    SKILLS
    Python, FastAPI, Django, PostgreSQL, AWS, Docker, CI/CD, Git

    WORK EXPERIENCE
    Python Software Engineer | FinTech Cloud Ltd | Dublin, Ireland
    Mar 2022 - Present
    - Designed async microservices in Python and FastAPI serving 50k daily users.
    - Improved API latency by 35% through Redis caching and SQL query tuning.

    EDUCATION
    B.Sc. in Computer Science | Trinity College Dublin
    2018 - 2022 | GPA: 3.8/4.0

    CERTIFICATIONS
    AWS Certified Developer - 2024

    LANGUAGES
    English - Native

    PROJECTS
    AI Resume Analyzer
    - Built an LLM-powered document pipeline using FastAPI and Docker.
    """
    extractor = CVExtractionService()
    cv = extractor.extract(cv_text, pages_processed=1)
    dumped = cv.model_dump()
    _assert_matches_contract_keys(dumped, cv_contract)

    assert cv.personal_information.full_name == "Liam O'Connor"
    assert cv.personal_information.email == "liam.oconnor@example.ie"
    assert cv.personal_information.location == "Dublin, Ireland"
    assert cv.career_information.seniority_level == "Mid-level"
    assert cv.career_information.total_experience_years == 4.0
    assert {s.name for s in cv.skills} >= {"Python", "FastAPI", "Django", "PostgreSQL", "AWS", "Docker"}
    assert cv.work_experience[0].is_current is True
    assert cv.work_experience[0].achievements
    assert cv.education[0].institution == "Trinity College Dublin"
