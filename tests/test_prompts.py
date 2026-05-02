# ABOUTME: Unit tests for the Jinja2 prompt template loader.
# ABOUTME: Verifies the OSS example prompt loads and renders expected variables.

from citedom.prompts import load_prompt


class TestLoadPrompt:
    def test_example_summary_renders_variables(self):
        result = load_prompt(
            "example_summary.j2",
            domain="example.com",
            ai_visibility="42.0",
            pages_analyzed=1,
            strengths="Strong citations",
            weaknesses="Low structured data",
            site_type="general",
        )
        assert "example.com" in result
        assert "42.0" in result
        assert "Strong citations" in result
        assert "Low structured data" in result
        assert "general" in result
