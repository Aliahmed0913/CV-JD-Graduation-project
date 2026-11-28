"""Modular Job Description extraction service supporting LinkedIn & hiring platforms."""

from __future__ import annotations

import re
from pathlib import Path

from app.exceptions import EmptyDocumentError
from app.schemas.common import ExtractionMetadata
from app.schemas.jd import (
    AdditionalRequirements,
    EducationRequirements,
    ExperienceRequirements,
    JDCertificationGroup,
    JDData,
    JDExtractionResponse,
    JDLanguageItem,
    JDSkillItem,
    JDSkillsGroup,
    JobInformation,
    JobSourceInfo,
    RecruiterContactInfo,
    ResponsibilityItem,
    TechnicalRequirements,
)
from app.services.cv_extractor import (
    EMAIL_RE,
    PHONE_RE,
    URL_RE,
    extract_proficiency,
    strip_bullet,
)
from app.services.job_scraper import ScrapedJobPosting
from app.services.taxonomy import (
    COUNTRY_NAMES,
    DEGREE_PATTERNS,
    JD_SECTIONS,
    SOFT_SKILL_TERMS,
    SPOKEN_LANGUAGES,
    classify_skill,
    detect_document_language,
    detect_skills_in_text,
    match_heading,
    split_into_sections,
)

UI_NOISE_LINES: set[str] = {
    "… more",
    "... more",
    "show more",
    "show less",
    "see more",
    "see less",
}
PREFERRED_CUES_RE = re.compile(
    r"\b(?:preferred|preferably|desirable|ideally|interest in)\b|"
    r"nice to have|bonus points?|would be an advantage|\ba plus\b",
    re.I,
)
REQUIRED_CUES_RE = re.compile(
    r"\b(?:required|must have|mandatory|must be able|minimum requirement|essential|"
    r"experience with|experience building|professional .+ experience|understanding of)\b",
    re.I,
)
CERT_CUES_RE = re.compile(
    r"\b(certification|certified|certificate|license|licence|security\+|cissp|cisa|ceh|pmp|aws certified|comptia)\b",
    re.I,
)
CONTACT_LINE_RE = re.compile(r"\b(?:for more information\s+)?contact\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)\b", re.I)
PROSE_ROLE_RE = re.compile(
    r"\b(?i:exciting|seeking\s+an?|looking\s+for\s+an?|hiring\s+an?)\s+"
    r"([A-Z][A-Za-z0-9/+&#.\- ]{2,50}?"
    r"(?:Engineer|Developer|Architect|Analyst|Scientist|Manager|Lead|Specialist|Consultant|Designer|Administrator))"
    r"\s+(?i:opportunity|role|position|to\s+join)\b"
)
ALT_ROLE_RE = re.compile(
    r"^([A-Z][A-Za-z0-9/+&#.\- ]{2,50}?"
    r"(?:Engineering|Engineer|Developer|Architect|Analyst|Scientist))\s+role\b"
)
PROMO_DUTY_RE = re.compile(r"\bthis role plays a critical part\b|\bunprecedented opportunity\b", re.I)
CITY_COUNTRY_ARRANGEMENT_RE = re.compile(
    r"^([A-Z][A-Za-z .'-]+,\s*[A-Z][A-Za-z .'-]+?)(?:\s*[–—\-|]\s*(.+))?$"
)


def clean_job_post_noise(text: str) -> str:
    """Remove LinkedIn/job-board UI truncation artifacts while keeping content intact."""
    kept: list[str] = []
    for raw_line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        stripped = raw_line.strip()
        if stripped.casefold() in UI_NOISE_LINES:
            continue
        kept.append(raw_line)
    return "\n".join(kept).strip()


class JDExtractionService:
    """Transforms scraped or pasted job post text into structured JDData + metadata."""

    def __init__(self, *, onet_data_dir: Path | None = None) -> None:
        self._onet_dir = onet_data_dir

    def extract_from_posting(
        self,
        posting: ScrapedJobPosting,
        *,
        pages_processed: int | None = None,
    ) -> JDExtractionResponse:
        cleaned_text = clean_job_post_noise(posting.text)
        if not cleaned_text:
            raise EmptyDocumentError("The job description text is empty.")

        structured = self.extract_structured_jd(
            cleaned_text,
            posting_hints=posting,
            pages_processed=pages_processed,
            extraction_warnings=posting.warnings,
        )
        sections, lines = split_into_sections(cleaned_text, JD_SECTIONS)
        benefits = _extract_benefits(sections.get("benefits", []), posting.benefits_hint)
        contact = _extract_recruiter_contact(lines)

        return JDExtractionResponse(
            source=posting.source,
            raw_text=cleaned_text,
            benefits=benefits,
            contact=contact,
            structured_jd=structured,
        )

    def extract_from_text(
        self,
        text: str,
        *,
        pages_processed: int | None = None,
        extraction_warnings: list[str] | None = None,
    ) -> JDData:
        cleaned = clean_job_post_noise(text)
        if not cleaned:
            raise EmptyDocumentError("The job description text is empty.")
        dummy_posting = ScrapedJobPosting(
            text=cleaned,
            source=JobSourceInfo(source_type="text"),
            warnings=list(extraction_warnings or []),
        )
        return self.extract_structured_jd(
            cleaned,
            posting_hints=dummy_posting,
            pages_processed=pages_processed,
            extraction_warnings=extraction_warnings,
        )

    def extract_structured_jd(
        self,
        cleaned_text: str,
        *,
        posting_hints: ScrapedJobPosting | None = None,
        pages_processed: int | None = None,
        extraction_warnings: list[str] | None = None,
    ) -> JDData:
        sections, lines = split_into_sections(cleaned_text, JD_SECTIONS)
        section_by_line = _map_lines_to_sections(sections)

        job_info = _build_job_information(cleaned_text, lines, sections, posting_hints)
        summary = _build_job_summary(lines, sections, job_info.job_title)
        exp_reqs = _extract_experience_requirements(lines, section_by_line)
        required_skills, preferred_skills = self._extract_jd_skills(lines, section_by_line)
        responsibilities = self._extract_responsibilities(sections.get("responsibilities", []))

        edu_lines = [
            *sections.get("education", []),
            *sections.get("required", []),
            *sections.get("preferred", []),
            *sections.get("general", []),
        ]
        edu_reqs = _extract_education_requirements(edu_lines, section_by_line)

        req_lines = [*sections.get("required", []), *sections.get("preferred", [])]
        certs = _extract_jd_certifications(req_lines, section_by_line)
        lang_reqs = _extract_jd_languages([*req_lines, *sections.get("languages", [])], section_by_line)
        tech_reqs = _classify_technical_requirements([*required_skills, *preferred_skills])
        soft_skills = _extract_soft_skills("\n".join([*req_lines, *sections.get("soft_skills", [])]))
        other_reqs = self._extract_other_requirements(req_lines)
        all_keywords = sorted(detect_skills_in_text(cleaned_text, self._onet_dir), key=str.casefold)

        return JDData(
            job_information=job_info,
            job_summary=summary,
            experience_requirements=exp_reqs,
            skills=JDSkillsGroup(required=required_skills, preferred=preferred_skills),
            responsibilities=responsibilities,
            education_requirements=edu_reqs,
            certifications=certs,
            language_requirements=lang_reqs,
            technical_requirements=tech_reqs,
            additional_requirements=AdditionalRequirements(
                soft_skills=soft_skills,
                other_requirements=other_reqs,
            ),
            keywords=all_keywords,
            extraction_metadata=ExtractionMetadata(
                document_language=detect_document_language(cleaned_text),
                pages_processed=pages_processed,
                extraction_warnings=list(extraction_warnings or []),
            ),
        )

    def _extract_jd_skills(
        self,
        lines: list[str],
        section_by_line: dict[str, str],
    ) -> tuple[list[JDSkillItem], list[JDSkillItem]]:
        found: dict[str, tuple[JDSkillItem, bool]] = {}
        for line in lines:
            section = section_by_line.get(line)
            if section in {"ignored", "benefits"}:
                continue
            is_pref = _is_preferred_line(line, section)
            is_req = _is_required_line(line, section)
            if not (is_pref or is_req or section == "skills"):
                continue
            prefer_only = is_pref and not (section == "required" and "ideally" not in line.casefold() and "preferred" not in line.casefold())
            for skill in detect_skills_in_text(line, self._onet_dir):
                item = JDSkillItem(
                    name=skill,
                    category=classify_skill(skill),
                    importance="preferred" if prefer_only else "mandatory",
                    minimum_proficiency=extract_proficiency(line),
                    evidence=line,
                )
                if skill not in found or (found[skill][1] and not prefer_only):
                    found[skill] = (item, prefer_only)

        preferred = sorted([rec for rec, pref in found.values() if pref], key=lambda x: (x.name or "").casefold())
        preferred_names = {x.name for x in preferred}
        required = sorted(
            [rec for rec, pref in found.values() if not pref and rec.name not in preferred_names],
            key=lambda x: (x.name or "").casefold(),
        )
        return required, preferred

    def _extract_responsibilities(self, lines: list[str]) -> list[ResponsibilityItem]:
        items: list[ResponsibilityItem] = []
        for line in lines:
            if CONTACT_LINE_RE.search(line):
                continue
            cleaned = strip_bullet(line)
            sentences = re.split(r"(?<=[.!?])\s+(?=[A-Z])", cleaned)
            for sentence in sentences:
                task = sentence.strip()
                if len(task) < 8 or PROMO_DUTY_RE.search(task):
                    continue
                related = sorted(detect_skills_in_text(task, self._onet_dir), key=str.casefold)
                importance = "high" if re.search(r"\b(lead|own|drive|manage|ensure|responsible)\b", task, re.I) else None
                evidence = task if len(sentences) > 1 else line
                items.append(
                    ResponsibilityItem(
                        task=task,
                        related_skills=related,
                        importance=importance,
                        evidence=evidence,
                    )
                )
        return items

    def _extract_other_requirements(self, lines: list[str]) -> list[str]:
        others: list[str] = []
        for line in lines:
            if CONTACT_LINE_RE.search(line):
                continue
            if self._is_classified_requirement_line(line):
                continue
            cleaned = strip_bullet(line)
            if cleaned and cleaned not in others:
                others.append(cleaned)
        return others

    def _is_classified_requirement_line(self, line: str) -> bool:
        if detect_skills_in_text(line, self._onet_dir):
            return True
        if any(p.search(line) for p, _ in DEGREE_PATTERNS):
            return True
        if CERT_CUES_RE.search(line):
            return True
        if any(re.search(rf"(?<!\w){re.escape(lang)}(?!\w)", line, re.I) for lang in SPOKEN_LANGUAGES):
            return True
        if re.search(r"\byears?\b|\bexperience\b", line, re.I):
            return True
        return any(re.search(rf"(?<!\w){re.escape(term)}(?!\w)", line, re.I) for term in SOFT_SKILL_TERMS)


def _map_lines_to_sections(sections: dict[str, list[str]]) -> dict[str, str]:
    return {line: key for key, values in sections.items() for line in values}


def _is_preferred_line(line: str, section: str | None) -> bool:
    return section == "preferred" or bool(PREFERRED_CUES_RE.search(line))


def _is_required_line(line: str, section: str | None) -> bool:
    return section == "required" or bool(REQUIRED_CUES_RE.search(line))


def _label_val(lines: list[str], label: str) -> str | None:
    pattern = re.compile(rf"^\s*{re.escape(label)}\s*[:\-]\s*(.+?)\s*$", re.I)
    for line in lines:
        match = pattern.search(line)
        if match:
            return match.group(1).strip()
    return None


def _build_job_information(
    text: str,
    lines: list[str],
    sections: dict[str, list[str]],
    hints: ScrapedJobPosting | None,
) -> JobInformation:
    title = (hints.title_hint if hints else None) or _extract_job_title(lines, sections)
    alt_titles = _extract_alt_titles(sections.get("responsibilities", []), title)
    company = (hints.company_hint if hints else None) or _extract_company(lines[:15])
    location, pkg_arrangement = _extract_location_and_arrangement(lines, sections.get("benefits", []), hints)
    employment_type = (hints.employment_type_hint if hints else None) or _extract_employment_type(
        [*lines[:10], *sections.get("benefits", [])]
    )
    work_arrangement = (
        (hints.work_arrangement_hint if hints else None)
        or _label_val(lines[:15], "Work Arrangement")
        or pkg_arrangement
        or _infer_work_arrangement(text, lines[:10])
    )
    seniority_src = (hints.seniority_hint if hints else None) or _label_val(lines[:15], "Seniority Level") or title or ""
    seniority = next(
        (
            lvl
            for lvl in ("Intern", "Entry-level", "Junior", "Mid-level", "Senior", "Lead", "Principal", "Manager", "Director")
            if re.search(rf"\b{re.escape(lvl)}\b", seniority_src, re.I)
        ),
        None,
    )
    industry = (hints.industry_hint if hints else None) or _label_val(lines[:20], "Industry")

    return JobInformation(
        job_title=title,
        alternative_job_titles=alt_titles,
        company=company,
        department=_label_val(lines[:15], "Department"),
        location=location,
        employment_type=employment_type,
        work_arrangement=work_arrangement,
        seniority_level=seniority,
        industry=industry,
    )


def _extract_job_title(lines: list[str], sections: dict[str, list[str]]) -> str | None:
    labeled = _label_val(lines[:8], "Job Title")
    if labeled:
        return labeled

    # Check general lines that appear BEFORE any section heading (such as "SOC Analyst")
    for line in sections.get("general", [])[:3]:
        clean = strip_bullet(line)
        if (
            2 <= len(clean) <= 85
            and len(clean.split()) <= 10
            and match_heading(clean, JD_SECTIONS) is None
            and not clean.endswith((".", "!", "?", ":"))
            and not EMAIL_RE.search(clean)
            and not URL_RE.search(clean)
            and ":" not in clean
        ):
            return clean

    # Check prose opening inside summary (e.g. "Exciting Python Application Engineer opportunity")
    for line in sections.get("summary", []):
        prose_match = PROSE_ROLE_RE.search(line)
        if prose_match:
            return prose_match.group(1).strip()
    return None


def _extract_alt_titles(resp_lines: list[str], primary_title: str | None) -> list[str]:
    alts: list[str] = []
    for line in resp_lines[:3]:
        match = ALT_ROLE_RE.match(strip_bullet(line))
        if match:
            candidate = match.group(1).strip()
            if candidate != primary_title and candidate not in alts:
                alts.append(candidate)
    return alts


def _extract_company(top_lines: list[str]) -> str | None:
    labeled = _label_val(top_lines, "Company") or _label_val(top_lines, "Employer")
    if labeled:
        return labeled
    for line in top_lines:
        match = re.match(r"^About\s+([A-Z][A-Za-z0-9&.-]+)$", line)
        if match and line.casefold() not in {"about the job", "about the role", "about the team", "about us"}:
            return match.group(1)
    return None


def _extract_location_and_arrangement(
    lines: list[str],
    benefit_lines: list[str],
    hints: ScrapedJobPosting | None,
) -> tuple[str | None, str | None]:
    if hints and hints.location_hint:
        return hints.location_hint, None
    labeled = _label_val(lines[:15], "Location")
    if labeled:
        return labeled, None

    for line in [*lines[:10], *benefit_lines]:
        cleaned = strip_bullet(line)
        match = CITY_COUNTRY_ARRANGEMENT_RE.match(cleaned)
        if not match:
            continue
        loc_part = match.group(1).strip()
        tail = (match.group(2) or "").strip()
        parts = [p.strip() for p in loc_part.split(",")]
        if len(parts) == 2 and parts[1].casefold() in COUNTRY_NAMES:
            arr = _arrangement_from_phrase(tail)
            return loc_part, arr
    return None, None


def _arrangement_from_phrase(phrase: str) -> str | None:
    low = phrase.casefold()
    if "hybrid" in low and "remote" in low:
        return "Hybrid/remote"
    if "hybrid" in low:
        return "Hybrid"
    if "remote" in low:
        return "Remote"
    if "on-site" in low or "onsite" in low:
        return "on-site"
    return None


def _infer_work_arrangement(text: str, opening_lines: list[str]) -> str | None:
    mentions_hybrid = bool(re.search(r"\bhybrid\b", text, re.I))
    mentions_remote_role = bool(re.search(r"\b(?:role|position)\b.{0,100}\bremote\b", text, re.I))
    if mentions_hybrid and mentions_remote_role:
        return "Hybrid/remote"
    opening = " ".join(opening_lines)
    for token in ("remote", "hybrid", "on-site", "onsite"):
        if re.search(rf"\b{re.escape(token)}\b", opening, re.I):
            return "on-site" if token == "onsite" else token.title() if token in {"Hybrid", "Remote"} else token
    return None


def _extract_employment_type(candidate_lines: list[str]) -> str | None:
    joined = "\n".join(candidate_lines)
    for label in ("full-time", "part-time", "permanent", "contract", "internship", "temporary", "freelance"):
        if re.search(rf"\b{re.escape(label)}\b", joined, re.I):
            return label.title()
    return None


def _build_job_summary(lines: list[str], sections: dict[str, list[str]], job_title: str | None) -> str | None:
    summary_lines = sections.get("summary", [])
    if summary_lines:
        # Prefer substantive prose sentences when precede-by-tagline bullets exist
        prose = [line for line in summary_lines if len(line.split()) >= 7]
        chosen = prose if prose else summary_lines
        return " ".join(chosen).strip() or None

    opening = [
        line
        for line in lines[:6]
        if line != job_title and not re.search(r"^(job title|company|location|employment type|work arrangement)\s*[:\-]", line, re.I)
    ]
    return " ".join(opening[:2]).strip() or None


def _extract_experience_requirements(
    lines: list[str],
    section_by_line: dict[str, str],
) -> ExperienceRequirements:
    min_years: int | None = None
    max_years: int | None = None
    req_exp: list[str] = []
    pref_exp: list[str] = []

    for line in lines:
        low = line.casefold()
        section = section_by_line.get(line)
        if section in {"ignored", "benefits"}:
            continue
        is_pref = _is_preferred_line(line, section)
        is_req = _is_required_line(line, section)
        if section not in {"required", "preferred"} and not (is_pref or is_req):
            continue

        min_years, max_years = _update_year_bounds(low, min_years, max_years)
        if re.search(r"\byears?\b|\bexperience\b", low):
            target = pref_exp if is_pref else req_exp
            if line not in target:
                target.append(line)

    return ExperienceRequirements(
        minimum_years=min_years,
        maximum_years=max_years,
        required_experience=req_exp,
        preferred_experience=pref_exp,
    )


def _update_year_bounds(
    low_line: str,
    min_years: int | None,
    max_years: int | None,
) -> tuple[int | None, int | None]:
    range_match = re.search(r"(\d+)\s*(?:-|–|to)\s*(\d+)\s+years?", low_line)
    plus_match = re.search(r"(\d+)\s*\+\s*years?", low_line)
    ordinary = re.search(r"\b(\d+)\s+years?\b", low_line)

    if range_match:
        start, end = int(range_match.group(1)), int(range_match.group(2))
        min_years = start if min_years is None else max(min_years, start)
        max_years = end if max_years is None else min(max_years, end)
    elif plus_match:
        val = int(plus_match.group(1))
        min_years = val if min_years is None else max(min_years, val)
    elif ordinary and "experience" in low_line:
        val = int(ordinary.group(1))
        if any(cue in low_line for cue in ("up to", "maximum", "max of")):
            max_years = val if max_years is None else min(max_years, val)
        else:
            min_years = val if min_years is None else max(min_years, val)
    return min_years, max_years


def _extract_education_requirements(
    lines: list[str],
    section_by_line: dict[str, str],
) -> EducationRequirements:
    req_degrees: list[str] = []
    pref_degrees: list[str] = []
    req_fields: list[str] = []
    pref_fields: list[str] = []
    levels: list[tuple[str, bool]] = []

    for line in lines:
        is_pref = _is_preferred_line(line, section_by_line.get(line))
        for pattern, label in DEGREE_PATTERNS:
            match = pattern.search(line)
            if match:
                deg_target = pref_degrees if is_pref else req_degrees
                val = match.group(0)
                if val not in deg_target:
                    deg_target.append(val)
                levels.append((label, is_pref))
        _collect_study_fields(line, pref_fields if is_pref else req_fields)

    order = ("Diploma/Secondary", "Associate", "Bachelor's", "Master's", "Doctorate")
    min_level = next((lvl for lvl in order if any(x == lvl and not p for x, p in levels)), None)
    if min_level is None:
        min_level = next((lvl for lvl in order if any(x == lvl for x, _ in levels)), None)

    return EducationRequirements(
        minimum_education_level=min_level,
        required_degrees=req_degrees,
        preferred_degrees=pref_degrees,
        required_fields_of_study=req_fields,
        preferred_fields_of_study=pref_fields,
    )


def _collect_study_fields(line: str, target_fields: list[str]) -> None:
    match = re.search(
        r"(?:degree\s+in|major\s+in|field of study\s*[:\-]|"
        r"(?:bachelor'?s?|master'?s?|ph\.?d\.?|B\.?S\.?|M\.?S\.?|B\.?Sc\.?|M\.?Sc\.?)\s+in)"
        r"\s*([A-Za-z][A-Za-z &/,-]{2,150})",
        line,
        re.I,
    )
    if not match:
        return
    existing_lower = {x.casefold() for x in target_fields}
    for raw_part in re.split(r"\s*,\s*|\s+or\s+", match.group(1).strip(" .,:;"), flags=re.I):
        field = re.sub(r"^(?:or|and)\s+", "", raw_part.strip(" .,:;"), flags=re.I)
        if field and field.casefold() not in {"related field", "equivalent experience"} | existing_lower:
            target_fields.append(field)
            existing_lower.add(field.casefold())


def _extract_jd_certifications(
    lines: list[str],
    section_by_line: dict[str, str],
) -> JDCertificationGroup:
    req: list[str] = []
    pref: list[str] = []
    for line in lines:
        if CERT_CUES_RE.search(line):
            cleaned = strip_bullet(line)
            target = pref if _is_preferred_line(line, section_by_line.get(line)) else req
            if cleaned not in target:
                target.append(cleaned)
    return JDCertificationGroup(required=req, preferred=pref)


def _extract_jd_languages(
    lines: list[str],
    section_by_line: dict[str, str],
) -> list[JDLanguageItem]:
    by_lang: dict[str, JDLanguageItem] = {}
    for line in lines:
        for lang in SPOKEN_LANGUAGES:
            if re.search(rf"(?<!\w){re.escape(lang)}(?!\w)", line, re.I):
                is_pref = _is_preferred_line(line, section_by_line.get(line))
                by_lang[lang] = JDLanguageItem(
                    name=lang,
                    minimum_proficiency=extract_proficiency(line),
                    importance="preferred" if is_pref else "mandatory",
                )
    return list(by_lang.values())


def _classify_technical_requirements(skills: list[JDSkillItem]) -> TechnicalRequirements:
    buckets: dict[str, list[str]] = {
        "tools": [],
        "frameworks": [],
        "platforms": [],
        "methodologies": [],
    }
    mapping = {
        "tool": "tools",
        "framework": "frameworks",
        "platform": "platforms",
        "methodology": "methodologies",
    }
    for item in skills:
        if not item.name:
            continue
        bucket_name = mapping.get(classify_skill(item.name))
        if bucket_name and item.name not in buckets[bucket_name]:
            buckets[bucket_name].append(item.name)
    for key in buckets:
        buckets[key].sort(key=str.casefold)
    return TechnicalRequirements(**buckets)


def _extract_soft_skills(text: str) -> list[str]:
    return [
        term.title()
        for term in sorted(SOFT_SKILL_TERMS)
        if re.search(rf"(?<!\w){re.escape(term)}(?!\w)", text, re.I)
    ]


def _extract_benefits(benefit_lines: list[str], hinted_benefits: list[str]) -> list[str]:
    benefits: list[str] = list(hinted_benefits)
    seen = {b.casefold() for b in benefits}
    for line in benefit_lines:
        if CONTACT_LINE_RE.search(line) or EMAIL_RE.search(line):
            continue
        cleaned = strip_bullet(line)
        if not cleaned or cleaned.casefold() in {"permanent opportunity"}:
            continue
        loc_match = CITY_COUNTRY_ARRANGEMENT_RE.match(cleaned)
        if loc_match and len(loc_match.group(1).split(",")) == 2:
            parts = [p.strip() for p in loc_match.group(1).split(",")]
            if parts[1].casefold() in COUNTRY_NAMES:
                continue
        if cleaned.casefold() not in seen:
            seen.add(cleaned.casefold())
            benefits.append(cleaned)
    return benefits


def _extract_recruiter_contact(lines: list[str]) -> RecruiterContactInfo:
    for line in lines:
        match = CONTACT_LINE_RE.search(line)
        if match:
            email_m = EMAIL_RE.search(line)
            phone_m = PHONE_RE.search(line)
            return RecruiterContactInfo(
                name=match.group(1).strip(),
                email=email_m.group(0) if email_m else None,
                phone=phone_m.group(0).strip() if phone_m else None,
            )
    return RecruiterContactInfo()
