"""Tests for LinkedIn & hiring platform URL normalization, HTML/JSON-LD parsing, and SSRF protection."""

from __future__ import annotations

import json

import httpx
import pytest

from app.exceptions import InvalidJobUrlError, PlatformAccessBlockedError
from app.services.job_scraper import JobScraperService, normalize_job_url

USER_LINKEDIN_URL = (
    "https://www.linkedin.com/jobs/search-results/?currentJobId=4492927711"
    "&eBP=NOT_ELIGIBLE_FOR_CHARGING&refId=IfnQ%2BlBdVO9bzP%2FT49SszQ%3D%3D"
    "&trackingId=RAPII%2BntoNcMvQyBZ4NQ0g%3D%3D"
    "&keywords=Back%20End%20Developer%20or%20Python%20Developer%20or%20Software%20Engineer%2C%20hybrid%20or%20remote"
    "&origin=PREFERENCES_LANDING&geoId=100506914%2C102221843%2C112182765"
)


def test_normalize_linkedin_search_results_url() -> None:
    normalized = normalize_job_url(USER_LINKEDIN_URL)

    assert normalized.platform == "linkedin"
    assert normalized.external_job_id == "4492927711"
    assert normalized.canonical_url == "https://www.linkedin.com/jobs/view/4492927711"
    assert normalized.fetch_urls[0] == "https://www.linkedin.com/jobs-guest/jobs/api/jobPosting/4492927711"
    assert normalized.search_keywords_hint == (
        "Back End Developer or Python Developer or Software Engineer, hybrid or remote"
    )


def test_normalize_linkedin_direct_view_and_greenhouse_urls() -> None:
    li_view = normalize_job_url("https://www.linkedin.com/jobs/view/python-application-engineer-4492927711/")
    assert li_view.platform == "linkedin"
    assert li_view.external_job_id == "4492927711"

    gh = normalize_job_url("https://boards.greenhouse.io/acme/jobs/9876543")
    assert gh.platform == "greenhouse"
    assert gh.external_job_id == "9876543"
    assert gh.fetch_urls[0] == "https://boards-api.greenhouse.io/v1/boards/acme/jobs/9876543"


@pytest.mark.asyncio
async def test_scrape_linkedin_guest_dom_via_mock_transport(sample_linkedin_jd_text: str) -> None:
    html_body = f"""
    <html>
      <body>
        <h2 class="top-card-layout__title">Python Application Engineer</h2>
        <a class="topcard__org-name-link">Archer IT Recruitment</a>
        <span class="topcard__flavor--bullet">Dublin, Ireland</span>
        <div class="show-more-less-html__markup">
          <p>{sample_linkedin_jd_text.replace(chr(10), '</p><p>')}</p>
        </div>
        <li class="description__job-criteria-item">
          <h3 class="description__job-criteria-subheader">Seniority level</h3>
          <span class="description__job-criteria-text">Mid-Senior level</span>
        </li>
      </body>
    </html>
    """

    def handler(request: httpx.Request) -> httpx.Response:
        assert "4492927711" in str(request.url)
        return httpx.Response(200, text=html_body, headers={"content-type": "text/html"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        scraper = JobScraperService(http_client=client, allow_private_network_urls=True)
        posting = await scraper.resolve_job_input(url=USER_LINKEDIN_URL)

    assert posting.source.platform == "linkedin"
    assert posting.source.fetched_live is True
    assert posting.source.external_job_id == "4492927711"
    assert posting.title_hint == "Python Application Engineer"
    assert posting.company_hint == "Archer IT Recruitment"
    assert posting.location_hint == "Dublin, Ireland"
    assert "FastAPI" in posting.text


@pytest.mark.asyncio
async def test_scrape_json_ld_job_posting_from_any_hiring_platform() -> None:
    ld_payload = {
        "@context": "https://schema.org",
        "@type": "JobPosting",
        "title": "Backend Python Developer",
        "hiringOrganization": {"@type": "Organization", "name": "CloudScale"},
        "jobLocation": {
            "@type": "Place",
            "address": {"addressLocality": "Berlin", "addressCountry": "Germany"},
        },
        "employmentType": "FULL_TIME",
        "jobLocationType": "TELECOMMUTE",
        "description": "<h3>Requirements</h3><ul><li>3+ years Python and FastAPI experience</li><li>PostgreSQL and Docker</li></ul>",
    }
    page_html = f'<html><head><script type="application/ld+json">{json.dumps(ld_payload)}</script></head><body></body></html>'

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text=page_html, headers={"content-type": "text/html"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        scraper = JobScraperService(http_client=client, allow_private_network_urls=True)
        posting = await scraper.resolve_job_input(url="https://jobs.ashbyhq.com/cloudscale/backend-python")

    assert posting.source.platform == "ashby"
    assert posting.title_hint == "Backend Python Developer"
    assert posting.company_hint == "CloudScale"
    assert posting.location_hint == "Berlin, Germany"
    assert posting.work_arrangement_hint == "Remote"
    assert "FastAPI" in posting.text


@pytest.mark.asyncio
async def test_authwall_or_rate_limit_uses_fallback_text_or_raises_clean_error(
    sample_linkedin_jd_text: str,
) -> None:
    def blocked_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, text="Rate limited")

    async with httpx.AsyncClient(transport=httpx.MockTransport(blocked_handler)) as client:
        scraper = JobScraperService(http_client=client, allow_private_network_urls=True)

        # With fallback text -> succeeds and preserves LinkedIn URL metadata
        recovered = await scraper.resolve_job_input(
            url=USER_LINKEDIN_URL,
            text=sample_linkedin_jd_text,
        )
        assert recovered.source.platform == "linkedin"
        assert recovered.source.external_job_id == "4492927711"
        assert recovered.source.fetched_live is False
        assert recovered.warnings

        # Without fallback text -> raises structured PlatformAccessBlockedError
        with pytest.raises(PlatformAccessBlockedError) as exc_info:
            await scraper.resolve_job_input(url=USER_LINKEDIN_URL)
        assert exc_info.value.details["external_job_id"] == "4492927711"


@pytest.mark.asyncio
async def test_ssrf_private_hosts_are_blocked() -> None:
    scraper = JobScraperService(allow_private_network_urls=False)
    for blocked_url in (
        "http://localhost:8000/jobs/1",
        "http://127.0.0.1:8080/internal",
        "http://169.254.169.254/latest/meta-data/",
    ):
        with pytest.raises(InvalidJobUrlError):
            await scraper.resolve_job_input(url=blocked_url)
