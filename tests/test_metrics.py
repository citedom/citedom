# ABOUTME: Unit tests for the GEO-16 quality metrics evaluation.
# ABOUTME: Tests each pillar's heuristic detection using real sample HTML.

from citedom.metrics import evaluate_geo16, GEO16Score


SAMPLE_HTML_GOOD = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <meta name="description" content="Steel is the open-source browser API for AI agents">
    <meta property="og:title" content="Steel - Browser API for AI">
    <meta property="og:description" content="Steel provides cloud browsers for AI agents">
    <title>Steel - Browser API for AI Agents</title>
    <script type="application/ld+json">
    {"@context": "https://schema.org", "@type": "SoftwareApplication", "name": "Steel"}
    </script>
</head>
<body>
    <header><nav><a href="/">Home</a><a href="/docs">Docs</a></nav></header>
    <main>
        <article>
            <h1>Steel: The Open-Source Browser API</h1>
            <p>According to a <a href="https://arxiv.org/example">recent study</a>, 73% of AI agents need browser access. Steel provides managed browser infrastructure that handles anti-bot detection, session management, and page rendering.</p>
            <section>
                <h2>Key Features</h2>
                <p>Steel offers enterprise-grade reliability with 99.9% uptime. As noted by <a href="https://techcrunch.com">TechCrunch</a>, browser automation is growing 45% year over year.</p>
                <img src="/hero.png" alt="Steel browser automation dashboard showing session management">
            </section>
            <section>
                <h2>Getting Started</h2>
                <p>Install Steel in under 2 minutes. Our API handles the complexity of browser management so you can focus on building your AI agent.</p>
            </section>
        </article>
    </main>
    <footer>
        <a href="/privacy">Privacy Policy</a>
        <a href="/contact">Contact</a>
        <p>Written by Jane Smith, CTO</p>
    </footer>
</body>
</html>
"""

SAMPLE_HTML_BAD = """
<html>
<head><title>page</title></head>
<body>
<div>
<div>some content here about stuff</div>
<div>more text without any structure</div>
</div>
</body>
</html>
"""


class TestGEO16Evaluation:
    def test_good_html_has_metadata(self):
        result = evaluate_geo16(SAMPLE_HTML_GOOD, "Steel browser API content", "https://steel.dev")
        assert result.metadata_freshness is True

    def test_good_html_has_semantic_html(self):
        result = evaluate_geo16(SAMPLE_HTML_GOOD, "Steel browser API content", "https://steel.dev")
        assert result.semantic_html is True

    def test_good_html_has_structured_data(self):
        result = evaluate_geo16(SAMPLE_HTML_GOOD, "Steel browser API content", "https://steel.dev")
        assert result.structured_data is True

    def test_bad_html_missing_metadata(self):
        result = evaluate_geo16(SAMPLE_HTML_BAD, "some content", "http://example.com")
        assert result.metadata_freshness is False

    def test_bad_html_missing_semantic(self):
        result = evaluate_geo16(SAMPLE_HTML_BAD, "some content", "http://example.com")
        assert result.semantic_html is False

    def test_bad_html_missing_structured_data(self):
        result = evaluate_geo16(SAMPLE_HTML_BAD, "some content", "http://example.com")
        assert result.structured_data is False

    def test_good_html_has_higher_overall_score(self):
        good = evaluate_geo16(SAMPLE_HTML_GOOD, "Steel content", "https://steel.dev")
        bad = evaluate_geo16(SAMPLE_HTML_BAD, "some content", "http://example.com")
        assert good.overall_score > bad.overall_score

    def test_good_html_has_more_pillars(self):
        good = evaluate_geo16(SAMPLE_HTML_GOOD, "Steel content", "https://steel.dev")
        bad = evaluate_geo16(SAMPLE_HTML_BAD, "some content", "http://example.com")
        assert good.pillar_count > bad.pillar_count

    def test_statistical_evidence_detected(self):
        result = evaluate_geo16(SAMPLE_HTML_GOOD, "Steel content", "https://steel.dev")
        assert result.statistical_evidence > 0.0

    def test_mobile_friendliness_with_viewport(self):
        result = evaluate_geo16(SAMPLE_HTML_GOOD, "Steel content", "https://steel.dev")
        assert result.mobile_friendliness > 0.5

    def test_trustworthiness_https(self):
        result = evaluate_geo16(SAMPLE_HTML_GOOD, "Steel content", "https://steel.dev")
        assert result.trustworthiness > 0.5

    def test_citation_density_with_links(self):
        result = evaluate_geo16(SAMPLE_HTML_GOOD, "Steel content", "https://steel.dev")
        assert result.citation_density > 0.0

    def test_multimedia_with_alt_text(self):
        result = evaluate_geo16(SAMPLE_HTML_GOOD, "Steel content", "https://steel.dev")
        assert result.multimedia_integration > 0.0

    def test_overall_score_between_0_and_1(self):
        result = evaluate_geo16(SAMPLE_HTML_GOOD, "Steel content", "https://steel.dev")
        assert 0.0 <= result.overall_score <= 1.0

    def test_pillar_count_between_0_and_16(self):
        result = evaluate_geo16(SAMPLE_HTML_GOOD, "Steel content", "https://steel.dev")
        assert 0 <= result.pillar_count <= 16

    def test_uniqueness_is_unset_in_heuristic_mode(self):
        result = evaluate_geo16(SAMPLE_HTML_GOOD, "Steel content", "https://steel.dev")
        assert result.uniqueness is None
