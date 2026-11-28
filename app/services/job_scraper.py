"""Async job posting scraper and HTML/JSON-LD parser for LinkedIn and hiring platforms."""

from __future__ import annotations

import html as html_lib
import ipaddress
import json
import logging
import re
import socket
from dataclasses import dataclass, field
from urllib.parse import parse_qs, unquote, urlparse

import httpx
from bs4 import BeautifulSoup, Tag

from app.exceptions import InvalidJobUrlError, PlatformAccessBlockedError
from app.schemas.jd import JobPlatform, JobSourceInfo

logger = logging.getLogger(__name__)

LINKEDIN_VIEW_ID_RE = re.compile(r"/jobs/(?:view|jobPosting)/(?:[^/?#]*?-)?(\d{6,})")
GREENHOUSE_URL_RE = re.compile(
    r"https?://(?:job-boards|boards)\.greenhouse\.io/([^/?#]+)/jobs/(\d+)", re.I
)
BLOCK_TAGS = {"p", "div", "section", "article", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "br"}
NOISE_TAGS = {"script", "style", "noscript", "svg", "iframe", "nav", "footer", "header", "form"}

PLATFORM_DOMAINS: tuple[tuple[str, JobPlatform], ...] = (
    ("linkedin.com", "linkedin"),
    ("greenhouse.io", "greenhouse"),
    ("lever.co", "lever"),
    ("workable.com", "workable"),
    ("ashbyhq.com", "ashby"),
    ("smartrecruiters.com", "smartrecruiters"),
    ("indeed.", "indeed"),
    ("wuzzuf.net", "wuzzuf"),
    ("glassdoor.", "glassdoor"),
)

DESCRIPTION_SELECTORS: tuple[str, ...] = (
    ".show-more-less-html__markup",
    ".description__text",
    "#job-details",
    "#jobDescriptionText",
    '[data-qa="job-description"]',
    ".job__description",
    "#content",
    '[class*="job-description"]',
    '[class*="jobDescription"]',
    "article",
    "main",
)


@dataclass(slots=True)
class NormalizedJobUrl:
    """Normalized URL details, platform identity, and candidate fetch URLs."""

    original_url: str
    canonical_url: str
    fetch_urls: list[str]
    platform: JobPlatform
    external_job_id: str | None = None
    search_keywords_hint: str | None = None


@dataclass(slots=True)
class ScrapedJobPosting:
    """Extracted raw text and structured metadata hints from a job posting page."""

    text: str
    source: JobSourceInfo
    title_hint: str | None = None
    company_hint: str | None = None
    location_hint: str | None = None
    employment_type_hint: str | None = None
    work_arrangement_hint: str | None = None
    seniority_hint: str | None = None
    industry_hint: str | None = None
    benefits_hint: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def detect_platform(hostname: str) -> JobPlatform:
    host = hostname.casefold()
    for needle, platform in PLATFORM_DOMAINS:
        if needle in host:
            return platform
    return "generic"


def normalize_job_url(raw_url: str) -> NormalizedJobUrl:
    """Normalize LinkedIn search-results/view URLs and ATS job board URLs."""
    parsed = urlparse(raw_url.strip())
    if parsed.scheme.casefold() not in {"http", "https"} or not parsed.hostname:
        raise InvalidJobUrlError("Job URL must start with http:// or https:// and include a hostname.")

    platform = detect_platform(parsed.hostname)
    query = parse_qs(parsed.query)

    if platform == "linkedin":
        return _normalize_linkedin_url(raw_url, parsed.path, query)
    if platform == "greenhouse":
        return _normalize_greenhouse_url(raw_url, parsed.path, query)

    return NormalizedJobUrl(
        original_url=raw_url,
        canonical_url=raw_url,
        fetch_urls=[raw_url],
        platform=platform,
    )


def _normalize_linkedin_url(
    raw_url: str,
    path: str,
    query: dict[str, list[str]],
) -> NormalizedJobUrl:
    job_id = (
        _first_digit_value(query.get("currentJobId"))
        or _first_digit_value(query.get("jobId"))
        or _match_group(LINKEDIN_VIEW_ID_RE, path)
    )
    raw_keywords = (query.get("keywords") or [None])[0]
    keywords_hint = unquote(raw_keywords).strip() if raw_keywords else None

    if job_id:
        canonical = f"https://www.linkedin.com/jobs/view/{job_id}"
        guest_api = f"https://www.linkedin.com/jobs-guest/jobs/api/jobPosting/{job_id}"
        return NormalizedJobUrl(
            original_url=raw_url,
            canonical_url=canonical,
            fetch_urls=[guest_api, canonical],
            platform="linkedin",
            external_job_id=job_id,
            search_keywords_hint=keywords_hint,
        )

    return NormalizedJobUrl(
        original_url=raw_url,
        canonical_url=raw_url,
        fetch_urls=[raw_url],
        platform="linkedin",
        search_keywords_hint=keywords_hint,
    )


def _normalize_greenhouse_url(
    raw_url: str,
    path: str,
    query: dict[str, list[str]],
) -> NormalizedJobUrl:
    gh_match = GREENHOUSE_URL_RE.match(raw_url)
    if gh_match:
        board, job_id = gh_match.group(1), gh_match.group(2)
        api_url = f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs/{job_id}"
        return NormalizedJobUrl(
            original_url=raw_url,
            canonical_url=raw_url,
            fetch_urls=[api_url, raw_url],
            platform="greenhouse",
            external_job_id=job_id,
        )
    gh_jid = _first_digit_value(query.get("gh_jid"))
    return NormalizedJobUrl(
        original_url=raw_url,
        canonical_url=raw_url,
        fetch_urls=[raw_url],
        platform="greenhouse",
        external_job_id=gh_jid,
    )


def _first_digit_value(values: list[str] | None) -> str | None:
    if not values:
        return None
    candidate = values[0].strip()
    return candidate if candidate.isdigit() else None


def _match_group(pattern: re.Pattern[str], text: str) -> str | None:
    match = pattern.search(text)
    return match.group(1) if match else None


def validate_public_hostname(hostname: str) -> None:
    """Reject loopback, private, link-local, and cloud metadata addresses to prevent SSRF."""
    lowered = hostname.casefold().strip(".")
    if lowered in {"localhost", "metadata.google.internal"}:
        raise InvalidJobUrlError(f"Host '{hostname}' is not allowed.")

    try:
        ip_obj = ipaddress.ip_address(lowered)
        resolved_ips = [ip_obj]
    except ValueError:
        try:
            addr_info = socket.getaddrinfo(hostname, None)
        except socket.gaierror as exc:
            raise InvalidJobUrlError(f"Unable to resolve hostname '{hostname}': {exc}") from exc
        resolved_ips = [ipaddress.ip_address(item[4][0]) for item in addr_info if item[4]]

    for ip_addr in resolved_ips:
        if (
            ip_addr.is_private
            or ip_addr.is_loopback
            or ip_addr.is_link_local
            or ip_addr.is_multicast
            or ip_addr.is_reserved
        ):
            raise InvalidJobUrlError(
                f"Fetching private or non-public network address '{ip_addr}' is forbidden."
            )


def html_fragment_to_text(raw_html: str) -> str:
    """Convert HTML job descriptions into readable line-and-bullet text."""
    unescaped = html_lib.unescape(raw_html or "")
    soup = BeautifulSoup(unescaped, "html.parser")
    for tag in soup.find_all(NOISE_TAGS):
        tag.decompose()
    for li in soup.find_all("li"):
        li_text = li.get_text(" ", strip=True)
        li.string = f"- {li_text}\n"
    for tag_name in BLOCK_TAGS:
        for elem in soup.find_all(tag_name):
            elem.append("\n")

    raw_text = soup.get_text(" ", strip=False)
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in raw_text.splitlines()]
    non_empty = [line for line in lines if line]
    return "\n".join(non_empty)


def _iter_json_ld_objects(soup: BeautifulSoup) -> list[dict[str, object]]:
    """Collect flattened JSON-LD dicts from a parsed HTML document without deep recursion."""
    found: list[dict[str, object]] = []
    for script in soup.find_all("script", attrs={"type": re.compile(r"ld\+json", re.I)}):
        content = (script.string or script.get_text() or "").strip()
        if not content:
            continue
        try:
            parsed = json.loads(content)
        except json.JSONDecodeError:
            continue
        queue: list[object] = [parsed]
        while queue:
            current = queue.pop(0)
            if isinstance(current, list):
                queue.extend(current)
            elif isinstance(current, dict):
                found.append(current)
                graph = current.get("@graph")
                if isinstance(graph, list):
                    queue.extend(graph)
    return found


def _find_job_posting_ld(soup: BeautifulSoup) -> dict[str, object] | None:
    for obj in _iter_json_ld_objects(soup):
        raw_type = obj.get("@type")
        types = [raw_type] if isinstance(raw_type, str) else (raw_type if isinstance(raw_type, list) else [])
        if any(str(t).casefold() == "jobposting" for t in types):
            return obj
    return None


def _extract_ld_location(ld: dict[str, object]) -> str | None:
    loc = ld.get("jobLocation")
    if isinstance(loc, list) and loc:
        loc = loc[0]
    if not isinstance(loc, dict):
        return None
    address = loc.get("address")
    if isinstance(address, str):
        return address.strip() or None
    if not isinstance(address, dict):
        return None
    parts = [
        str(address.get(k)).strip()
        for k in ("addressLocality", "addressRegion", "addressCountry")
        if address.get(k)
    ]
    return ", ".join(dict.fromkeys(parts)) or None


def _parse_from_json_ld(ld: dict[str, object], source: JobSourceInfo) -> ScrapedJobPosting | None:
    desc_html = str(ld.get("description") or "").strip()
    desc_text = html_fragment_to_text(desc_html) if desc_html else ""
    if not desc_text:
        return None

    title = str(ld.get("title") or "").strip() or None
    org = ld.get("hiringOrganization")
    company = str(org.get("name")).strip() if isinstance(org, dict) and org.get("name") else None
    location = _extract_ld_location(ld)

    emp_raw = ld.get("employmentType")
    if isinstance(emp_raw, list):
        emp_raw = emp_raw[0] if emp_raw else None
    employment_type = str(emp_raw).replace("_", "-").title() if emp_raw else None

    loc_type = str(ld.get("jobLocationType") or "").upper()
    work_arrangement = "Remote" if "TELECOMMUTE" in loc_type else None
    industry = str(ld.get("industry") or "").strip() or None

    header_parts = [p for p in (title, f"Company: {company}" if company else None, f"Location: {location}" if location else None) if p]
    combined = "\n".join([*header_parts, desc_text])
    return ScrapedJobPosting(
        text=combined,
        source=source,
        title_hint=title,
        company_hint=company,
        location_hint=location,
        employment_type_hint=employment_type,
        work_arrangement_hint=work_arrangement,
        industry_hint=industry,
    )


def _extract_linkedin_criteria(soup: BeautifulSoup) -> dict[str, str]:
    criteria: dict[str, str] = {}
    for item in soup.select(".description__job-criteria-item"):
        header = item.select_one(".description__job-criteria-subheader")
        value = item.select_one(".description__job-criteria-text")
        if header and value:
            criteria[header.get_text(strip=True).casefold()] = value.get_text(strip=True)
    return criteria


def _parse_linkedin_dom(soup: BeautifulSoup, source: JobSourceInfo) -> ScrapedJobPosting | None:
    desc_node = soup.select_one(".show-more-less-html__markup, .description__text, #job-details")
    if desc_node is None:
        return None
    desc_text = html_fragment_to_text(str(desc_node))
    if not desc_text:
        return None

    title_node = soup.select_one(
        ".top-card-layout__title, .topcard__title, .job-details-jobs-unified-top-card__job-title, h1"
    )
    company_node = soup.select_one(
        ".topcard__org-name-link, .topcard__flavor, .job-details-jobs-unified-top-card__company-name"
    )
    location_node = soup.select_one(".topcard__flavor--bullet")
    criteria = _extract_linkedin_criteria(soup)

    title = title_node.get_text(" ", strip=True) if title_node else None
    company = company_node.get_text(" ", strip=True) if company_node else None
    location = location_node.get_text(" ", strip=True) if location_node else None

    header_lines = [
        line
        for line in (
            title,
            f"Company: {company}" if company else None,
            f"Location: {location}" if location else None,
        )
        if line
    ]
    return ScrapedJobPosting(
        text="\n".join([*header_lines, desc_text]),
        source=source,
        title_hint=title,
        company_hint=company,
        location_hint=location,
        seniority_hint=criteria.get("seniority level"),
        employment_type_hint=criteria.get("employment type"),
        industry_hint=criteria.get("industries"),
    )


def _is_challenge_or_authwall_html(raw_html: str, final_url: str) -> bool:
    lowered_url = final_url.casefold()
    if any(marker in lowered_url for marker in ("/authwall", "/login", "/checkpoint", "/uas/login")):
        return True
    lowered_html = raw_html.casefold()
    return (
        'http-equiv="refresh"' in lowered_html
        and "linkedin.com" in lowered_html
        and len(raw_html) < 40_000
    )


def parse_job_html(raw_html: str, source: JobSourceInfo) -> ScrapedJobPosting | None:
    """Extract job description text and metadata from raw HTML across job platforms."""
    soup = BeautifulSoup(raw_html, "html.parser")

    ld_posting = _find_job_posting_ld(soup)
    if ld_posting is not None:
        parsed_ld = _parse_from_json_ld(ld_posting, source)
        if parsed_ld is not None:
            return parsed_ld

    if source.platform == "linkedin":
        linkedin_parsed = _parse_linkedin_dom(soup, source)
        if linkedin_parsed is not None:
            return linkedin_parsed

    title = _extract_generic_title(soup)
    company = _extract_meta_content(soup, "og:site_name")
    desc_node = _first_matching_tag(soup, DESCRIPTION_SELECTORS)
    body_html = str(desc_node) if desc_node is not None else str(soup.body or soup)
    desc_text = html_fragment_to_text(body_html)
    if len(desc_text.strip()) < 40:
        return None

    header = [x for x in (title, f"Company: {company}" if company else None) if x]
    return ScrapedJobPosting(
        text="\n".join([*header, desc_text]),
        source=source,
        title_hint=title,
        company_hint=company,
    )


def _extract_generic_title(soup: BeautifulSoup) -> str | None:
    h1 = soup.find("h1")
    if h1:
        text = h1.get_text(" ", strip=True)
        if 2 <= len(text) <= 120:
            return text
    return _extract_meta_content(soup, "og:title")


def _extract_meta_content(soup: BeautifulSoup, prop_name: str) -> str | None:
    meta = soup.find("meta", attrs={"property": prop_name}) or soup.find(
        "meta", attrs={"name": prop_name}
    )
    if isinstance(meta, Tag):
        content = str(meta.get("content") or "").strip()
        return content or None
    return None


def _first_matching_tag(soup: BeautifulSoup, selectors: tuple[str, ...]) -> Tag | None:
    for selector in selectors:
        node = soup.select_one(selector)
        if node is not None and len(node.get_text(" ", strip=True)) >= 40:
            return node
    return None


def _parse_greenhouse_json(payload: dict[str, object], source: JobSourceInfo) -> ScrapedJobPosting | None:
    content_html = str(payload.get("content") or "").strip()
    if not content_html:
        return None
    desc_text = html_fragment_to_text(content_html)
    title = str(payload.get("title") or "").strip() or None
    loc_obj = payload.get("location")
    location = str(loc_obj.get("name")).strip() if isinstance(loc_obj, dict) and loc_obj.get("name") else None
    company = str(payload.get("company_name") or "").strip() or None
    header = [x for x in (title, f"Company: {company}" if company else None, f"Location: {location}" if location else None) if x]
    return ScrapedJobPosting(
        text="\n".join([*header, desc_text]),
        source=source,
        title_hint=title,
        company_hint=company,
        location_hint=location,
    )


class JobScraperService:
    """Fetches and parses public job postings using async HTTPX with graceful fallbacks."""

    def __init__(
        self,
        *,
        http_client: httpx.AsyncClient | None = None,
        timeout_seconds: float = 15.0,
        user_agent: str = "Mozilla/5.0",
        allow_private_network_urls: bool = False,
    ) -> None:
        self._external_client = http_client
        self._timeout = timeout_seconds
        self._user_agent = user_agent
        self._allow_private = allow_private_network_urls

    async def resolve_job_input(
        self,
        *,
        url: str | None = None,
        text: str | None = None,
        html: str | None = None,
    ) -> ScrapedJobPosting:
        """Resolve a job posting from URL, raw HTML, or pasted text."""
        normalized = normalize_job_url(url) if url else None

        if html and html.strip():
            source = self._build_source_info(normalized, source_type="html", fetched_live=False)
            parsed = parse_job_html(html, source)
            if parsed is not None:
                return parsed
            plain = html_fragment_to_text(html)
            return ScrapedJobPosting(text=plain, source=source)

        if normalized is not None:
            return await self._fetch_from_url_with_fallback(normalized, fallback_text=text)

        source = JobSourceInfo(source_type="text", platform=_infer_text_platform(text or ""))
        return ScrapedJobPosting(text=(text or "").strip(), source=source)

    async def _fetch_from_url_with_fallback(
        self,
        normalized: NormalizedJobUrl,
        *,
        fallback_text: str | None,
    ) -> ScrapedJobPosting:
        parsed_target = urlparse(normalized.canonical_url)
        if not self._allow_private and parsed_target.hostname:
            validate_public_hostname(parsed_target.hostname)

        last_status: int | None = None
        last_error: str | None = None
        for candidate_url in normalized.fetch_urls:
            candidate_host = urlparse(candidate_url).hostname
            if not self._allow_private and candidate_host:
                validate_public_hostname(candidate_host)
            posting, status_code, err = await self._try_fetch_candidate(candidate_url, normalized)
            if posting is not None:
                return posting
            last_status = status_code or last_status
            last_error = err or last_error

        if fallback_text and fallback_text.strip():
            source = self._build_source_info(normalized, source_type="text", fetched_live=False)
            warning = (
                f"Live fetch from {normalized.platform} was unavailable "
                f"(status={last_status or 'blocked'}); extracted using supplied fallback text."
            )
            return ScrapedJobPosting(
                text=fallback_text.strip(),
                source=source,
                warnings=[warning],
            )

        raise PlatformAccessBlockedError(
            f"Unable to fetch public job description directly from {normalized.platform} "
            f"(HTTP status: {last_status or 'network_error'}).",
            details={
                "platform": normalized.platform,
                "source_url": normalized.original_url,
                "canonical_url": normalized.canonical_url,
                "external_job_id": normalized.external_job_id,
                "http_status": last_status,
                "reason": last_error or "Authentication wall or anti-bot rate limit encountered.",
                "hint": "Paste the visible job post text in the 'text' field (optionally alongside 'url') to extract immediately.",
            },
        )

    async def _try_fetch_candidate(
        self,
        candidate_url: str,
        normalized: NormalizedJobUrl,
    ) -> tuple[ScrapedJobPosting | None, int | None, str | None]:
        headers = {
            "User-Agent": self._user_agent,
            "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
        }
        try:
            response = await self._get(candidate_url, headers=headers)
        except httpx.HTTPError as exc:
            return None, None, str(exc)

        if response.status_code in {401, 403, 404, 429, 999} or response.status_code >= 400:
            return None, response.status_code, f"HTTP {response.status_code}"

        content_type = response.headers.get("content-type", "").casefold()
        source = self._build_source_info(normalized, source_type="url", fetched_live=True)

        if "application/json" in content_type and normalized.platform == "greenhouse":
            try:
                data = response.json()
            except ValueError:
                return None, response.status_code, "Invalid JSON payload"
            if isinstance(data, dict):
                return _parse_greenhouse_json(data, source), response.status_code, None

        body = response.text
        if _is_challenge_or_authwall_html(body, str(response.url)):
            return None, response.status_code, "Platform redirected to login or authwall"

        parsed = parse_job_html(body, source)
        if parsed is None:
            return None, response.status_code, "No readable job description found in page HTML"
        return parsed, response.status_code, None

    async def _get(self, url: str, *, headers: dict[str, str]) -> httpx.Response:
        if self._external_client is not None:
            return await self._external_client.get(url, headers=headers, follow_redirects=True)
        async with httpx.AsyncClient(timeout=self._timeout, follow_redirects=True) as client:
            return await client.get(url, headers=headers)

    @staticmethod
    def _build_source_info(
        normalized: NormalizedJobUrl | None,
        *,
        source_type: str,
        fetched_live: bool,
    ) -> JobSourceInfo:
        if normalized is None:
            return JobSourceInfo(source_type=source_type, fetched_live=fetched_live)  # type: ignore[arg-type]
        return JobSourceInfo(
            source_type=source_type,  # type: ignore[arg-type]
            platform=normalized.platform,
            source_url=normalized.original_url,
            canonical_url=normalized.canonical_url,
            external_job_id=normalized.external_job_id,
            search_keywords_hint=normalized.search_keywords_hint,
            fetched_live=fetched_live,
        )


def _infer_text_platform(text: str) -> JobPlatform | None:
    lowered = text.casefold()
    if "benefits found in job post" in lowered or ("about the job" in lowered and "… more" in lowered):
        return "linkedin"
    return None
