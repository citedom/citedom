# ABOUTME: Unit tests for the Jinja2 prompt template loader.
# ABOUTME: Verifies all templates load and render with expected variables.

from geo_optimizer.prompts import load_prompt


class TestLoadPrompt:
    def test_strategy_system_loads(self):
        result = load_prompt("strategy_system.j2")
        assert "Generative Engine Optimization" in result
        assert "30-40%" in result

    def test_strategy_eval_renders_variables(self):
        result = load_prompt("strategy_eval.j2", url="https://example.com", content="Test content")
        assert "https://example.com" in result
        assert "Test content" in result
        assert "citing_sources" in result

    def test_swot_system_loads(self):
        result = load_prompt("swot_system.j2")
        assert "strengths" in result.lower() or "GEO" in result

    def test_swot_eval_renders_variables(self):
        result = load_prompt(
            "swot_eval.j2",
            geo16_json='{"score": 0.5}',
            url="https://example.com",
            content_preview="Some content here",
        )
        assert "https://example.com" in result
        assert "Some content here" in result

    def test_queries_eval_renders_variables(self):
        result = load_prompt(
            "queries_eval.j2",
            url="https://steel.dev",
            content_preview="Browser API for AI",
        )
        assert "steel.dev" in result

    def test_competitor_eval_renders_variables(self):
        result = load_prompt(
            "competitor_eval.j2",
            query="browser automation tools",
            url="https://steel.dev",
        )
        assert "browser automation tools" in result
        assert "steel.dev" in result

    def test_executive_summary_renders_variables(self):
        result = load_prompt(
            "executive_summary.j2",
            domain="steel.dev",
            ai_visibility="48.0",
            pages_analyzed=5,
            strengths="Good metadata, Strong structured data",
            weaknesses="Low citations",
        )
        assert "steel.dev" in result
        assert "48.0" in result
        assert "Good metadata" in result

    def test_geval_system_loads(self):
        result = load_prompt("geval_system.j2")
        assert "1 and 5" in result

    def test_enhance_analysis_loads(self):
        result = load_prompt("enhance_analysis.j2")
        assert "citation_density" in result
        assert "readability" in result

    def test_enhance_analysis_system_loads(self):
        result = load_prompt("enhance_analysis_system.j2")
        assert "GEO" in result
