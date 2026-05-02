# ABOUTME: Unit tests for the reusable citedom engine entry point.
# ABOUTME: Verifies the SDK surface can run a single-page analysis and persist outputs.

from pathlib import Path

import pytest

from citedom.engine import CitedomEngine
from citedom.scraper import ScrapeResult


@pytest.mark.asyncio
async def test_engine_quick_persists_run(monkeypatch, tmp_path: Path):
    async def fake_scrape_url(url: str, stealth: bool = True) -> ScrapeResult:
        return ScrapeResult(
            url=url,
            title="Example",
            html="<html><body><main><article><p>Example content</p></article></main></body></html>",
            markdown="Example content",
            headings=["h1: Example"],
            links=["https://example.com/about"],
            status_code=200,
        )

    monkeypatch.setattr("citedom.engine.scrape_url", fake_scrape_url)

    engine = CitedomEngine(base_dir=tmp_path)
    result = await engine.quick("https://example.com", stealth=False)

    assert result.report.domain == "example.com"
    assert len(result.analyses) == 1
    assert result.run_context.run_dir.exists()
    assert (result.run_context.run_dir / "report.json").exists()
    assert (result.run_context.run_dir / "report.md").exists()
