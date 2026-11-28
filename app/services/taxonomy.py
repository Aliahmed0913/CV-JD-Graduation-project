"""Curated skill taxonomy, section heading aliases, and optional O*NET vocabulary loader."""

from __future__ import annotations

import csv
import re
from functools import lru_cache
from pathlib import Path

SKILL_ALIASES: dict[str, tuple[str, ...]] = {
    # Programming languages
    "Python": ("python",),
    "Java": ("java",),
    "JavaScript": ("javascript", "js"),
    "TypeScript": ("typescript",),
    "C++": ("c++",),
    "C#": ("c#", "csharp"),
    "Go": ("golang", "go programming language"),
    "Rust": ("rust",),
    "PHP": ("php",),
    "Ruby": ("ruby",),
    "Swift": ("swift",),
    "Kotlin": ("kotlin",),
    "Scala": ("scala",),
    "SQL": ("sql", "structured query language"),
    "HTML": ("html", "html5"),
    "CSS": ("css", "css3"),
    "Bash": ("bash", "shell scripting"),
    "PowerShell": ("powershell",),
    # Frameworks & libraries
    "FastAPI": ("fastapi",),
    "Flask": ("flask",),
    "Django": ("django",),
    "React": ("react", "react.js", "reactjs"),
    "Next.js": ("next.js", "nextjs"),
    "Angular": ("angular",),
    "Vue.js": ("vue.js", "vuejs"),
    "Node.js": ("node.js", "nodejs"),
    "Express.js": ("express.js", "expressjs"),
    "Spring": ("spring boot", "spring framework"),
    ".NET": (".net", "dotnet", "asp.net"),
    "Pydantic": ("pydantic",),
    "SQLModel": ("sqlmodel",),
    "SQLAlchemy": ("sqlalchemy",),
    "PyTorch": ("pytorch",),
    "TensorFlow": ("tensorflow",),
    "scikit-learn": ("scikit-learn", "scikit learn", "sklearn"),
    "Pandas": ("pandas",),
    "NumPy": ("numpy",),
    "LangChain": ("langchain",),
    "LlamaIndex": ("llamaindex",),
    # AI & Data
    "LLM": ("llm", "llms", "large language model", "large language models"),
    "AI": ("artificial intelligence", "ai technologies", "ai integration", "ai-powered", "generative ai", "genai"),
    "Machine Learning": ("machine learning",),
    "Deep Learning": ("deep learning",),
    "NLP": ("natural language processing", "nlp"),
    "RAG": ("retrieval-augmented generation", "retrieval augmented generation"),
    "Data Analysis": ("data analysis", "analyzing large data sets"),
    "Data Privacy": ("data privacy",),
    # Databases
    "PostgreSQL": ("postgresql", "postgres"),
    "MySQL": ("mysql",),
    "MongoDB": ("mongodb",),
    "Redis": ("redis",),
    "SQLite": ("sqlite",),
    "Elasticsearch": ("elasticsearch", "elastic"),
    "DynamoDB": ("dynamodb",),
    "Microsoft SQL Server": ("sql server", "mssql"),
    "Databases": ("databases", "relational databases", "database design"),
    # Cloud & Platforms
    "AWS": ("aws", "amazon web services"),
    "Microsoft Azure": ("azure", "microsoft azure"),
    "Google Cloud": ("google cloud", "gcp"),
    "Linux": ("linux",),
    "Windows": ("windows",),
    "macOS": ("macos", "mac os"),
    "Active Directory": ("active directory",),
    # Tools, APIs, Testing & Security
    "Docker": ("docker",),
    "Kubernetes": ("kubernetes", "k8s"),
    "Terraform": ("terraform",),
    "Git": ("git",),
    "GitHub": ("github",),
    "GitLab": ("gitlab",),
    "APIs": ("apis", "rest api", "restful api", "restful apis"),
    "GraphQL": ("graphql",),
    "gRPC": ("grpc",),
    "Microservices": ("microservices",),
    "Test Automation": ("test automation", "automated testing"),
    "Pytest": ("pytest",),
    "Jira": ("jira",),
    "Excel": ("microsoft excel", "excel"),
    "Power BI": ("power bi",),
    "Tableau": ("tableau",),
    "Databricks": ("databricks",),
    "Jupyter Notebook": ("jupyter notebook", "jupyter notebooks"),
    "Splunk": ("splunk",),
    "Wazuh": ("wazuh",),
    "Wireshark": ("wireshark",),
    "Sysmon": ("sysmon",),
    "OpenVAS": ("openvas",),
    "Nmap": ("nmap",),
    "Chronicle": ("chronicle",),
    "Microsoft Sentinel": ("microsoft sentinel", "sentinel"),
    "Firewall": ("firewall", "firewalls"),
    "IDS/IPS": ("ids/ips",),
    "SIEM": ("siem",),
    "Windows Event Logs": ("windows event logs",),
    "PowerShell Logging": ("powershell logging",),
    "TCP/IP": ("tcp/ip",),
    "DNS": ("dns",),
    "HTTP/HTTPS": ("http/https",),
    # Methodologies & Practices
    "Agile": ("agile",),
    "Scrum": ("scrum",),
    "CI/CD": ("ci/cd", "continuous integration", "continuous delivery"),
    "DevOps": ("devops",),
    "TDD": ("test-driven development", "tdd"),
    "MITRE ATT&CK": ("mitre att&ck", "mitre attack"),
    "UEBA": ("ueba",),
    "SOAR": ("soar",),
    "DLP": ("dlp", "data loss prevention"),
    "Threat Hunting": ("threat hunting",),
    "Threat Intelligence": ("threat intelligence",),
    "Incident Response": ("incident response",),
    # Soft skills
    "Communication": ("communication", "verbal communication", "written communication"),
    "Teamwork": ("teamwork", "collaboration", "collaborative"),
    "Problem Solving": ("problem solving", "problem-solving"),
    "Critical Thinking": ("critical thinking",),
    "Leadership": ("leadership",),
    "Time Management": ("time management",),
    "Analytical Skills": ("analytical skills",),
}

SKILL_CATEGORIES: dict[str, set[str]] = {
    "programming_language": {
        "Python", "Java", "JavaScript", "TypeScript", "C++", "C#", "Go", "Rust",
        "PHP", "Ruby", "Swift", "Kotlin", "Scala", "SQL", "HTML", "CSS", "Bash", "PowerShell",
    },
    "framework": {
        "FastAPI", "Flask", "Django", "React", "Next.js", "Angular", "Vue.js",
        "Node.js", "Express.js", "Spring", ".NET", "Pydantic", "SQLModel", "SQLAlchemy",
        "PyTorch", "TensorFlow", "scikit-learn", "Pandas", "NumPy", "LangChain", "LlamaIndex",
    },
    "database": {
        "PostgreSQL", "MySQL", "MongoDB", "Redis", "SQLite", "Elasticsearch",
        "DynamoDB", "Microsoft SQL Server", "Databases",
    },
    "platform": {
        "AWS", "Microsoft Azure", "Google Cloud", "Linux", "Windows", "macOS", "Active Directory",
    },
    "tool": {
        "Docker", "Kubernetes", "Terraform", "Git", "GitHub", "GitLab", "APIs",
        "GraphQL", "gRPC", "Microservices", "Test Automation", "Pytest", "Jira",
        "Excel", "Power BI", "Tableau", "Databricks", "Jupyter Notebook", "Splunk",
        "Wazuh", "Wireshark", "Sysmon", "OpenVAS", "Nmap", "Chronicle",
        "Microsoft Sentinel", "Firewall", "IDS/IPS", "SIEM", "Windows Event Logs",
        "PowerShell Logging",
    },
    "methodology": {
        "Agile", "Scrum", "CI/CD", "DevOps", "TDD", "MITRE ATT&CK",
        "UEBA", "SOAR", "DLP", "Threat Hunting", "Threat Intelligence", "Incident Response",
    },
    "ai_and_data": {
        "LLM", "AI", "Machine Learning", "Deep Learning", "NLP", "RAG", "Data Analysis", "Data Privacy",
    },
    "soft_skill": {
        "Communication", "Teamwork", "Problem Solving", "Critical Thinking",
        "Leadership", "Time Management", "Analytical Skills",
    },
}

SOFT_SKILL_TERMS: tuple[str, ...] = (
    "communication",
    "teamwork",
    "collaboration",
    "problem solving",
    "problem-solving",
    "critical thinking",
    "leadership",
    "time management",
    "analytical skills",
    "adaptability",
    "attention to detail",
    "creativity",
    "decision making",
    "interpersonal skills",
    "mentoring",
)

SPOKEN_LANGUAGES: tuple[str, ...] = (
    "English", "Arabic", "French", "German", "Spanish", "Italian",
    "Chinese", "Mandarin", "Turkish", "Russian", "Japanese", "Portuguese", "Hindi", "Dutch",
)

DEGREE_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\b(ph\.?d\.?|doctorate|doctoral)\b", re.I), "Doctorate"),
    (re.compile(r"\b(master'?s?|m\.?s\.?|m\.?sc\.?|mba|m\.?a\.?)\b", re.I), "Master's"),
    (re.compile(r"\b(bachelor'?s?|b\.?s\.?|b\.?sc\.?|b\.?a\.?|beng|btech)\b", re.I), "Bachelor's"),
    (re.compile(r"\b(associate'?s?|A\.S\.|A\.A\.)(?!\w)"), "Associate"),
    (re.compile(r"\b(diploma|high school|secondary school)\b", re.I), "Diploma/Secondary"),
)

CV_SECTIONS: dict[str, set[str]] = {
    "summary": {
        "summary", "professional summary", "profile", "professional profile",
        "objective", "career objective", "about me",
    },
    "skills": {
        "skills", "technical skills", "core skills", "key skills",
        "core competencies", "competencies", "areas of expertise", "technical competencies",
    },
    "experience": {
        "experience", "work experience", "professional experience",
        "employment history", "work history", "career history",
    },
    "education": {
        "education", "educational background", "academic background",
        "academic qualifications", "education & certification", "education and certifications",
    },
    "projects": {
        "projects", "personal projects", "academic projects",
        "selected projects", "key projects", "hands-on security projects",
    },
    "certifications": {"certifications", "certificates", "licenses", "licences"},
    "languages": {"languages", "language skills"},
    "achievements": {"achievements", "awards", "honors", "honours"},
    "publications": {"publications", "research publications"},
    "volunteer": {"volunteer experience", "volunteering", "community involvement"},
    "additional": {"additional information", "other information", "interests", "activities"},
}

JD_SECTIONS: dict[str, set[str]] = {
    "summary": {
        "job summary", "role summary", "about the role", "role overview", "overview",
        "about the job", "position overview", "who we are", "about us", "the opportunity",
        "about the company", "about the team",
    },
    "responsibilities": {
        "responsibilities", "key responsibilities", "duties", "what you will do",
        "what you'll do", "your responsibilities", "the role", "role / opportunity",
        "role/opportunity", "role & opportunity", "role and opportunity", "day to day",
    },
    "required": {
        "requirements", "qualifications", "required qualifications", "minimum qualifications",
        "minimum requirements", "what we're looking for", "what we are looking for",
        "must have", "required skills", "skills / experience", "skills/experience",
        "skills & experience", "skills and experience", "experience & skills",
        "essential criteria", "who you are",
    },
    "preferred": {
        "preferred qualifications", "preferred skills", "nice to have", "desirable",
        "desirable skills", "bonus points", "preferred requirements", "good to have",
    },
    "skills": {"skills", "technical skills", "technical requirements", "required technical skills", "tech stack"},
    "education": {"education", "educational requirements", "academic requirements"},
    "certifications": {"certifications", "certificates", "licenses", "licences"},
    "languages": {"languages", "language requirements"},
    "soft_skills": {"soft skills", "personal attributes", "key competencies"},
    "benefits": {
        "benefits", "what we offer", "package", "perks", "rewards",
        "pay and benefits", "compensation and benefits", "benefits found in job post",
    },
    "ignored": {
        "apply now", "equal opportunity employer", "hybrid work at stripe",
        "in-office expectations", "working remotely at stripe",
    },
}

COUNTRY_NAMES: set[str] = {
    "egypt", "ireland", "united states", "usa", "united kingdom", "uk", "canada",
    "australia", "india", "saudi arabia", "united arab emirates", "uae", "germany",
    "france", "italy", "spain", "netherlands", "turkey", "jordan", "kuwait", "qatar",
}


@lru_cache(maxsize=1)
def _compiled_skill_patterns() -> tuple[tuple[str, re.Pattern[str]], ...]:
    compiled: list[tuple[str, re.Pattern[str]]] = []
    for canonical, aliases in SKILL_ALIASES.items():
        escaped = "|".join(re.escape(alias) for alias in sorted(aliases, key=len, reverse=True))
        pattern = re.compile(rf"(?<![\w])(?:{escaped})(?![\w])", re.I)
        compiled.append((canonical, pattern))
    return tuple(compiled)


@lru_cache(maxsize=4)
def load_onet_regex(data_dir: str) -> tuple[dict[str, str], re.Pattern[str] | None]:
    """Load optional O*NET CSV terms into a single fast regex without requiring spaCy."""
    directory = Path(data_dir)
    terms: dict[str, str] = {}
    for filename in ("software_skills.csv", "transferable_skills.csv"):
        csv_path = directory / filename
        if not csv_path.is_file():
            continue
        _collect_onet_csv_terms(csv_path, terms)
    if not terms:
        return {}, None
    ordered = sorted(terms.values(), key=len, reverse=True)
    escaped = "|".join(re.escape(item) for item in ordered)
    return terms, re.compile(rf"(?<![\w])(?:{escaped})(?![\w])", re.I)


def _collect_onet_csv_terms(csv_path: Path, target: dict[str, str]) -> None:
    try:
        with csv_path.open(encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            for row in reader:
                val = (row.get("Element Name") or row.get("element name") or "").strip()
                if 2 <= len(val) <= 80 and not val.isdigit():
                    target.setdefault(val.casefold(), val)
    except (OSError, csv.Error, UnicodeError):
        return


def classify_skill(skill: str) -> str:
    """Return canonical category name for a recognized skill."""
    for category, members in SKILL_CATEGORIES.items():
        if skill in members:
            return category
    return "technical_skill"


def detect_skills_in_text(text: str, onet_dir: Path | None = None) -> set[str]:
    """Find canonical skill names explicitly mentioned in text."""
    if not text:
        return set()
    found = {canonical for canonical, pattern in _compiled_skill_patterns() if pattern.search(text)}
    if re.search(r"(?<!\w)Go(?!\w)", text) and re.search(r"\b(programming|scripting|languages?|sql|python)\b", text, re.I):
        found.add("Go")
    if onet_dir is not None:
        canonical_by_lower, pattern = load_onet_regex(str(onet_dir.resolve()))
        if pattern is not None:
            for match in pattern.finditer(text):
                term = canonical_by_lower.get(match.group(0).casefold())
                if term:
                    found.add(term)
    return found


def canonicalize_skill_name(raw_name: str) -> str:
    """Normalize an explicit skill token to its canonical spelling if known."""
    lowered = raw_name.casefold()
    for canonical, aliases in SKILL_ALIASES.items():
        if lowered == canonical.casefold() or any(lowered == alias.casefold() for alias in aliases):
            return canonical
    return raw_name


def detect_document_language(text: str) -> str | None:
    """Detect English, Arabic, or Mixed Arabic/English script."""
    arabic = len(re.findall(r"[\u0600-\u06FF]", text))
    latin = len(re.findall(r"[A-Za-z]", text))
    if arabic and latin and arabic > latin * 0.25:
        return "Mixed Arabic/English"
    if arabic and arabic > latin:
        return "Arabic"
    if latin:
        return "English"
    return None


def split_into_sections(text: str, section_aliases: dict[str, set[str]]) -> tuple[dict[str, list[str]], list[str]]:
    """Split normalized document text into section-keyed line lists."""
    sections: dict[str, list[str]] = {key: [] for key in section_aliases}
    sections["general"] = []

    cleaned_lines = [
        re.sub(r"\s+", " ", raw.replace("\u2022", "•")).strip()
        for raw in text.replace("\r", "\n").split("\n")
    ]
    lines = [line for line in cleaned_lines if line]

    current = "general"
    for line in lines:
        matched_section = match_heading(line, section_aliases)
        if matched_section is not None:
            current = matched_section
            continue
        sections.setdefault(current, []).append(line)
    return sections, lines


def match_heading(line: str, section_aliases: dict[str, set[str]]) -> str | None:
    """Return canonical section key if a line is a standalone section heading."""
    candidate = line.strip().strip(":|•*-–— ").casefold()
    candidate = candidate.replace("’", "'").replace("‘", "'")
    candidate = re.sub(r"\s+", " ", candidate)
    if not candidate or len(candidate) > 65:
        return None
    for section_key, names in section_aliases.items():
        if candidate in names:
            return section_key
    return None
