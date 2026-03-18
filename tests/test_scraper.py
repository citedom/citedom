# ABOUTME: Unit tests for scraper HTML parsing and content extraction.
# ABOUTME: Tests link extraction, heading extraction, and structured data parsing.

from geo_optimizer.scraper import extract_page_metadata


SAMPLE_HTML = """
<!DOCTYPE html>
<html>
<head>
    <title>Test Page</title>
    <meta name="description" content="A test page for scraping">
    <script type="application/ld+json">
    {"@context": "https://schema.org", "@type": "WebPage", "name": "Test"}
    </script>
</head>
<body>
    <h1>Main Heading</h1>
    <h2>Sub Heading 1</h2>
    <p>Content with a <a href="https://example.com">link</a></p>
    <h2>Sub Heading 2</h2>
    <p>More content with <a href="/internal">internal link</a></p>
</body>
</html>
"""


class TestExtractPageMetadata:
    def test_extracts_title(self):
        meta = extract_page_metadata(SAMPLE_HTML, "https://test.com")
        assert meta["title"] == "Test Page"

    def test_extracts_meta_description(self):
        meta = extract_page_metadata(SAMPLE_HTML, "https://test.com")
        assert meta["meta_description"] == "A test page for scraping"

    def test_extracts_headings(self):
        meta = extract_page_metadata(SAMPLE_HTML, "https://test.com")
        assert "Main Heading" in meta["headings"]
        assert "Sub Heading 1" in meta["headings"]

    def test_extracts_structured_data(self):
        meta = extract_page_metadata(SAMPLE_HTML, "https://test.com")
        assert len(meta["structured_data"]) > 0
        assert meta["structured_data"][0]["@type"] == "WebPage"

    def test_extracts_links(self):
        meta = extract_page_metadata(SAMPLE_HTML, "https://test.com")
        assert any("example.com" in link for link in meta["links"])

    def test_resolves_relative_links(self):
        meta = extract_page_metadata(SAMPLE_HTML, "https://test.com")
        assert any("test.com/internal" in link for link in meta["links"])
