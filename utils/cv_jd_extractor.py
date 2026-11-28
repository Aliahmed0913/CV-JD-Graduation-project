"""Rule-based CV and job-description extraction without external AI services."""
from __future__ import annotations

import re
from datetime import date
from typing import Any, Iterable
from utils.onet_reference import find_onet_terms

# Keep this fallback vocabulary modest and editable. The existing O*NET-backed
# PhraseMatcher is used in addition when the project is run inside the source repo.
SKILL_ALIASES: dict[str, tuple[str, ...]] = {
    "Python": ("python",), "Java": ("java",), "JavaScript": ("javascript", "js"),
    "TypeScript": ("typescript",), "C++": ("c++",), "C#": ("c#",),
    "SQL": ("sql", "structured query language"), "HTML": ("html",), "CSS": ("css",),
    "React": ("react", "react.js", "reactjs"), "Angular": ("angular",),
    "Vue.js": ("vue.js", "vuejs"), "Node.js": ("node.js", "nodejs"),
    "Django": ("django",), "Flask": ("flask",), "FastAPI": ("fastapi",),
    "Spring": ("spring framework", "spring boot"), ".NET": (".net", "dotnet"),
    "PostgreSQL": ("postgresql", "postgres"), "MySQL": ("mysql",),
    "MongoDB": ("mongodb",), "Redis": ("redis",), "Microsoft SQL Server": ("sql server", "mssql"),
    "AWS": ("aws", "amazon web services"), "Microsoft Azure": ("azure",),
    "Google Cloud": ("google cloud", "gcp"), "Docker": ("docker",),
    "Kubernetes": ("kubernetes", "k8s"), "Git": ("git",), "GitHub": ("github",),
    "Linux": ("linux",), "Windows": ("windows",), "REST API": ("rest api", "restful api"),
    "GraphQL": ("graphql",), "TensorFlow": ("tensorflow",), "PyTorch": ("pytorch",),
    "scikit-learn": ("scikit-learn", "scikit learn", "sklearn"), "Pandas": ("pandas",),
    "NumPy": ("numpy",), "Excel": ("microsoft excel", "excel"),
    "Power BI": ("power bi",), "Tableau": ("tableau",), "Jira": ("jira",),
    "Agile": ("agile",), "Scrum": ("scrum",), "CI/CD": ("ci/cd", "continuous integration", "continuous delivery"),
    "Splunk": ("splunk",), "Wazuh": ("wazuh",), "Wireshark": ("wireshark",),
    "Sysmon": ("sysmon",), "PowerShell": ("powershell",),
    "Windows Event Logs": ("windows event logs", "windows events"),
    "PowerShell Logging": ("powershell logging",), "HTTP/HTTPS": ("http/https",),
    "OpenVAS": ("openvas",), "Nmap": ("nmap",), "Kerberoasting": ("kerberoasting",),
    "AS-REP Roasting": ("as-rep roasting", "asrep roasting"),
    "Log Correlation": ("log correlation",), "Custom Detection Rules": ("custom detection rules",),
    "Detection Tuning": ("detection tuning",), "Alert Triage": ("alert triage",),
    "Incident Investigation": ("incident investigation",), "Incident Documentation": ("incident documentation",),
    "IOC Analysis": ("ioc analysis",), "Attack Timeline Reconstruction": ("attack timeline reconstruction",),
    "Active Directory": ("active directory",), "BloodHound": ("bloodhound",),
    "SharpHound": ("sharphound",), "Kerberos": ("kerberos",), "LDAP": ("ldap",),
    "DNS": ("dns",), "TCP/IP": ("tcp/ip",), "Chronicle": ("chronicle",),
    "Microsoft Sentinel": ("sentinel", "microsoft sentinel"), "Elastic": ("elastic",),
    "Databricks": ("databricks",), "Jupyter Notebook": ("jupyter notebook", "jupyter notebooks"),
    "UEBA": ("ueba", "user and entity behavior analytics"), "SOAR": ("soar",),
    "DLP": ("dlp", "data loss prevention"), "IDS/IPS": ("ids/ips",),
    "macOS": ("macos", "mac os", "mac"), "Firewall": ("firewall", "firewalls"),
    "Data Analysis": ("data analysis", "analyzing large data sets", "data set analysis"),
    "Data Processing": ("data processing",), "Digital Forensics": ("digital forensics",),
    "Threat Intelligence": ("threat intelligence",),
    "Threat Hunting": ("threat hunting", "hunting concepts"),
    "Security Automation": ("security automation",),
    "Information Security": ("information security",), "Data Privacy": ("data privacy",),
    "Analytical Methods": ("analytical methods",), "Creative Thinking": ("creative thinking", "think creatively"),
    "Judgment": ("judgment", "judgement"), "Objectivity": ("objectivity",), "Discretion": ("discretion",),
    "Go": ("golang", "go programming language"),
    "SIEM": ("siem",), "Incident Response": ("incident response",),
    "MITRE ATT&CK": ("mitre att&ck", "mitre attack"),
    "Communication": ("communication", "verbal communication", "written communication"),
    "Teamwork": ("teamwork", "collaboration"), "Problem Solving": ("problem solving", "problem-solving"),
    "Critical Thinking": ("critical thinking",), "Leadership": ("leadership",),
    "Time Management": ("time management",), "Analytical Skills": ("analytical skills", "analysis skills"),
}

SKILL_CATEGORIES = {
    "programming_language": {"Python", "Java", "JavaScript", "TypeScript", "C++", "C#", "SQL", "HTML", "CSS"},
    "framework": {"React", "Angular", "Vue.js", "Django", "Flask", "FastAPI", "Spring", ".NET"},
    "database": {"PostgreSQL", "MySQL", "MongoDB", "Redis", "Microsoft SQL Server"},
    "platform": {"AWS", "Microsoft Azure", "Google Cloud", "Linux", "Windows", "macOS", "Active Directory"},
    "tool": {"Docker", "Kubernetes", "Git", "GitHub", "Excel", "Power BI", "Tableau", "Jira", "Splunk", "Wazuh", "Wireshark", "Sysmon", "PowerShell", "BloodHound", "SharpHound", "Chronicle", "Microsoft Sentinel", "Elastic", "Databricks", "Jupyter Notebook", "Firewall", "Firewalls", "IDS/IPS", "Windows Event Logs", "PowerShell Logging", "OpenVAS", "Nmap"},
    "methodology": {"Agile", "Scrum", "CI/CD", "MITRE ATT&CK", "UEBA", "SOAR", "DLP", "Security Automation", "Threat Intelligence", "Threat Hunting"},
    "soft_skill": {"Communication", "Teamwork", "Problem Solving", "Critical Thinking", "Leadership", "Time Management", "Analytical Skills", "Creative Thinking", "Judgment", "Objectivity", "Discretion"},
}

SOFT_SKILLS = {
    "communication", "teamwork", "collaboration", "problem solving", "problem-solving",
    "critical thinking", "leadership", "time management", "analytical skills",
    "adaptability", "attention to detail", "creativity", "decision making", "decision-making",
    "interpersonal skills", "organizational skills", "presentation skills",
    "creative thinking", "think creatively", "judgment", "judgement", "objectivity", "discretion",
}

LANGUAGES = ("English", "Arabic", "French", "German", "Spanish", "Italian", "Chinese", "Mandarin", "Turkish", "Russian", "Japanese", "Portuguese", "Hindi", "Dutch")
DEGREE_PATTERNS = (
    (r"\b(ph\.?d\.?|doctorate|doctoral)\b", "Doctorate"),
    (r"\b(master'?s?|m\.?s\.?|m\.?sc\.?|mba|m\.?a\.?)\b", "Master's"),
    (r"\b(bachelor'?s?|b\.?s\.?|b\.?sc\.?|b\.?a\.?|beng|btech)\b", "Bachelor's"),
    # Bare "as" is common prose, so only match punctuated A.S./A.A. abbreviations.
    (r"\b(associate'?s?|A\.S\.|A\.A\.)(?!\w)", "Associate"),
    (r"\b(diploma|high school|secondary school)\b", "Diploma/Secondary"),
)

CV_SECTIONS = {
    "summary": {"summary", "professional summary", "profile", "professional profile", "objective", "career objective", "about me"},
    "skills": {"skills", "technical skills", "core skills", "key skills", "core competencies", "competencies", "areas of expertise", "technical competencies"},
    "experience": {"experience", "work experience", "professional experience", "employment history", "work history", "career history"},
    "education": {"education", "educational background", "academic background", "academic qualifications", "education & certification"},
    "projects": {"projects", "personal projects", "academic projects", "selected projects", "hands-on security projects"},
    "certifications": {"certifications", "certificates", "licenses", "licences"},
    "languages": {"languages", "language skills"},
    "achievements": {"achievements", "awards", "honors", "honours"},
    "publications": {"publications", "research publications"},
    "volunteer": {"volunteer experience", "volunteering", "community involvement"},
    "additional": {"additional information", "other information", "interests", "activities"},
}

JD_SECTIONS = {
    "summary": {"job summary", "role summary", "about the role", "role overview", "overview", "about the job", "position overview", "who we are", "about stripe", "about the team"},
    "responsibilities": {"responsibilities", "key responsibilities", "duties", "what you will do", "what you'll do", "your responsibilities", "the role"},
    "required": {"requirements", "qualifications", "required qualifications", "minimum qualifications", "minimum requirements", "what we're looking for", "what we are looking for", "must have", "required skills"},
    "preferred": {"preferred qualifications", "preferred skills", "nice to have", "desirable skills", "bonus points", "preferred requirements"},
    "profile": {"who you are"},
    "ignored": {"hybrid work at stripe", "in-office expectations", "working remotely at stripe", "pay and benefits", "apply now"},
    "skills": {"skills", "technical skills", "technical requirements", "required technical skills"},
    "education": {"education", "educational requirements", "academic requirements"},
    "certifications": {"certifications", "certificates", "licenses", "licences"},
    "languages": {"languages", "language requirements"},
    "soft_skills": {"soft skills", "personal attributes", "key competencies"},
    "benefits": {"benefits", "what we offer"},
}

SECTION_HEADING_IGNORE = {"cv", "resume", "curriculum vitae", "job description", "about us", "company", "about the job", "who we are", "about stripe", "about the team"}
BULLET_RE = re.compile(r"^\s*(?:[•●▪◦\ufffd*\-–—−]+|\d+[.)])\s*")
EMAIL_RE = re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.I)
URL_RE = re.compile(r"https?://[^\s|)>]+", re.I)
PHONE_RE = re.compile(r"(?<!\w)(?:\+?\d[\d\s().-]{7,}\d)(?!\w)")
DATE_TOKEN = r"(?:(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\s+)?(?:19|20)\d{2}"
DATE_RANGE_RE = re.compile(rf"(?P<start>{DATE_TOKEN})\s*(?:-|–|—|to|until)\s*(?P<end>{DATE_TOKEN}|present|current|now)", re.I)


def _clean_line(line: str) -> str:
    line = line.replace("\u2022", "•").strip()
    line = re.sub(r"\s+", " ", line)
    return line


def _strip_bullet(line: str) -> str:
    return BULLET_RE.sub("", line).strip()


def _heading_key(line: str, aliases: dict[str, set[str]]) -> str | None:
    candidate = line.strip().strip(":|•*-–— ").casefold()
    candidate = candidate.replace("’", "'").replace("‘", "'")
    candidate = re.sub(r"\s+", " ", candidate)
    if len(candidate) > 65 or not candidate:
        return None
    for key, names in aliases.items():
        if candidate in names:
            return key
    return None


def _split_sections(text: str, aliases: dict[str, set[str]]) -> tuple[dict[str, list[str]], list[str]]:
    sections: dict[str, list[str]] = {key: [] for key in aliases}
    all_lines = [_clean_line(x) for x in text.replace("\r", "\n").split("\n")]
    all_lines = [x for x in all_lines if x]
    current = "general"
    sections[current] = []
    for line in all_lines:
        key = _heading_key(line, aliases)
        if key:
            current = key
            continue
        if current not in sections:
            sections[current] = []
        sections[current].append(line)
    return sections, all_lines


def _label_value(lines: Iterable[str], label: str) -> str | None:
    pattern = re.compile(rf"^\s*{re.escape(label)}\s*[:\-]\s*(.+?)\s*$", re.I)
    for line in lines:
        match = pattern.search(line)
        if match:
            return match.group(1).strip()
    return None


COUNTRY_NAMES = {
    "egypt", "united states", "usa", "united kingdom", "uk", "canada", "australia",
    "india", "saudi arabia", "united arab emirates", "uae", "germany", "france",
    "italy", "spain", "netherlands", "turkey", "jordan", "kuwait", "qatar",
}


def _extract_cv_location(lines: list[str]) -> str | None:
    """Extract a labeled location or a location paired with contact details."""
    labeled = _label_value(lines[:12], "Location") or _label_value(lines[:12], "Address")
    if labeled:
        return labeled
    for line in lines[:12]:
        if not (PHONE_RE.search(line) or EMAIL_RE.search(line) or re.search(r"\b(linkedin|github|email)\b", line, re.I)):
            continue
        segments = [part.strip() for part in line.split("|") if part.strip()]
        for segment in segments:
            segment = EMAIL_RE.sub("", segment)
            segment = PHONE_RE.sub("", segment)
            segment = re.sub(r"\b(email|linkedin|github)\b", "", segment, flags=re.I).strip(" ,:;-")
            parts = [part.strip() for part in segment.split(",") if part.strip()]
            if len(parts) == 2 and all(re.fullmatch(r"[A-Za-z][A-Za-z .'-]*", part) for part in parts):
                if parts[0].casefold() in COUNTRY_NAMES and parts[1].casefold() not in COUNTRY_NAMES:
                    return f"{parts[1]}, {parts[0]}"
                return ", ".join(parts)
    return None


def _extract_language(text: str) -> str | None:
    arabic = len(re.findall(r"[\u0600-\u06FF]", text))
    latin = len(re.findall(r"[A-Za-z]", text))
    if arabic and latin and arabic > latin * 0.25:
        return "Mixed Arabic/English"
    if arabic and arabic > latin:
        return "Arabic"
    if latin:
        return "English"
    return None


def _fallback_skills(text: str) -> set[str]:
    found: set[str] = set()
    for canonical, aliases in SKILL_ALIASES.items():
        for alias in aliases:
            # Use token boundaries so short skills such as SQL don't match inside other words.
            pattern = rf"(?<![\w]){re.escape(alias)}(?![\w])"
            if re.search(pattern, text, re.I):
                found.add(canonical)
                break
    return found


def _existing_project_skills(text: str) -> set[str]:
    try:
        return find_onet_terms(text)
    except Exception:
        return set()


def _skill_names(text: str) -> set[str]:
    names = _fallback_skills(text)
    names.update(_existing_project_skills(text))
    if re.search(r"(?<!\w)Go(?!\w)", text) and re.search(r"\b(programming|scripting|languages?)\b", text, re.I):
        names.add("Go")
    return names


def _find_evidence(skill: str, lines: Iterable[str]) -> str | None:
    aliases = SKILL_ALIASES.get(skill, (skill,))
    for line in lines:
        for alias in aliases:
            if re.search(rf"(?<![\w]){re.escape(alias)}(?![\w])", line, re.I):
                return line
        if re.search(rf"(?<![\w]){re.escape(skill)}(?![\w])", line, re.I):
            return line
    return None


def _category(skill: str) -> str:
    for category, members in SKILL_CATEGORIES.items():
        if skill in members:
            return category
    return "technical_skill"


def _skills_in_text(text: str, lines: list[str]) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for skill in sorted(_skill_names(text), key=str.casefold):
        evidence = _find_evidence(skill, lines)
        if evidence:
            records.append({"name": skill, "category": _category(skill), "proficiency": None, "evidence": evidence})
    return records


def _explicit_skill_section_records(lines: list[str]) -> list[dict[str, Any]]:
    """Treat comma-separated entries under an explicit CV skills heading as skills."""
    records: dict[str, dict[str, Any]] = {}
    merged_lines: list[str] = []
    for line in lines:
        if merged_lines and not BULLET_RE.match(line) and BULLET_RE.match(merged_lines[-1]):
            # PDF text extraction often wraps one bullet onto multiple physical lines.
            merged_lines[-1] = f"{merged_lines[-1]} {line}"
        else:
            merged_lines.append(line)
    for line in merged_lines:
        content = _strip_bullet(line)
        if ":" in content:
            content = content.split(":", 1)[1]
        for value in re.split(r"[,;|]", content):
            name = value.strip(" \t.,:;|-–—")
            if not name or len(name) > 70 or len(name.split()) > 8:
                continue
            canonical = next(
                (skill for skill, aliases in SKILL_ALIASES.items()
                 if name.casefold() == skill.casefold()
                 or any(name.casefold() == alias.casefold() for alias in aliases)),
                name,
            )
            records.setdefault(canonical.casefold(), {
                "name": canonical,
                "category": _category(canonical),
                "proficiency": None,
                "evidence": line,
            })
    return sorted(records.values(), key=lambda item: item["name"].casefold())


def _responsibility_items(lines: list[str]) -> list[tuple[str, str]]:
    """Split prose duty paragraphs into evidence-sized sentences and drop promo text."""
    output: list[tuple[str, str]] = []
    promotional = re.compile(r"\bthis role plays a critical part\b|\bunprecedented opportunity\b", re.I)
    for line in lines:
        source = _strip_bullet(line)
        sentences = re.split(r"(?<=[.!?])\s+(?=[A-Z])", source)
        for sentence in sentences:
            task = sentence.strip()
            if len(task) >= 8 and not promotional.search(task):
                output.append((task, sentence.strip() if len(sentences) > 1 else line))
    return output


def _positive_cv_skill_lines(lines: list[str]) -> list[str]:
    """Keep skills explicitly listed or described without a negative/learning cue."""
    negative_context = re.compile(
        r"\b(?:no experience with|no knowledge of|unfamiliar with|learning|"
        r"interested in learning|seeking to learn|exposure to)\b",
        re.I,
    )
    return [line for line in lines if not negative_context.search(line)]


def _preferred_context(line: str, section: str | None = None) -> bool:
    cues = r"\b(?:preferred|preferably|desirable|ideally)\b|nice to have|bonus points?|would be an advantage|\ba plus\b"
    return (section == "preferred") or bool(re.search(cues, line, re.I))


def _required_context(line: str, section: str | None = None) -> bool:
    cues = ("required", "must have", "mandatory", "must be able", "minimum requirement", "essential")
    return (section == "required") or any(cue in line.casefold() for cue in cues)


def _proficiency(line: str) -> str | None:
    for term in ("beginner", "basic", "intermediate", "advanced", "expert", "proficient", "professional"):
        if re.search(rf"\b{term}\b", line, re.I):
            return term.title()
    return None


def _date_parts(line: str) -> tuple[str | None, str | None, bool | None]:
    match = DATE_RANGE_RE.search(line)
    if not match:
        return None, None, None
    start = match.group("start")
    end = match.group("end")
    is_current = end.casefold() in {"present", "current", "now"}
    return start, end, is_current


def _looks_like_role_header(line: str) -> bool:
    if BULLET_RE.match(line) or len(line) > 100 or len(line.split()) > 12:
        return False
    if re.search(r"\b(software engineer|developer|analyst|administrator|manager|consultant|designer|specialist|intern|architect|technician|officer|scientist|programmer|support engineer|security engineer)\b", line, re.I):
        return True
    return bool(re.search(r"\b(at|@)\s+[A-Z]", line))


def _split_header(header_lines: list[str]) -> tuple[str | None, str | None, str | None]:
    clean = [x for x in header_lines if x]
    if not clean:
        return None, None, None
    joined = " | ".join(clean[-3:])
    parts = [x.strip() for x in re.split(r"\s*[|•]\s*", joined) if x.strip()]
    title = parts[0] if parts else None
    company = parts[1] if len(parts) > 1 else None
    if title and re.search(r"\s+at\s+", title, re.I):
        before, after = re.split(r"\s+at\s+", title, maxsplit=1, flags=re.I)
        title, company = before.strip(), company or after.strip()
    location = None
    for item in parts[2:]:
        if re.search(r"\b(city|cairo|riyadh|remote|egypt|saudi|uae|london|new york)\b", item, re.I):
            location = item
            break
    return title, company, location


def _parse_work_experience(lines: list[str]) -> list[dict[str, Any]]:
    if not lines:
        return []
    entries: list[dict[str, Any]] = []
    pending_header: list[str] = []
    current: dict[str, Any] | None = None

    def finish(item: dict[str, Any] | None) -> None:
        if not item:
            return
        header = item.get("header", [])
        date_line = item.get("date_line", "")
        # Some CVs put the role and date range on the same line. Recover the role
        # text before the date range when no separate header line was found.
        if not header and date_line:
            prefix = DATE_RANGE_RE.sub("", date_line).strip(" |,;–—-")
            if prefix:
                header = [prefix]
        title, company, location = _split_header(header)
        detail_lines = item.get("details", [])
        all_lines = [*header, *([date_line] if date_line else []), *detail_lines]
        if not any([title, company, detail_lines]):
            return
        responsibilities = [_strip_bullet(x) for x in detail_lines if BULLET_RE.match(x)]
        achievements = [x for x in responsibilities if re.search(r"\b(increased|improved|reduced|achieved|delivered|saved|awarded|recognized|recognised)\b|\d+%", x, re.I)]
        technologies = sorted(_skill_names("\n".join(all_lines)), key=str.casefold)
        start_date, end_date, is_current = _date_parts(date_line)
        description = " ".join(_strip_bullet(x) for x in detail_lines if not BULLET_RE.match(x)) or None
        evidence = "\n".join(all_lines).strip() or None
        entries.append({
            "job_title": title,
            "company": company,
            "location": location,
            "employment_type": None,
            "start_date": start_date,
            "end_date": end_date,
            "is_current": is_current,
            "description": description,
            "responsibilities": responsibilities,
            "achievements": achievements,
            "technologies": technologies,
            "evidence": evidence,
        })

    for line in lines:
        if DATE_RANGE_RE.search(line):
            if current:
                finish(current)
                current = None
            current = {"header": pending_header[-3:], "date_line": line, "details": []}
            pending_header = []
            continue
        if current is None:
            pending_header.append(line)
        elif _looks_like_role_header(line) and current["details"]:
            finish(current)
            current = None
            pending_header = [line]
        else:
            current["details"].append(line)
    if current:
        finish(current)
    elif pending_header:
        # Fallback for CVs that list roles but omit date ranges.
        if len(pending_header) >= 2:
            header = pending_header[:1]
            details = pending_header[1:]
            title, company, location = _split_header(header)
            entries.append({
                "job_title": title, "company": company, "location": location,
                "employment_type": None, "start_date": None, "end_date": None, "is_current": None,
                "description": " ".join(_strip_bullet(x) for x in details if not BULLET_RE.match(x)) or None,
                "responsibilities": [_strip_bullet(x) for x in details if BULLET_RE.match(x)],
                "achievements": [], "technologies": sorted(_skill_names("\n".join(pending_header)), key=str.casefold),
                "evidence": "\n".join(pending_header),
            })
    return entries


def _parse_education(lines: list[str]) -> list[dict[str, Any]]:
    if not lines:
        return []
    records: list[dict[str, Any]] = []
    current: list[str] = []
    for line in lines:
        degree_found = any(re.search(pattern, line, re.I) for pattern, _ in DEGREE_PATTERNS)
        institution_found = re.search(r"\b(university|college|institute|school|academy)\b", line, re.I)
        if current and (degree_found or institution_found) and len(current) >= 2:
            records.append(_education_record(current))
            current = []
        current.append(line)
    if current:
        record = _education_record(current)
        if any(record.values()):
            records.append(record)
    return records


def _education_record(lines: list[str]) -> dict[str, Any]:
    joined = " | ".join(lines)
    degree = None
    level = None
    for pattern, label in DEGREE_PATTERNS:
        match = re.search(pattern, joined, re.I)
        if match:
            degree = match.group(0)
            level = label
            break
    institution = None
    for line in lines:
        for part in re.split(r"\s*[|,;]\s*", line):
            part = _strip_bullet(part).strip()
            if re.search(r"\b(university|college|institute|school|academy)\b", part, re.I):
                institution = part.strip()
                break
        if institution:
            break
    field = None
    for line in lines:
        m = re.search(
            r"(?:major(?:ed)? in|field of study\s*[:\-]|speciali[sz]ation in|"
            r"(?:bachelor(?:'s)?|master(?:'s)?|ph\.?d\.?|associate(?:'s)?)\s+(?:degree\s+)?in|"
            r"(?:B\.?Sc\.?|B\.?S\.?|B\.?A\.?|M\.?Sc\.?|M\.?S\.?|M\.?A\.?)\s+(?:in\s+)?)"
            r"([^|,;]+)",
            line,
            re.I,
        )
        if m:
            field = m.group(1).strip()
            break
    dates = next((x for x in lines if DATE_RANGE_RE.search(x)), "")
    start, end, _ = _date_parts(dates)
    grade_match = re.search(r"\b(?:GPA|CGPA|grade)\s*[:\-]?\s*([\d.]+(?:\s*/\s*[\d.]+)?)", joined, re.I)
    return {
        "degree": degree,
        "field_of_study": field,
        "institution": institution,
        "education_level": level,
        "start_date": start,
        "end_date": end,
        "grade": grade_match.group(1) if grade_match else None,
    }


def _parse_named_entries(lines: list[str]) -> list[dict[str, Any]]:
    """Group project titles with their source descriptions, bullets, and technologies."""
    if not lines:
        return []
    groups: list[list[str]] = []
    current: list[str] = []
    for line in lines:
        if current and not BULLET_RE.match(line) and len(line.split()) <= 10 and not re.search(r"[.!?]$", line):
            groups.append(current)
            current = [line]
        else:
            current.append(line)
    if current:
        groups.append(current)
    output = []
    for group in groups:
        name = _strip_bullet(group[0])
        source_body = group[1:]
        body = [_strip_bullet(x) for x in source_body]
        text = " ".join(body) or None
        responsibilities = [_strip_bullet(x) for x in source_body if BULLET_RE.match(x)]
        achievement_cue = re.compile(r"\b(increased|improved|reduced|achieved|delivered|saved|awarded|recognized|recognised)\b|\d+%", re.I)
        achievements = [item for item in responsibilities if achievement_cue.search(item)]
        skills = sorted(_skill_names("\n".join(group)), key=str.casefold)
        output.append({
            "name": name,
            "description": text,
            "role": None,
            "technologies": skills,
            "responsibilities": responsibilities,
            "achievements": achievements,
            "project_url": None,
        })
    return output


def _experience_years(text: str) -> float | None:
    patterns = [
        r"(?:over|more than|at least|minimum of)\s+(\d+(?:\.\d+)?)\s*\+?\s+years?",
        r"(\d+(?:\.\d+)?)\s*\+\s*years?",
        r"(\d+(?:\.\d+)?)\s+years?\s+(?:of\s+)?(?:professional\s+)?experience",
    ]
    values = []
    for pattern in patterns:
        values.extend(float(x) for x in re.findall(pattern, text, re.I))
    return max(values) if values else None


def _month_index(value: str, as_end: bool = False) -> int | None:
    value = value.strip()
    if value.casefold() in {"present", "current", "now"}:
        return date.today().year * 12 + date.today().month - 1
    year_match = re.search(r"(?:19|20)\d{2}", value)
    if not year_match:
        return None
    year = int(year_match.group(0))
    month_names = {
        "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
        "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
    }
    month = None
    for key, number in month_names.items():
        if re.search(rf"\b{key}[a-z]*\b", value, re.I):
            month = number
            break
    if month is None:
        month = 12 if as_end else 1
    return year * 12 + month - 1


def _total_experience_from_entries(entries: list[dict[str, Any]]) -> float | None:
    intervals = []
    for entry in entries:
        start, end = entry.get("start_date"), entry.get("end_date")
        if not start or not end:
            continue
        start_idx = _month_index(start)
        end_idx = _month_index(end, as_end=True)
        if start_idx is not None and end_idx is not None and end_idx >= start_idx:
            intervals.append((start_idx, end_idx))
    if not intervals:
        return None
    intervals.sort()
    merged = []
    for start_idx, end_idx in intervals:
        if not merged or start_idx > merged[-1][1] + 1:
            merged.append([start_idx, end_idx])
        else:
            merged[-1][1] = max(merged[-1][1], end_idx)
    total_months = sum(end_idx - start_idx + 1 for start_idx, end_idx in merged)
    return round(total_months / 12, 1)


def extract_cv_data(text: str, pages_processed: int | None = None, extraction_warnings: list[str] | None = None) -> dict[str, Any]:
    """Convert extracted CV text to the existing CV JSON contract shape."""
    if not text or not text.strip():
        raise ValueError("No readable text was extracted from the CV.")
    sections, lines = _split_sections(text, CV_SECTIONS)
    candidate_skill_lines = _positive_cv_skill_lines([
        *sections.get("summary", []), *sections.get("experience", []), *sections.get("projects", []),
    ])
    skill_records = {
        item["name"].casefold(): item
        for item in _skills_in_text("\n".join(candidate_skill_lines), candidate_skill_lines)
    }
    for item in _explicit_skill_section_records(sections.get("skills", [])):
        skill_records.setdefault(item["name"].casefold(), item)
    all_skills = sorted(skill_records.values(), key=lambda item: item["name"].casefold())
    work = _parse_work_experience(sections.get("experience", []))
    cv_certification_cue = re.compile(r"\b(certification|certificate|certified|SAL1|Security\+|CISSP|CISA|CEH|CompTIA)\b", re.I)
    education_section = sections.get("education", [])
    combined_certification_lines = [line for line in education_section if cv_certification_cue.search(line)]
    education_lines = [line for line in education_section if line not in combined_certification_lines]
    education = _parse_education(education_lines)

    email_match = EMAIL_RE.search(text)
    phone_match = PHONE_RE.search(text)
    urls = URL_RE.findall(text)
    linkedin = next((u.rstrip(".,;)") for u in urls if "linkedin.com" in u.casefold()), None)
    github = next((u.rstrip(".,;)") for u in urls if "github.com" in u.casefold()), None)
    portfolio = next((u.rstrip(".,;)") for u in urls if u not in {linkedin, github}), None)
    name = None
    for line in lines[:8]:
        candidate = re.sub(r"\s*[|•]\s*.*$", "", line).strip()
        if (2 <= len(candidate) <= 60 and not any(x in candidate for x in ("@", "http", ":"))
                and not re.search(r"\d", candidate)
                and candidate.casefold() not in SECTION_HEADING_IGNORE
                and not re.search(r"\b(resume|curriculum vitae|software engineer|developer|analyst|student)\b", candidate, re.I)):
            name = candidate
            break
    location = _extract_cv_location(lines)
    current_title = work[0]["job_title"] if work else _label_value(lines[:10], "Current Job Title")
    seniority = None
    title_context = " ".join([current_title or "", sections.get("summary", [""])[0] if sections.get("summary") else ""])
    for label, pattern in (("Intern", r"\bintern\b"), ("Entry-level", r"\b(entry[- ]level|junior|graduate)\b"), ("Mid-level", r"\b(mid[- ]level)\b"), ("Senior", r"\bsenior\b"), ("Lead", r"\blead\b"), ("Manager", r"\bmanager\b"), ("Director", r"\bdirector\b")):
        if re.search(pattern, title_context, re.I):
            seniority = label
            break

    skills = []
    for item in all_skills:
        skills.append(item)
    language_records = []
    for line in sections.get("languages", []):
        for language in LANGUAGES:
            if re.search(rf"(?<!\w){re.escape(language)}(?!\w)", line, re.I):
                prof = _proficiency(line)
                language_records.append({"name": language, "proficiency": prof})
    certs = []
    for line in [*sections.get("certifications", []), *combined_certification_lines]:
        if line.strip():
            clean_line = _strip_bullet(line)
            year_match = re.search(r"\b(?:19|20)\d{2}\b", clean_line)
            certification_name = clean_line[:year_match.start()].strip(" -:,") if year_match else clean_line
            certs.append({
                "name": certification_name or clean_line,
                "issuer": None,
                "issue_date": year_match.group(0) if year_match else None,
                "expiration_date": None,
                "credential_url": None,
            })
    achievements = [_strip_bullet(x) for x in sections.get("achievements", []) if x.strip()]
    publications = [_strip_bullet(x) for x in sections.get("publications", []) if x.strip()]
    volunteer = [_strip_bullet(x) for x in sections.get("volunteer", []) if x.strip()]
    additional = [_strip_bullet(x) for x in sections.get("additional", []) if x.strip()]
    projects = _parse_named_entries(sections.get("projects", []))
    summary = " ".join(sections.get("summary", [])).strip() or None
    keywords = sorted({x["name"] for x in skills}, key=str.casefold)

    result = {
        "personal_information": {
            "full_name": name,
            "email": email_match.group(0) if email_match else None,
            "phone": phone_match.group(0).strip() if phone_match else None,
            "location": location,
            "linkedin_url": linkedin,
            "github_url": github,
            "portfolio_url": portfolio,
        },
        "professional_summary": summary,
        "career_information": {
            "current_job_title": current_title,
            "target_job_titles": [],
            "seniority_level": seniority,
            "total_experience_years": _experience_years(text) or _total_experience_from_entries(work),
        },
        "skills": skills,
        "languages": language_records,
        "work_experience": work,
        "education": education,
        "projects": projects,
        "certifications": certs,
        "achievements": achievements,
        "publications": publications,
        "volunteer_experience": volunteer,
        "additional_information": additional,
        "keywords": keywords,
        "extraction_metadata": {
            "document_language": _extract_language(text),
            "pages_processed": pages_processed,
            "extraction_warnings": extraction_warnings or [],
        },
    }
    return result


def _line_skill_records(text: str, lines: list[str], section_by_line: dict[str, str]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    found: dict[str, tuple[dict[str, Any], bool]] = {}
    for line in lines:
        line_skills = _skill_names(line)
        section = section_by_line.get(line)
        for skill in line_skills:
            preferred = _preferred_context(line, section)
            required = _required_context(line, section)
            if not preferred and not required and section != "skills":
                continue
            is_preferred = preferred and not required
            if skill not in found or (found[skill][1] and not is_preferred):
                found[skill] = ({
                    "name": skill,
                    "category": _category(skill),
                    "importance": "preferred" if is_preferred else "mandatory",
                    "minimum_proficiency": _proficiency(line),
                    "evidence": line,
                }, is_preferred)
    required_records, preferred_records = [], []
    for record, is_preferred in found.values():
        (preferred_records if is_preferred else required_records).append(record)
    required_records.sort(key=lambda x: x["name"].casefold())
    preferred_records.sort(key=lambda x: x["name"].casefold())
    return required_records, preferred_records


def _section_line_map(sections: dict[str, list[str]]) -> dict[str, str]:
    mapping = {}
    for key, values in sections.items():
        for line in values:
            mapping[line] = key
    return mapping


def _extract_year_requirements(lines: list[str], section_by_line: dict[str, str]) -> tuple[int | None, int | None, list[str], list[str]]:
    """Read experience thresholds only from requirement sections and explicit cues."""
    min_years = None
    max_years = None
    required, preferred = [], []
    for line in lines:
        low = line.casefold()
        section = section_by_line.get(line)
        is_preferred = _preferred_context(line, section)
        is_required = _required_context(line, section)
        if section not in {"required", "preferred"} and not (is_preferred or is_required):
            continue
        range_match = re.search(r"(\d+)\s*(?:-|–|to)\s*(\d+)\s+years?", low)
        plus_match = re.search(r"(\d+)\s*\+\s*years?", low)
        ordinary = re.search(r"\b(\d+)\s+years?\b", low)
        if range_match:
            start, end = int(range_match.group(1)), int(range_match.group(2))
            # Multiple minimum thresholds combine to the strictest floor; retain each evidence line too.
            min_years = start if min_years is None else max(min_years, start)
            max_years = end if max_years is None else min(max_years, end)
        elif plus_match:
            value = int(plus_match.group(1))
            min_years = value if min_years is None else max(min_years, value)
        elif ordinary and ("experience" in low or "years" in low):
            value = int(ordinary.group(1))
            if any(cue in low for cue in ("up to", "maximum", "max of")):
                max_years = value if max_years is None else min(max_years, value)
            else:
                min_years = value if min_years is None else max(min_years, value)
        if re.search(r"\byears?\b|\bexperience\b", low):
            (preferred if is_preferred else required).append(line)
    return min_years, max_years, list(dict.fromkeys(required)), list(dict.fromkeys(preferred))


def _extract_degree_requirements(
    lines: list[str], section_by_line: dict[str, str] | None = None,
) -> tuple[str | None, list[str], list[str], list[str], list[str]]:
    """Extract degree levels and fields while keeping preferred lines separate."""
    required_degrees: list[str] = []
    preferred_degrees: list[str] = []
    required_fields: list[str] = []
    preferred_fields: list[str] = []
    levels = []
    for line in lines:
        section = (section_by_line or {}).get(line)
        is_preferred = _preferred_context(line, section)
        for pattern, label in DEGREE_PATTERNS:
            match = re.search(pattern, line, re.I)
            if match:
                target = preferred_degrees if is_preferred else required_degrees
                value = match.group(0)
                if value not in target:
                    target.append(value)
                levels.append((label, is_preferred))
        field_match = re.search(
            r"(?:degree\s+in|major\s+in|field of study\s*[:\-]|"
            r"(?:bachelor'?s?|master'?s?|ph\.?d\.?|B\.?S\.?|M\.?S\.?|B\.?Sc\.?|M\.?Sc\.?)\s+in)"
            r"\s*([A-Za-z][A-Za-z &/,-]{2,150})",
            line,
            re.I,
        )
        if field_match:
            target_fields = preferred_fields if is_preferred else required_fields
            value = field_match.group(1).strip(" .,:;")
            for field in re.split(r"\s*,\s*|\s+or\s+", value, flags=re.I):
                field = re.sub(r"^(?:or|and)\s+", "", field.strip(" .,:;"), flags=re.I)
                if (field and field.casefold() not in {"related field", "equivalent experience"}
                        and field.casefold() not in {x.casefold() for x in target_fields}):
                    target_fields.append(field)
    level_order = ["Diploma/Secondary", "Associate", "Bachelor's", "Master's", "Doctorate"]
    level = next((x for x in level_order if any(item[0] == x and not item[1] for item in levels)), None)
    if level is None:
        level = next((x for x in level_order if any(item[0] == x for item in levels)), None)
    return level, required_degrees, preferred_degrees, required_fields, preferred_fields


def _extract_certifications(
    lines: list[str], section_by_line: dict[str, str] | None = None,
) -> tuple[list[str], list[str]]:
    """Collect certification evidence and honor the containing JD section."""
    required, preferred = [], []
    cert_cues = re.compile(r"\b(certification|certified|certificate|license|licence|security\+|cissp|cisa|ceh|pmp|aws certified|azure fundamentals|comptia)\b", re.I)
    for line in lines:
        if cert_cues.search(line):
            value = _strip_bullet(line)
            (preferred if _preferred_context(line, (section_by_line or {}).get(line)) else required).append(value)
    return list(dict.fromkeys(required)), list(dict.fromkeys(preferred))


def _extract_languages(
    lines: list[str], section_by_line: dict[str, str] | None = None,
) -> list[dict[str, Any]]:
    """Extract named languages and their stated proficiency/importance."""
    output: dict[str, dict[str, Any]] = {}
    for line in lines:
        for language in LANGUAGES:
            if re.search(rf"(?<!\w){re.escape(language)}(?!\w)", line, re.I):
                preferred = _preferred_context(line, (section_by_line or {}).get(line))
                output[language] = {
                    "name": language,
                    "minimum_proficiency": _proficiency(line),
                    "importance": "preferred" if preferred else "mandatory",
                }
    return list(output.values())


def _extract_soft_skills(text: str) -> list[str]:
    found = []
    for term in sorted(SOFT_SKILLS):
        if re.search(rf"(?<!\w){re.escape(term)}(?!\w)", text, re.I):
            found.append(term.title())
    return found


def extract_jd_data(text: str, pages_processed: int | None = None, extraction_warnings: list[str] | None = None) -> dict[str, Any]:
    """Convert pasted job-description text to the existing JD JSON contract shape."""
    if not text or not text.strip():
        raise ValueError("The job description text is empty.")
    sections, lines = _split_sections(text, JD_SECTIONS)
    section_map = _section_line_map(sections)
    all_skills = _skills_in_text(text, lines)
    required_skills, preferred_skills = _line_skill_records(text, lines, section_map)
    minimum_years, maximum_years, required_experience, preferred_experience = _extract_year_requirements(lines, section_map)
    education_lines = [*sections.get("education", []), *sections.get("required", []), *sections.get("preferred", []), *sections.get("general", [])]
    min_education, required_degrees, preferred_degrees, required_fields, preferred_fields = _extract_degree_requirements(education_lines, section_map)
    requirement_lines = [*sections.get("required", []), *sections.get("preferred", [])]
    required_certs, preferred_certs = _extract_certifications(requirement_lines, section_map)
    language_lines = [*requirement_lines, *sections.get("languages", [])]
    language_requirements = _extract_languages(language_lines, section_map)

    # First line is a conservative job-title fallback unless it looks like a heading or paragraph.
    job_title = _label_value(lines[:8], "Job Title")
    if not job_title:
        for line in lines[:5]:
            clean = _strip_bullet(line)
            if (len(clean) <= 85 and len(clean.split()) <= 12
                    and clean.casefold() not in SECTION_HEADING_IGNORE
                    and _heading_key(clean, JD_SECTIONS) is None
                    and not re.search(r"[.!?]$", clean)):
                if not EMAIL_RE.search(clean) and not URL_RE.search(clean):
                    job_title = clean
                    break
    company = _label_value(lines[:15], "Company") or _label_value(lines[:15], "Employer")
    if not company:
        for line in lines[:15]:
            match = re.match(r"^About\s+([A-Z][A-Za-z0-9&.-]+)$", line)
            if match and line.casefold() not in {"about the job", "about the team"}:
                company = match.group(1)
                break
    department = _label_value(lines[:15], "Department")
    location = _label_value(lines[:15], "Location")
    opening_metadata = " ".join(lines[:8])
    employment_type = None
    for value in ("full-time", "part-time", "contract", "internship", "temporary", "freelance"):
        if re.search(rf"\b{re.escape(value)}\b", opening_metadata, re.I):
            employment_type = value.title()
            break
    work_arrangement = _label_value(lines[:15], "Work Arrangement")
    if not work_arrangement:
        mentions_hybrid = bool(re.search(r"\bhybrid\b", text, re.I))
        mentions_remote_option = bool(re.search(r"\b(?:role|position)\b.{0,100}\bremote\b", text, re.I))
        if mentions_hybrid and mentions_remote_option:
            work_arrangement = "Hybrid/remote"
        else:
            for value in ("remote", "hybrid", "on-site", "onsite"):
                if re.search(rf"\b{re.escape(value)}\b", opening_metadata, re.I):
                    work_arrangement = "on-site" if value == "onsite" else value
                    break
    seniority_source = _label_value(lines[:15], "Seniority Level") or job_title or ""
    seniority = next((x for x in ("Intern", "Entry-level", "Junior", "Mid-level", "Senior", "Lead", "Principal", "Manager", "Director") if re.search(rf"\b{re.escape(x)}\b", seniority_source, re.I)), None)
    industry = _label_value(lines[:20], "Industry")

    summary_lines = sections.get("summary", [])
    job_summary = " ".join(summary_lines).strip() or None
    if not job_summary:
        # Avoid taking the entire JD as a summary: use only short opening context lines.
        opening = [x for x in lines[:6] if x != job_title and not re.search(r"^(job title|company|location)\s*[:\-]", x, re.I)]
        job_summary = " ".join(opening[:2]).strip() or None

    responsibility_lines = sections.get("responsibilities", [])
    responsibilities = []
    for task, evidence in _responsibility_items(responsibility_lines):
        related = sorted(_skill_names(task), key=str.casefold)
        importance = "high" if re.search(r"\b(lead|own|drive|manage|ensure|responsible)\b", task, re.I) else None
        responsibilities.append({"task": task, "related_skills": related, "importance": importance, "evidence": evidence})

    # Classify skill groups for the technical_requirements section.
    technical_requirements = {"tools": [], "frameworks": [], "platforms": [], "methodologies": []}
    classification_map = {
        "tool": "tools", "framework": "frameworks", "platform": "platforms", "methodology": "methodologies",
    }
    for skill in {x["name"] for x in [*required_skills, *preferred_skills]}:
        target = classification_map.get(_category(skill))
        if target and skill not in technical_requirements[target]:
            technical_requirements[target].append(skill)
    for key in technical_requirements:
        technical_requirements[key].sort(key=str.casefold)

    soft_skills = _extract_soft_skills("\n".join(requirement_lines))
    other_requirements = []
    certification_cues = re.compile(r"\b(certification|certified|certificate|license|licence|security\+|cissp|cisa|ceh|pmp|comptia)\b", re.I)
    for line in [*sections.get("required", []), *sections.get("preferred", [])]:
        has_language = any(re.search(rf"(?<!\w){re.escape(language)}(?!\w)", line, re.I) for language in LANGUAGES)
        has_degree = any(re.search(pattern, line, re.I) for pattern, _ in DEGREE_PATTERNS)
        has_experience = bool(re.search(r"\byears?\b|\bexperience\b", line, re.I))
        has_soft_skill = any(re.search(rf"(?<!\w){re.escape(term)}(?!\w)", line, re.I) for term in SOFT_SKILLS)
        if (line.strip() and not _skill_names(line) and not has_degree and not certification_cues.search(line)
                and not has_language and not has_experience and not has_soft_skill):
            other_requirements.append(_strip_bullet(line))

    # Avoid adding duplicate preferred items to required when the same skill is found in both contexts.
    preferred_names = {x["name"] for x in preferred_skills}
    required_skills = [x for x in required_skills if x["name"] not in preferred_names]

    result = {
        "job_information": {
            "job_title": job_title,
            "alternative_job_titles": [],
            "company": company,
            "department": department,
            "location": location,
            "employment_type": employment_type,
            "work_arrangement": work_arrangement,
            "seniority_level": seniority,
            "industry": industry,
        },
        "job_summary": job_summary,
        "experience_requirements": {
            "minimum_years": minimum_years,
            "maximum_years": maximum_years,
            "required_experience": required_experience,
            "preferred_experience": preferred_experience,
        },
        "skills": {"required": required_skills, "preferred": preferred_skills},
        "responsibilities": responsibilities,
        "education_requirements": {
            "minimum_education_level": min_education,
            "required_degrees": required_degrees,
            "preferred_degrees": preferred_degrees,
            "required_fields_of_study": required_fields,
            "preferred_fields_of_study": preferred_fields,
        },
        "certifications": {"required": required_certs, "preferred": preferred_certs},
        "language_requirements": language_requirements,
        "technical_requirements": technical_requirements,
        "additional_requirements": {"soft_skills": soft_skills, "other_requirements": list(dict.fromkeys(other_requirements))},
        "keywords": sorted({x["name"] for x in all_skills}, key=str.casefold),
        "extraction_metadata": {
            "document_language": _extract_language(text),
            "pages_processed": pages_processed,
            "extraction_warnings": extraction_warnings or [],
        },
    }
    return result
