# ABOUTME: Manages per-run output directories under runs/ with datetime-suffixed folder names.
# ABOUTME: Persists all scraped HTML/markdown, analysis JSON, and final reports for each run.

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

logger = logging.getLogger(__name__)


class RunContext:
    """Creates and manages a timestamped run directory under ``runs/``.

    Directory layout for a run::

        runs/
          steel.dev_2026-03-17_161400/
            scrapes/
              steel.dev_index.html
              steel.dev_index.md
              steel.dev_index_metadata.json
              steel.dev_docs.html
              ...
            analyses/
              steel.dev_index_analysis.json
              ...
            report.json
            report.md
    """

    def __init__(self, url: str, base_dir: Path | None = None) -> None:
        domain = urlparse(url).netloc or "unknown"
        timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d_%H%M%S")
        folder_name = f"{domain}_{timestamp}"

        root = base_dir or Path.cwd()
        self.run_dir = root / "runs" / folder_name
        self.scrapes_dir = self.run_dir / "scrapes"
        self.analyses_dir = self.run_dir / "analyses"

        self.run_dir.mkdir(parents=True, exist_ok=True)
        self.scrapes_dir.mkdir(exist_ok=True)
        self.analyses_dir.mkdir(exist_ok=True)

        logger.info("Run directory: %s", self.run_dir)

    # ------------------------------------------------------------------
    # Persist scraped data
    # ------------------------------------------------------------------

    def save_scrape(self, url: str, html: str, markdown: str, metadata: dict) -> None:
        """Save all scraped content for a single page.

        Args:
            url: The scraped URL.
            html: Raw HTML content.
            markdown: Extracted markdown content.
            metadata: Dict of page metadata (title, description, headings, etc.).
        """
        slug = _url_to_slug(url)

        if html:
            html_path = self.scrapes_dir / f"{slug}.html"
            html_path.write_text(html, encoding="utf-8")

        if markdown:
            md_path = self.scrapes_dir / f"{slug}.md"
            md_path.write_text(markdown, encoding="utf-8")

        meta_path = self.scrapes_dir / f"{slug}_metadata.json"
        meta_path.write_text(
            json.dumps(metadata, indent=2, default=str, ensure_ascii=False),
            encoding="utf-8",
        )

    # ------------------------------------------------------------------
    # Persist analysis results
    # ------------------------------------------------------------------

    def save_analysis(self, url: str, analysis_data: dict) -> None:
        """Save the analysis JSON for a single page.

        Args:
            url: The analyzed URL.
            analysis_data: Serialized ContentAnalysis dict.
        """
        slug = _url_to_slug(url)
        path = self.analyses_dir / f"{slug}_analysis.json"
        path.write_text(
            json.dumps(analysis_data, indent=2, default=str, ensure_ascii=False),
            encoding="utf-8",
        )

    # ------------------------------------------------------------------
    # Persist final report
    # ------------------------------------------------------------------

    def save_report(self, report_data: dict, report_markdown: str) -> Path:
        """Save the final report as both JSON and markdown.

        Args:
            report_data: Serialized GEOReport dict.
            report_markdown: Rendered markdown report.

        Returns:
            Path to the saved markdown report.
        """
        json_path = self.run_dir / "report.json"
        json_path.write_text(
            json.dumps(report_data, indent=2, default=str, ensure_ascii=False),
            encoding="utf-8",
        )

        md_path = self.run_dir / "report.md"
        md_path.write_text(report_markdown, encoding="utf-8")

        return md_path


def _url_to_slug(url: str) -> str:
    """Convert a URL to a filesystem-safe slug.

    Examples:
        https://steel.dev/ -> steel.dev_index
        https://steel.dev/docs/getting-started -> steel.dev_docs_getting-started
    """
    parsed = urlparse(url)
    domain = parsed.netloc or "unknown"
    path = parsed.path.strip("/")
    if not path:
        path = "index"
    # Replace path separators with underscores
    path = path.replace("/", "_")
    # Remove query strings and fragments for cleanliness
    slug = f"{domain}_{path}"
    # Ensure filesystem safety
    safe_chars = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-")
    slug = "".join(c if c in safe_chars else "_" for c in slug)
    # Collapse repeated underscores
    while "__" in slug:
        slug = slug.replace("__", "_")
    return slug[:200]  # Cap length for filesystem safety
