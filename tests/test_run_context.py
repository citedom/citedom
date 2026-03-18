# ABOUTME: Unit tests for the RunContext persistence layer.
# ABOUTME: Tests directory creation, file saving, and slug generation.

import json
from pathlib import Path

from geo_optimizer.run_context import RunContext, _url_to_slug


class TestUrlToSlug:
    def test_homepage(self):
        assert _url_to_slug("https://steel.dev/") == "steel.dev_index"

    def test_subpage(self):
        slug = _url_to_slug("https://steel.dev/docs/getting-started")
        assert slug == "steel.dev_docs_getting-started"

    def test_no_path(self):
        assert _url_to_slug("https://example.com") == "example.com_index"

    def test_special_chars_replaced(self):
        slug = _url_to_slug("https://example.com/foo?bar=1&baz=2")
        # Query string chars should be replaced with underscores
        assert "?" not in slug
        assert "&" not in slug

    def test_slug_length_capped(self):
        long_path = "/a" * 200
        slug = _url_to_slug(f"https://example.com{long_path}")
        assert len(slug) <= 200


class TestRunContext:
    def test_creates_directory_structure(self, tmp_path: Path):
        ctx = RunContext("https://steel.dev", base_dir=tmp_path)
        assert ctx.run_dir.exists()
        assert ctx.scrapes_dir.exists()
        assert ctx.analyses_dir.exists()
        assert "steel.dev" in ctx.run_dir.name

    def test_run_dir_contains_timestamp(self, tmp_path: Path):
        ctx = RunContext("https://example.com", base_dir=tmp_path)
        # Should contain date-like pattern
        name = ctx.run_dir.name
        assert "example.com_" in name
        assert "202" in name  # Year prefix

    def test_save_scrape_html(self, tmp_path: Path):
        ctx = RunContext("https://steel.dev", base_dir=tmp_path)
        ctx.save_scrape(
            url="https://steel.dev/",
            html="<html><body>Hello</body></html>",
            markdown="# Hello",
            metadata={"title": "Steel"},
        )
        html_files = list(ctx.scrapes_dir.glob("*.html"))
        assert len(html_files) == 1
        assert "Hello" in html_files[0].read_text()

    def test_save_scrape_markdown(self, tmp_path: Path):
        ctx = RunContext("https://steel.dev", base_dir=tmp_path)
        ctx.save_scrape(
            url="https://steel.dev/",
            html="<html></html>",
            markdown="# Steel Browser API",
            metadata={"title": "Steel"},
        )
        md_files = list(ctx.scrapes_dir.glob("*.md"))
        assert len(md_files) == 1
        assert "Steel Browser API" in md_files[0].read_text()

    def test_save_scrape_metadata_json(self, tmp_path: Path):
        ctx = RunContext("https://steel.dev", base_dir=tmp_path)
        ctx.save_scrape(
            url="https://steel.dev/",
            html="<html></html>",
            markdown="",
            metadata={"title": "Steel", "headings": ["h1: Main"]},
        )
        meta_files = list(ctx.scrapes_dir.glob("*_metadata.json"))
        assert len(meta_files) == 1
        data = json.loads(meta_files[0].read_text())
        assert data["title"] == "Steel"

    def test_save_analysis(self, tmp_path: Path):
        ctx = RunContext("https://steel.dev", base_dir=tmp_path)
        ctx.save_analysis("https://steel.dev/", {"url": "https://steel.dev/", "score": 0.75})
        analysis_files = list(ctx.analyses_dir.glob("*_analysis.json"))
        assert len(analysis_files) == 1
        data = json.loads(analysis_files[0].read_text())
        assert data["score"] == 0.75

    def test_save_report(self, tmp_path: Path):
        ctx = RunContext("https://steel.dev", base_dir=tmp_path)
        md_path = ctx.save_report(
            report_data={"ai_visibility_score": 48.0},
            report_markdown="# GEO Report\nScore: 48.0",
        )
        assert md_path.exists()
        assert "GEO Report" in md_path.read_text()
        json_path = ctx.run_dir / "report.json"
        assert json_path.exists()
        data = json.loads(json_path.read_text())
        assert data["ai_visibility_score"] == 48.0

    def test_multiple_pages_saved(self, tmp_path: Path):
        ctx = RunContext("https://steel.dev", base_dir=tmp_path)
        ctx.save_scrape("https://steel.dev/", "<html>1</html>", "# Home", {"title": "Home"})
        ctx.save_scrape("https://steel.dev/docs", "<html>2</html>", "# Docs", {"title": "Docs"})
        html_files = list(ctx.scrapes_dir.glob("*.html"))
        assert len(html_files) == 2

    def test_empty_content_not_saved(self, tmp_path: Path):
        ctx = RunContext("https://steel.dev", base_dir=tmp_path)
        ctx.save_scrape("https://steel.dev/", "", "", {"title": "Empty"})
        html_files = list(ctx.scrapes_dir.glob("*.html"))
        md_files = list(ctx.scrapes_dir.glob("*.md"))
        assert len(html_files) == 0
        assert len(md_files) == 0
        # Metadata should still be saved
        meta_files = list(ctx.scrapes_dir.glob("*_metadata.json"))
        assert len(meta_files) == 1
