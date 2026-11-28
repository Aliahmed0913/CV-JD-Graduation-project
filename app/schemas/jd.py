"""Pydantic v2 models for job scraping requests and schemas/JD_json_contract.json."""

from typing import Literal

from pydantic import BaseModel, Field, HttpUrl, model_validator

from app.schemas.common import ExtractionMetadata

JobPlatform = Literal[
    "linkedin",
    "greenhouse",
    "lever",
    "workable",
    "ashby",
    "smartrecruiters",
    "indeed",
    "wuzzuf",
    "glassdoor",
    "generic",
]
JobSourceType = Literal["url", "text", "html", "file"]


class JDExtractRequest(BaseModel):
    """Request body for extracting a job description from a URL, pasted text, or raw HTML."""

    url: HttpUrl | None = Field(
        default=None,
        description="Job posting URL from LinkedIn (including search-results?currentJobId=...) or any hiring platform.",
    )
    text: str | None = Field(
        default=None,
        description="Copied job description text (used directly or as fallback when a platform requires login).",
    )
    html: str | None = Field(
        default=None,
        description="Optional raw HTML of a job posting page.",
    )

    @model_validator(mode="after")
    def ensure_at_least_one_source(self) -> "JDExtractRequest":
        has_url = self.url is not None
        has_text = bool(self.text and self.text.strip())
        has_html = bool(self.html and self.html.strip())
        if not (has_url or has_text or has_html):
            raise ValueError("Provide at least one of 'url', 'text', or 'html'.")
        return self


class JobSourceInfo(BaseModel):
    """Provenance details about where the job description was extracted from."""

    source_type: JobSourceType
    platform: JobPlatform | None = None
    source_url: str | None = None
    canonical_url: str | None = None
    external_job_id: str | None = None
    search_keywords_hint: str | None = None
    fetched_live: bool = False


class RecruiterContactInfo(BaseModel):
    """Optional recruiter/hiring contact extracted from job post text."""

    name: str | None = None
    email: str | None = None
    phone: str | None = None


class JobInformation(BaseModel):
    job_title: str | None = None
    alternative_job_titles: list[str] = Field(default_factory=list)
    company: str | None = None
    department: str | None = None
    location: str | None = None
    employment_type: str | None = None
    work_arrangement: str | None = None
    seniority_level: str | None = None
    industry: str | None = None


class ExperienceRequirements(BaseModel):
    minimum_years: int | float | None = None
    maximum_years: int | float | None = None
    required_experience: list[str] = Field(default_factory=list)
    preferred_experience: list[str] = Field(default_factory=list)


class JDSkillItem(BaseModel):
    name: str | None = None
    category: str | None = None
    importance: Literal["mandatory", "preferred"] = "mandatory"
    minimum_proficiency: str | None = None
    evidence: str | None = None


class JDSkillsGroup(BaseModel):
    required: list[JDSkillItem] = Field(default_factory=list)
    preferred: list[JDSkillItem] = Field(default_factory=list)


class ResponsibilityItem(BaseModel):
    task: str | None = None
    related_skills: list[str] = Field(default_factory=list)
    importance: str | None = None
    evidence: str | None = None


class EducationRequirements(BaseModel):
    minimum_education_level: str | None = None
    required_degrees: list[str] = Field(default_factory=list)
    preferred_degrees: list[str] = Field(default_factory=list)
    required_fields_of_study: list[str] = Field(default_factory=list)
    preferred_fields_of_study: list[str] = Field(default_factory=list)


class JDCertificationGroup(BaseModel):
    required: list[str] = Field(default_factory=list)
    preferred: list[str] = Field(default_factory=list)


class JDLanguageItem(BaseModel):
    name: str | None = None
    minimum_proficiency: str | None = None
    importance: str | None = None


class TechnicalRequirements(BaseModel):
    tools: list[str] = Field(default_factory=list)
    frameworks: list[str] = Field(default_factory=list)
    platforms: list[str] = Field(default_factory=list)
    methodologies: list[str] = Field(default_factory=list)


class AdditionalRequirements(BaseModel):
    soft_skills: list[str] = Field(default_factory=list)
    other_requirements: list[str] = Field(default_factory=list)


class JDData(BaseModel):
    """Structured job description strictly matching schemas/JD_json_contract.json."""

    job_information: JobInformation = Field(default_factory=JobInformation)
    job_summary: str | None = None
    experience_requirements: ExperienceRequirements = Field(default_factory=ExperienceRequirements)
    skills: JDSkillsGroup = Field(default_factory=JDSkillsGroup)
    responsibilities: list[ResponsibilityItem] = Field(default_factory=list)
    education_requirements: EducationRequirements = Field(default_factory=EducationRequirements)
    certifications: JDCertificationGroup = Field(default_factory=JDCertificationGroup)
    language_requirements: list[JDLanguageItem] = Field(default_factory=list)
    technical_requirements: TechnicalRequirements = Field(default_factory=TechnicalRequirements)
    additional_requirements: AdditionalRequirements = Field(default_factory=AdditionalRequirements)
    keywords: list[str] = Field(default_factory=list)
    extraction_metadata: ExtractionMetadata = Field(default_factory=ExtractionMetadata)


class JDExtractionResponse(BaseModel):
    """Full API response for Job Description extraction from URLs, text, HTML, or files."""

    source: JobSourceInfo
    raw_text: str
    benefits: list[str] = Field(default_factory=list)
    contact: RecruiterContactInfo = Field(default_factory=RecruiterContactInfo)
    structured_jd: JDData
