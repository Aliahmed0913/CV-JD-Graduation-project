"""Modular CV structured extraction service with flat, low-complexity helpers."""

from __future__ import annotations

import re
from datetime import date
from pathlib import Path

from app.exceptions import EmptyDocumentError
from app.schemas.common import ExtractionMetadata
from app.schemas.cv import (
    CareerInformation,
    CertificationItem,
    CVData,
    CVLanguageItem,
    CVSkillItem,
    EducationItem,
    PersonalInformation,
    ProjectItem,
    WorkExperienceItem,
)
from app.services.taxonomy import (
    COUNTRY_NAMES,
    CV_SECTIONS,
    DEGREE_PATTERNS,
    SPOKEN_LANGUAGES,
    canonicalize_skill_name,
    classify_skill,
    detect_document_language,
    detect_skills_in_text,
    split_into_sections,
)

BULLET_RE = re.compile(r"^\s*(?:[•●▪◦\ufffd*\-–—−]+|\d+[.)])\s*")
EMAIL_RE = re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.I)
URL_RE = re.compile(r"https?://[^\s|)>]+", re.I)
PHONE_RE = re.compile(r"(?<!\w)(?:\+?\d[\d\s().-]{7,}\d)(?!\w)")
DATE_TOKEN = (
    r"(?:(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|"
    r"Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\s+)?"
    r"(?:19|20)\d{2}"
)
DATE_RANGE_RE = re.compile(
    rf"(?P<start>{DATE_TOKEN})\s*(?:-|–|—|to|until)\s*(?P<end>{DATE_TOKEN}|present|current|now)",
    re.I,
)
NEGATIVE_SKILL_CONTEXT_RE = re.compile(
    r"\b(?:no experience with|no knowledge of|unfamiliar with|currently learning|"
    r"learning|interested in learning|seeking to learn)\b",
    re.I,
)
CERT_CUE_RE = re.compile(
    r"\b(certification|certificate|certified|SAL1|Security\+|CISSP|CISA|CEH|CompTIA|AWS Certified)\b",
    re.I,
)
ACHIEVEMENT_CUE_RE = re.compile(
    r"\b(increased|improved|reduced|achieved|delivered|saved|awarded|recognized|recognised)\b|\d+%",
    re.I,
)
ROLE_HEADER_CUE_RE = re.compile(
    r"\b(software engineer|developer|analyst|administrator|manager|consultant|designer|"
    r"specialist|intern|architect|technician|officer|scientist|programmer|engineer)\b",
    re.I,
)
HEADING_IGNORE = {"cv", "resume", "curriculum vitae", "about me"}


def strip_bullet(line: str) -> str:
    return BULLET_RE.sub("", line).strip()


def extract_proficiency(line: str) -> str | None:
    for term in ("native", "fluent", "beginner", "basic", "intermediate", "advanced", "expert", "proficient", "professional"):
        if re.search(rf"\b{term}\b", line, re.I):
            return term.title()
    return None


def parse_date_range(line: str) -> tuple[str | None, str | None, bool | None]:
    match = DATE_RANGE_RE.search(line)
    if not match:
        return None, None, None
    start = match.group("start")
    end = match.group("end")
    return start, end, end.casefold() in {"present", "current", "now"}


class CVExtractionService:
    """Extracts contract-validated CVData from normalized CV text."""

    def __init__(self, *, onet_data_dir: Path | None = None) -> None:
        self._onet_dir = onet_data_dir

    def extract(
        self,
        text: str,
        *,
        pages_processed: int | None = None,
        extraction_warnings: list[str] | None = None,
    ) -> CVData:
        if not text or not text.strip():
            raise EmptyDocumentError("No readable text was extracted from the CV.")

        sections, lines = split_into_sections(text, CV_SECTIONS)
        personal = _extract_personal_info(text, lines)
        skills = self._extract_skills(sections)
        work = self._extract_work_experience(sections.get("experience", []))
        edu_lines, inline_cert_lines = _separate_education_and_certs(sections.get("education", []))
        education = _extract_education(edu_lines)
        certifications = _extract_certifications([*sections.get("certifications", []), *inline_cert_lines])
        projects = self._extract_projects(sections.get("projects", []))
        languages = _extract_languages(sections.get("languages", []))
        summary = " ".join(sections.get("summary", [])).strip() or None
        career = _build_career_info(text, lines, summary, work)

        return CVData(
            personal_information=personal,
            professional_summary=summary,
            career_information=career,
            skills=skills,
            languages=languages,
            work_experience=work,
            education=education,
            projects=projects,
            certifications=certifications,
            achievements=[strip_bullet(x) for x in sections.get("achievements", []) if x.strip()],
            publications=[strip_bullet(x) for x in sections.get("publications", []) if x.strip()],
            volunteer_experience=[strip_bullet(x) for x in sections.get("volunteer", []) if x.strip()],
            additional_information=[strip_bullet(x) for x in sections.get("additional", []) if x.strip()],
            keywords=sorted({item.name for item in skills if item.name}, key=str.casefold),
            extraction_metadata=ExtractionMetadata(
                document_language=detect_document_language(text),
                pages_processed=pages_processed,
                extraction_warnings=list(extraction_warnings or []),
            ),
        )

    def _extract_skills(self, sections: dict[str, list[str]]) -> list[CVSkillItem]:
        positive_lines = [
            line
            for key in ("summary", "experience", "projects")
            for line in sections.get(key, [])
            if not NEGATIVE_SKILL_CONTEXT_RE.search(line)
        ]
        by_key: dict[str, CVSkillItem] = {}
        for line in positive_lines:
            for skill in detect_skills_in_text(line, self._onet_dir):
                by_key.setdefault(
                    skill.casefold(),
                    CVSkillItem(
                        name=skill,
                        category=classify_skill(skill),
                        proficiency=extract_proficiency(line),
                        evidence=line,
                    ),
                )
        for item in _parse_explicit_skill_lines(sections.get("skills", [])):
            if item.name:
                by_key.setdefault(item.name.casefold(), item)
        return sorted(by_key.values(), key=lambda x: (x.name or "").casefold())

    def _extract_work_experience(self, lines: list[str]) -> list[WorkExperienceItem]:
        if not lines:
            return []
        groups = _group_experience_blocks(lines)
        items = [self._build_work_item(group) for group in groups]
        return [item for item in items if item is not None]

    def _build_work_item(self, block: dict[str, object]) -> WorkExperienceItem | None:
        header = list(block.get("header", []))  # type: ignore[arg-type]
        date_line = str(block.get("date_line") or "")
        details = [str(x) for x in block.get("details", [])]  # type: ignore[union-attr]
        if not header and date_line:
            prefix = DATE_RANGE_RE.sub("", date_line).strip(" |,;–—-")
            if prefix:
                header = [prefix]
        title, company, location = _split_role_header(header)
        if not (title or company or details):
            return None

        all_lines = [*header, *([date_line] if date_line else []), *details]
        responsibilities = [strip_bullet(x) for x in details if BULLET_RE.match(x)]
        achievements = [x for x in responsibilities if ACHIEVEMENT_CUE_RE.search(x)]
        tech = sorted(detect_skills_in_text("\n".join(all_lines), self._onet_dir), key=str.casefold)
        start_date, end_date, is_current = parse_date_range(date_line)
        prose = " ".join(strip_bullet(x) for x in details if not BULLET_RE.match(x)) or None

        return WorkExperienceItem(
            job_title=title,
            company=company,
            location=location,
            start_date=start_date,
            end_date=end_date,
            is_current=is_current,
            description=prose,
            responsibilities=responsibilities,
            achievements=achievements,
            technologies=tech,
            evidence="\n".join(all_lines).strip() or None,
        )

    def _extract_projects(self, lines: list[str]) -> list[ProjectItem]:
        if not lines:
            return []
        groups: list[list[str]] = []
        current: list[str] = []
        for line in lines:
            is_new_title = (
                bool(current)
                and not BULLET_RE.match(line)
                and len(line.split()) <= 10
                and not line.endswith((".", "!", "?"))
            )
            if is_new_title:
                groups.append(current)
                current = [line]
            else:
                current.append(line)
        if current:
            groups.append(current)

        return [self._build_project_item(group) for group in groups]

    def _build_project_item(self, group: list[str]) -> ProjectItem:
        name = strip_bullet(group[0])
        body = group[1:]
        responsibilities = [strip_bullet(x) for x in body if BULLET_RE.match(x)]
        achievements = [x for x in responsibilities if ACHIEVEMENT_CUE_RE.search(x)]
        tech = sorted(detect_skills_in_text("\n".join(group), self._onet_dir), key=str.casefold)
        urls = URL_RE.findall("\n".join(group))
        return ProjectItem(
            name=name,
            description=" ".join(strip_bullet(x) for x in body) or None,
            technologies=tech,
            responsibilities=responsibilities,
            achievements=achievements,
            project_url=urls[0].rstrip(".,;)") if urls else None,
        )


def _extract_personal_info(text: str, lines: list[str]) -> PersonalInformation:
    email_match = EMAIL_RE.search(text)
    phone_match = PHONE_RE.search(text)
    urls = [u.rstrip(".,;)") for u in URL_RE.findall(text)]
    linkedin = next((u for u in urls if "linkedin.com" in u.casefold()), None)
    github = next((u for u in urls if "github.com" in u.casefold()), None)
    portfolio = next((u for u in urls if u not in {linkedin, github}), None)
    return PersonalInformation(
        full_name=_extract_candidate_name(lines[:8]),
        email=email_match.group(0) if email_match else None,
        phone=phone_match.group(0).strip() if phone_match else None,
        location=_extract_cv_location(lines[:12]),
        linkedin_url=linkedin,
        github_url=github,
        portfolio_url=portfolio,
    )


def _extract_candidate_name(top_lines: list[str]) -> str | None:
    for line in top_lines:
        candidate = re.sub(r"\s*[|•]\s*.*$", "", line).strip()
        if not (2 <= len(candidate) <= 60):
            continue
        if any(token in candidate for token in ("@", "http", ":")) or re.search(r"\d", candidate):
            continue
        if candidate.casefold() in HEADING_IGNORE:
            continue
        if re.search(r"\b(resume|curriculum vitae|software engineer|developer|analyst|student)\b", candidate, re.I):
            continue
        return candidate
    return None


def _extract_cv_location(top_lines: list[str]) -> str | None:
    labeled = _find_labeled_value(top_lines, ("Location", "Address"))
    if labeled:
        return labeled
    for line in top_lines:
        if not (PHONE_RE.search(line) or EMAIL_RE.search(line) or re.search(r"\b(linkedin|github|email)\b", line, re.I)):
            continue
        parsed = _parse_pipe_separated_location(line)
        if parsed:
            return parsed
    return None


def _parse_pipe_separated_location(line: str) -> str | None:
    for segment in line.split("|"):
        cleaned = EMAIL_RE.sub("", PHONE_RE.sub("", segment))
        cleaned = re.sub(r"\b(email|linkedin|github)\b", "", cleaned, flags=re.I).strip(" ,:;-")
        parts = [p.strip() for p in cleaned.split(",") if p.strip()]
        if len(parts) == 2 and all(re.fullmatch(r"[A-Za-z][A-Za-z .'-]*", p) for p in parts):
            if parts[0].casefold() in COUNTRY_NAMES and parts[1].casefold() not in COUNTRY_NAMES:
                return f"{parts[1]}, {parts[0]}"
            return ", ".join(parts)
    return None


def _find_labeled_value(lines: list[str], labels: tuple[str, ...]) -> str | None:
    for label in labels:
        pattern = re.compile(rf"^\s*{re.escape(label)}\s*[:\-]\s*(.+?)\s*$", re.I)
        for line in lines:
            match = pattern.search(line)
            if match:
                return match.group(1).strip()
    return None


def _parse_explicit_skill_lines(lines: list[str]) -> list[CVSkillItem]:
    merged = _merge_wrapped_bullets(lines)
    items: dict[str, CVSkillItem] = {}
    for line in merged:
        content = strip_bullet(line)
        if ":" in content:
            content = content.split(":", 1)[1]
        for raw_token in re.split(r"[,;|]", content):
            token = raw_token.strip(" \t.,:;|-–—")
            if not token or len(token) > 70 or len(token.split()) > 8:
                continue
            canonical = canonicalize_skill_name(token)
            items.setdefault(
                canonical.casefold(),
                CVSkillItem(
                    name=canonical,
                    category=classify_skill(canonical),
                    proficiency=None,
                    evidence=line,
                ),
            )
    return list(items.values())


def _merge_wrapped_bullets(lines: list[str]) -> list[str]:
    merged: list[str] = []
    for line in lines:
        if merged and not BULLET_RE.match(line) and BULLET_RE.match(merged[-1]):
            merged[-1] = f"{merged[-1]} {line}"
        else:
            merged.append(line)
    return merged


def _group_experience_blocks(lines: list[str]) -> list[dict[str, object]]:
    blocks: list[dict[str, object]] = []
    pending_header: list[str] = []
    current: dict[str, object] | None = None

    for line in lines:
        if DATE_RANGE_RE.search(line):
            if current is not None:
                blocks.append(current)
            current = {"header": pending_header[-3:], "date_line": line, "details": []}
            pending_header = []
        elif current is None:
            pending_header.append(line)
        elif _is_role_header(line) and bool(current["details"]):
            blocks.append(current)
            current = None
            pending_header = [line]
        else:
            current["details"].append(line)  # type: ignore[attr-defined]

    if current is not None:
        blocks.append(current)
    elif len(pending_header) >= 2:
        blocks.append({"header": pending_header[:1], "date_line": "", "details": pending_header[1:]})
    return blocks


def _is_role_header(line: str) -> bool:
    if BULLET_RE.match(line) or len(line) > 100 or len(line.split()) > 12:
        return False
    return bool(ROLE_HEADER_CUE_RE.search(line) or re.search(r"\b(at|@)\s+[A-Z]", line))


def _split_role_header(header_lines: list[str]) -> tuple[str | None, str | None, str | None]:
    if not header_lines:
        return None, None, None
    parts = [x.strip() for x in re.split(r"\s*[|•]\s*", " | ".join(header_lines[-3:])) if x.strip()]
    title = parts[0] if parts else None
    company = parts[1] if len(parts) > 1 else None
    if title and re.search(r"\s+at\s+", title, re.I):
        before, after = re.split(r"\s+at\s+", title, maxsplit=1, flags=re.I)
        title, company = before.strip(), company or after.strip()
    location = parts[2] if len(parts) > 2 else None
    return title, company, location


def _separate_education_and_certs(lines: list[str]) -> tuple[list[str], list[str]]:
    certs = [line for line in lines if CERT_CUE_RE.search(line)]
    edu = [line for line in lines if line not in certs]
    return edu, certs


def _extract_education(lines: list[str]) -> list[EducationItem]:
    if not lines:
        return []
    groups: list[list[str]] = []
    current: list[str] = []
    for line in lines:
        has_deg = any(p.search(line) for p, _ in DEGREE_PATTERNS)
        has_inst = bool(re.search(r"\b(university|college|institute|school|academy)\b", line, re.I))
        if len(current) >= 2 and (has_deg or has_inst):
            groups.append(current)
            current = []
        current.append(line)
    if current:
        groups.append(current)

    records = [_build_education_item(group) for group in groups]
    return [r for r in records if any((r.degree, r.institution, r.field_of_study))]


def _build_education_item(lines: list[str]) -> EducationItem:
    joined = " | ".join(lines)
    degree, level = next(
        ((m.group(0), label) for pattern, label in DEGREE_PATTERNS if (m := pattern.search(joined))),
        (None, None),
    )
    institution = _find_institution(lines)
    field_match = re.search(
        r"(?:major(?:ed)? in|field of study\s*[:\-]|speciali[sz]ation in|"
        r"(?:bachelor(?:'s)?|master(?:'s)?|ph\.?d\.?|associate(?:'s)?)\s+(?:degree\s+)?in|"
        r"(?:B\.?Sc\.?|B\.?S\.?|B\.?A\.?|M\.?Sc\.?|M\.?S\.?|M\.?A\.?)\s+(?:in\s+)?)"
        r"([^|,;]+)",
        joined,
        re.I,
    )
    date_line = next((x for x in lines if DATE_RANGE_RE.search(x)), "")
    start, end, _ = parse_date_range(date_line)
    grade_match = re.search(r"\b(?:GPA|CGPA|grade)\s*[:\-]?\s*([\d.]+(?:\s*/\s*[\d.]+)?)", joined, re.I)
    return EducationItem(
        degree=degree,
        field_of_study=field_match.group(1).strip() if field_match else None,
        institution=institution,
        education_level=level,
        start_date=start,
        end_date=end,
        grade=grade_match.group(1) if grade_match else None,
    )


def _find_institution(lines: list[str]) -> str | None:
    inst_re = re.compile(r"\b(university|college|institute|school|academy)\b", re.I)
    for line in lines:
        for part in re.split(r"\s*[|,;]\s*", line):
            cleaned = strip_bullet(part).strip()
            if inst_re.search(cleaned):
                return cleaned
    return None


def _extract_certifications(lines: list[str]) -> list[CertificationItem]:
    certs: list[CertificationItem] = []
    for line in lines:
        cleaned = strip_bullet(line)
        if not cleaned:
            continue
        year_match = re.search(r"\b(?:19|20)\d{2}\b", cleaned)
        name = cleaned[: year_match.start()].strip(" -:,") if year_match else cleaned
        certs.append(
            CertificationItem(
                name=name or cleaned,
                issue_date=year_match.group(0) if year_match else None,
            )
        )
    return certs


def _extract_languages(lines: list[str]) -> list[CVLanguageItem]:
    records: list[CVLanguageItem] = []
    for line in lines:
        for lang in SPOKEN_LANGUAGES:
            if re.search(rf"(?<!\w){re.escape(lang)}(?!\w)", line, re.I):
                records.append(CVLanguageItem(name=lang, proficiency=extract_proficiency(line)))
    return records


def _build_career_info(
    text: str,
    lines: list[str],
    summary: str | None,
    work: list[WorkExperienceItem],
) -> CareerInformation:
    current_title = work[0].job_title if work else _find_labeled_value(lines[:10], ("Current Job Title",))
    context = f"{current_title or ''} {summary or ''}"
    seniority = _detect_seniority(context)
    explicit_years = _extract_explicit_years(text)
    computed_years = _compute_years_from_work(work)
    return CareerInformation(
        current_job_title=current_title,
        seniority_level=seniority,
        total_experience_years=explicit_years if explicit_years is not None else computed_years,
    )


def _detect_seniority(context: str) -> str | None:
    levels = (
        ("Intern", r"\bintern\b"),
        ("Entry-level", r"\b(entry[- ]level|junior|graduate)\b"),
        ("Mid-level", r"\bmid[- ]level\b"),
        ("Senior", r"\bsenior\b"),
        ("Lead", r"\blead\b"),
        ("Manager", r"\bmanager\b"),
        ("Director", r"\bdirector\b"),
    )
    for label, pattern in levels:
        if re.search(pattern, context, re.I):
            return label
    return None


def _extract_explicit_years(text: str) -> float | None:
    patterns = (
        r"(?:over|more than|at least|minimum of)\s+(\d+(?:\.\d+)?)\s*\+?\s+years?",
        r"(\d+(?:\.\d+)?)\s*\+\s*years?",
        r"(\d+(?:\.\d+)?)\s+years?\s+(?:of\s+)?(?:professional\s+)?experience",
    )
    matches = [float(val) for pat in patterns for val in re.findall(pat, text, re.I)]
    return max(matches) if matches else None


def _compute_years_from_work(entries: list[WorkExperienceItem]) -> float | None:
    intervals: list[tuple[int, int]] = []
    for entry in entries:
        if not entry.start_date or not entry.end_date:
            continue
        start_idx = _to_month_index(entry.start_date, as_end=False)
        end_idx = _to_month_index(entry.end_date, as_end=True)
        if start_idx is not None and end_idx is not None and end_idx >= start_idx:
            intervals.append((start_idx, end_idx))
    if not intervals:
        return None
    intervals.sort()
    merged: list[list[int]] = []
    for s_idx, e_idx in intervals:
        if not merged or s_idx > merged[-1][1] + 1:
            merged.append([s_idx, e_idx])
        else:
            merged[-1][1] = max(merged[-1][1], e_idx)
    months = sum(end - start + 1 for start, end in merged)
    return round(months / 12, 1)


def _to_month_index(raw: str, *, as_end: bool) -> int | None:
    val = raw.strip()
    if val.casefold() in {"present", "current", "now"}:
        today = date.today()
        return today.year * 12 + today.month - 1
    year_match = re.search(r"(?:19|20)\d{2}", val)
    if not year_match:
        return None
    months = {
        "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
        "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
    }
    month_num = next((num for abbr, num in months.items() if re.search(rf"\b{abbr}[a-z]*\b", val, re.I)), None)
    resolved_month = month_num if month_num is not None else (12 if as_end else 1)
    return int(year_match.group(0)) * 12 + resolved_month - 1
