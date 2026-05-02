# ABOUTME: Unit tests for the OSS analyzer contract after prompt-pack reduction.
# ABOUTME: Validates deterministic analyzer behavior and compatibility placeholders.

import pytest
from typing import Any

from citedom.analyzer import (
    ContentAnalysis,
    GEOAnalyzer,
)
from citedom.config import get_config, reset_config


@pytest.fixture(autouse=True)
def _clean_config():
    reset_config()
    yield
    reset_config()


class FakeLLMClient:
    """Fake LLM client retained only to validate OSS compatibility hooks."""

    async def chat(self, messages: list[dict], temperature: float = 0.3, max_tokens: int = 4096) -> str:
        return ""

    async def function_call(
        self,
        *,
        instructions: str,
        prompt: str,
        tool: dict[str, Any],
        model: str | None = None,
        reasoning_effort: str | None = None,
    ) -> dict:
        raise AssertionError("OSS analyzer should not invoke function_call()")


class TestAnalyzerOssBehavior:
    @pytest.fixture
    def sample_scrape(self):
        return {
            "url": "https://example.com",
            "html": "<html><body><p>Test content</p></body></html>",
        }

    @pytest.fixture
    def fake_llm(self):
        return FakeLLMClient()

    @pytest.mark.asyncio
    async def test_analyze_page_returns_content_analysis(self, fake_llm, sample_scrape):
        analyzer = GEOAnalyzer(fake_llm)
        result = await analyzer.analyze_page(sample_scrape, "Test content")
        assert isinstance(result, ContentAnalysis)
        assert result.url == "https://example.com"

    @pytest.mark.asyncio
    async def test_llm_is_ignored_for_oss_analysis(self, fake_llm, sample_scrape):
        analyzer = GEOAnalyzer(fake_llm)
        result = await analyzer.analyze_page(sample_scrape, "Test content")
        assert result.competitor_queries == []
        assert result.geo16.uniqueness is None

    @pytest.mark.asyncio
    async def test_analyze_competitors_placeholder(self, fake_llm):
        analyzer = GEOAnalyzer(fake_llm)
        results = await analyzer.analyze_competitors("https://example.com", ["test query"])
        assert len(results) == 1
        assert results[0]["query"] == "test query"
        assert results[0]["competitors"] == []


class TestLlmConfigRemainsOptional:
    def test_strategy_scoring_model(self):
        cfg = get_config().llm.strategy_scoring
        assert cfg.model == "gpt-5.4-mini"
        assert cfg.reasoning_effort == "medium"

    def test_swot_analysis_model(self):
        cfg = get_config().llm.swot_analysis
        assert cfg.model == "gpt-5.4-mini"
        assert cfg.reasoning_effort == "medium"

    def test_query_suggestions_model(self):
        cfg = get_config().llm.query_suggestions
        assert cfg.model == "gpt-5.4-mini"
        assert cfg.reasoning_effort == "low"

    def test_competitor_analysis_model(self):
        cfg = get_config().llm.competitor_analysis
        assert cfg.model == "gpt-5.4-mini"
        assert cfg.reasoning_effort == "medium"
