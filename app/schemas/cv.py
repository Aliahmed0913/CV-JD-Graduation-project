"""Pydantic v2 models matching schemas/CV_json_contract.json."""

from pydantic import BaseModel, Field

from app.schemas.common import ExtractionMetadata
from app.schemas.document import DocumentExtractionSummary


class PersonalInformation(BaseModel):
    full_name: str | None = None
    email: str | None = None
    phone: str | None = None
    location: str | None = None
    linkedin_url: str | None = None
    github_url: str | None = None
    portfolio_url: str | None = None


class CareerInformation(BaseModel):
    current_job_title: str | None = None
    target_job_titles: list[str] = Field(default_factory=list)
    seniority_level: str | None = None
    total_experience_years: float | None = None


class CVSkillItem(BaseModel):
    name: str | None = None
    category: str | None = None
    proficiency: str | None = None
    evidence: str | None = None


class CVLanguageItem(BaseModel):
    name: str | None = None
    proficiency: str | None = None


class WorkExperienceItem(BaseModel):
    job_title: str | None = None
    company: str | None = None
    location: str | None = None
    employment_type: str | None = None
    start_date: str | None = None
    end_date: str | None = None
    is_current: bool | None = None
    description: str | None = None
    responsibilities: list[str] = Field(default_factory=list)
    achievements: list[str] = Field(default_factory=list)
    technologies: list[str] = Field(default_factory=list)
    evidence: str | None = None


class EducationItem(BaseModel):
    degree: str | None = None
    field_of_study: str | None = None
    institution: str | None = None
    education_level: str | None = None
    start_date: str | None = None
    end_date: str | None = None
    grade: str | None = None


class ProjectItem(BaseModel):
    name: str | None = None
    description: str | None = None
    role: str | None = None
    technologies: list[str] = Field(default_factory=list)
    responsibilities: list[str] = Field(default_factory=list)
    achievements: list[str] = Field(default_factory=list)
    project_url: str | None = None


class CertificationItem(BaseModel):
    name: str | None = None
    issuer: str | None = None
    issue_date: str | None = None
    expiration_date: str | None = None
    credential_url: str | None = None


class CVData(BaseModel):
    """Structured CV data strictly matching schemas/CV_json_contract.json."""

    personal_information: PersonalInformation = Field(default_factory=PersonalInformation)
    professional_summary: str | None = None
    career_information: CareerInformation = Field(default_factory=CareerInformation)
    skills: list[CVSkillItem] = Field(default_factory=list)
    languages: list[CVLanguageItem] = Field(default_factory=list)
    work_experience: list[WorkExperienceItem] = Field(default_factory=list)
    education: list[EducationItem] = Field(default_factory=list)
    projects: list[ProjectItem] = Field(default_factory=list)
    certifications: list[CertificationItem] = Field(default_factory=list)
    achievements: list[str] = Field(default_factory=list)
    publications: list[str] = Field(default_factory=list)
    volunteer_experience: list[str] = Field(default_factory=list)
    additional_information: list[str] = Field(default_factory=list)
    keywords: list[str] = Field(default_factory=list)
    extraction_metadata: ExtractionMetadata = Field(default_factory=ExtractionMetadata)


class CVExtractionResponse(BaseModel):
    """API response combining document OCR/native details, raw text, and structured CV."""

    document: DocumentExtractionSummary
    raw_text: str
    structured_cv: CVData
