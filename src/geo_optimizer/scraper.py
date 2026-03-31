# ABOUTME: Web scraping module using Steel CLI and BeautifulSoup for content extraction.
# ABOUTME: Provides URL scraping, sitemap discovery, and structured data extraction for GEO analysis.

from __future__ import annotations

import asyncio
import json
import logging
import os
import subprocess
from urllib.parse import urljoin, urlparse

import warnings

import httpx
import trafilatura

DISABLE_STEEL = os.environ.get("DISABLE_STEEL", "").lower() in ("1", "true", "yes")

from geo_optimizer.config import get_config
from bs4 import BeautifulSoup, XMLParsedAsHTMLWarning
from pydantic import BaseModel, Field

warnings.filterwarnings("ignore", category=XMLParsedAsHTMLWarning)

logger = logging.getLogger(__name__)


class ScrapeResult(BaseModel):
    """Result of scraping a single URL."""

    url: str
    title: str = ""
    html: str = ""
    markdown: str = ""
    meta_description: str = ""
    headings: list[str] = Field(default_factory=list)
    structured_data: list[dict] = Field(default_factory=list)
    links: list[str] = Field(default_factory=list)
    status_code: int = 0


def _run_steel(url: str, stealth: bool = True, fmt: str | None = None) -> dict:
    """Run the steel CLI and return the nested ``data`` dict from JSON output.

    Steel CLI output structure: ``{success: bool, data: {content: ..., metadata: ..., links: ...}}``.
    When ``--format html`` is used, ``data.content`` is ``{html: "..."}``.
    When no format is specified (default markdown), ``data.content`` is the markdown string.
    """
    cmd = ["steel", "scrape", url, "--json"]
    if stealth and os.environ.get("STEEL_USE_PROXY", "").lower() in ("1", "true", "yes"):
        cmd.append("--use-proxy")
    if fmt:
        cmd.extend(["--format", fmt])

    try:
        cfg = get_config().scraping
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=cfg.steel_timeout)
        if result.returncode != 0:
            logger.error("steel CLI error (exit %d): %s", result.returncode, result.stderr)
            return {}
        parsed = json.loads(result.stdout)
        # Unwrap the Steel envelope: {success, data: {...}}
        data = parsed.get("data", parsed)
        return data if isinstance(data, dict) else {}
    except subprocess.TimeoutExpired:
        logger.error("steel CLI timed out for %s", url)
        return {}
    except json.JSONDecodeError:
        logger.error("Failed to parse steel CLI JSON output for %s", url)
        return {}
    except FileNotFoundError:
        logger.error("steel CLI not found. Ensure 'steel' is installed and on PATH.")
        return {}


def _extract_headings(soup: BeautifulSoup) -> list[str]:
    """Extract all h1-h6 heading text from parsed HTML."""
    headings = []
    for level in range(1, 7):
        for tag in soup.find_all(f"h{level}"):
            text = tag.get_text(strip=True)
            if text:
                headings.append(f"h{level}: {text}")
    return headings


def _extract_structured_data(soup: BeautifulSoup) -> list[dict]:
    """Extract JSON-LD structured data blocks from parsed HTML."""
    results = []
    for script in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(script.string)
            if isinstance(data, list):
                results.extend(data)
            elif isinstance(data, dict):
                results.append(data)
        except (json.JSONDecodeError, TypeError):
            continue
    return results


def _extract_links(soup: BeautifulSoup, base_url: str) -> list[str]:
    """Extract all href links from parsed HTML, resolving relative URLs."""
    links = []
    for a_tag in soup.find_all("a", href=True):
        href = a_tag["href"]
        resolved = urljoin(base_url, href)
        links.append(resolved)
    return links


def _extract_meta_description(soup: BeautifulSoup) -> str:
    """Extract the meta description content from parsed HTML."""
    tag = soup.find("meta", attrs={"name": "description"})
    if tag and tag.get("content"):
        return tag["content"]
    # Also check og:description as fallback
    tag = soup.find("meta", attrs={"property": "og:description"})
    if tag and tag.get("content"):
        return tag["content"]
    return ""


def _extract_title(soup: BeautifulSoup) -> str:
    """Extract the page title from parsed HTML."""
    if soup.title and soup.title.string:
        return soup.title.string.strip()
    return ""


async def scrape_url(url: str, stealth: bool = True) -> ScrapeResult:
    """Scrape a single URL using Steel CLI and extract structured information.

    Args:
        url: The URL to scrape.
        stealth: Whether to use stealth mode for the Steel CLI.

    Returns:
        A ScrapeResult containing the extracted page data.
    """
    loop = asyncio.get_event_loop()

    html = ""
    markdown = ""
    status_code = 0

    if not DISABLE_STEEL:
        # Fetch markdown content (default format)
        md_output = await loop.run_in_executor(None, _run_steel, url, stealth, None)
        md_content = md_output.get("content", "")
        if isinstance(md_content, dict):
            markdown = md_content.get("markdown", "") or md_content.get("html", "")
        elif isinstance(md_content, str):
            markdown = md_content

        # Fetch HTML content for structural analysis
        html_output = await loop.run_in_executor(None, _run_steel, url, stealth, "html")
        html_content = html_output.get("content", "")
        if isinstance(html_content, dict):
            html = html_content.get("html", "")
        elif isinstance(html_content, str):
            html = html_content

        # Status code is in metadata
        metadata = html_output.get("metadata", {}) or md_output.get("metadata", {})
        status_code = metadata.get("statusCode", 0) if isinstance(metadata, dict) else 0

    # Fallback: if Steel failed, use httpx + trafilatura
    if not html:
        logger.info("Steel unavailable, falling back to httpx for %s", url)
        try:
            cfg = get_config().scraping
            async with httpx.AsyncClient(
                timeout=cfg.http_timeout,
                follow_redirects=True,
                headers={"User-Agent": "Mozilla/5.0 (compatible; GEOOptimizer/1.0)"},
            ) as client:
                resp = await client.get(url)
                html = resp.text
                status_code = resp.status_code
                if not markdown:
                    markdown = trafilatura.extract(html, include_links=True, include_tables=True) or ""
        except Exception as exc:
            logger.warning("httpx fallback also failed for %s: %s", url, exc)

    if not html:
        logger.warning("No HTML content retrieved for %s", url)
        return ScrapeResult(url=url, markdown=markdown, status_code=status_code)

    soup = BeautifulSoup(html, "html.parser")

    return ScrapeResult(
        url=url,
        title=_extract_title(soup),
        html=html,
        markdown=markdown or (trafilatura.extract(html, include_links=True, include_tables=True) or ""),
        meta_description=_extract_meta_description(soup),
        headings=_extract_headings(soup),
        structured_data=_extract_structured_data(soup),
        links=_extract_links(soup, url),
        status_code=status_code,
    )


async def discover_urls(url: str, max_pages: int | None = None) -> list[str]:
    """Discover page URLs from sitemap.xml or homepage link crawling.

    Args:
        url: The base URL of the site.
        max_pages: Maximum number of URLs to return.

    Returns:
        A list of discovered page URLs.
    """
    if max_pages is None:
        max_pages = get_config().scraping.default_max_pages

    parsed = urlparse(url)
    base = f"{parsed.scheme}://{parsed.netloc}"
    sitemap_url = f"{base}/sitemap.xml"

    page_urls = await _urls_from_sitemap(sitemap_url, max_pages)

    if not page_urls:
        logger.info("No sitemap found at %s, falling back to link crawling", sitemap_url)
        page_urls = await _urls_from_crawl(url, base, max_pages)

    return page_urls[:max_pages]


async def scrape_sitemap(url: str, max_pages: int = 10) -> list[ScrapeResult]:
    """Scrape pages discovered via sitemap.xml, falling back to link crawling.

    Args:
        url: The base URL of the site.
        max_pages: Maximum number of pages to scrape.

    Returns:
        A list of ScrapeResult objects for each scraped page.
    """
    page_urls = await discover_urls(url, max_pages)

    results = []
    for page_url in page_urls:
        try:
            result = await scrape_url(page_url)
            results.append(result)
        except Exception:
            logger.exception("Failed to scrape %s", page_url)
    return results


async def _urls_from_sitemap(sitemap_url: str, max_pages: int) -> list[str]:
    """Attempt to fetch and parse sitemap.xml for page URLs.

    Handles both regular sitemaps and sitemap index files (which contain
    <sitemap><loc>...</loc></sitemap> entries pointing to child sitemaps).
    """
    try:
        async with httpx.AsyncClient(timeout=get_config().scraping.http_timeout) as client:
            response = await client.get(sitemap_url)
            if response.status_code != 200:
                return []
    except httpx.HTTPError:
        logger.debug("Could not fetch sitemap at %s", sitemap_url)
        return []

    # Use lxml XML parser if available, fall back to html.parser
    try:
        soup = BeautifulSoup(response.text, features="xml")
    except Exception:
        soup = BeautifulSoup(response.text, "html.parser")

    # Check if this is a sitemap index (contains <sitemap> tags)
    child_sitemaps = soup.find_all("sitemap")
    if child_sitemaps:
        urls: list[str] = []
        for sm in child_sitemaps:
            loc = sm.find("loc")
            if loc and loc.get_text(strip=True):
                child_urls = await _urls_from_sitemap(loc.get_text(strip=True), max_pages - len(urls))
                urls.extend(child_urls)
                if len(urls) >= max_pages:
                    break
        return urls[:max_pages]

    # Regular sitemap — collect <loc> entries
    urls = []
    for loc in soup.find_all("loc"):
        text = loc.get_text(strip=True)
        if text:
            urls.append(text)
        if len(urls) >= max_pages:
            break
    return urls


async def _urls_from_crawl(url: str, base: str, max_pages: int) -> list[str]:
    """Scrape the homepage and collect internal links as fallback."""
    homepage = await scrape_url(url)
    internal_links = [
        link for link in homepage.links if link.startswith(base) and link != url
    ]
    # Deduplicate while preserving order
    seen: set[str] = set()
    unique: list[str] = [url]
    seen.add(url)
    for link in internal_links:
        if link not in seen:
            seen.add(link)
            unique.append(link)
        if len(unique) >= max_pages:
            break
    return unique


def extract_page_metadata(html: str, base_url: str) -> dict:
    """Extract structured metadata from HTML for analysis.

    Args:
        html: Raw HTML string.
        base_url: The base URL of the page (for resolving relative links).

    Returns:
        Dict with title, meta_description, headings, structured_data, and links.
    """
    soup = BeautifulSoup(html, "html.parser")
    headings_raw = _extract_headings(soup)
    # Strip the "hN: " prefix for a cleaner list
    headings = [h.split(": ", 1)[1] if ": " in h else h for h in headings_raw]
    return {
        "title": _extract_title(soup),
        "meta_description": _extract_meta_description(soup),
        "headings": headings,
        "structured_data": _extract_structured_data(soup),
        "links": _extract_links(soup, base_url),
    }


def extract_page_text(html: str) -> str:
    """Extract clean readable text from HTML using trafilatura.

    Args:
        html: Raw HTML string.

    Returns:
        Extracted plain text, or empty string if extraction fails.
    """
    text = trafilatura.extract(html)
    return text if text else ""
