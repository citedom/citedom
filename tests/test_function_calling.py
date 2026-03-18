# ABOUTME: Unit tests for function calling tool schemas and analyzer integration.
# ABOUTME: Validates tool schema structure, strict mode compliance, and analyzer method wiring.

import json
from typing import Any

import pytest

from geo_optimizer.analyzer import (
    COMPETITOR_TOOL,
    QUERIES_TOOL,
    SWOT_TOOL,
    UNIQUENESS_TOOL,
    ContentAnalysis,
    GEOAnalyzer,
    _compute_visibility_score,
    _truncate,
)
from geo_optimizer.config import get_config, reset_config
from geo_optimizer.metrics import GEO16Score


@pytest.fixture(autouse=True)
def _clean_config():
    reset_config()
    yield
    reset_config()


# ---------------------------------------------------------------------------
# Tool schema validation
# ---------------------------------------------------------------------------


class TestUniquenessToolSchema:
    def test_type_and_name(self):
        assert UNIQUENESS_TOOL["type"] == "function"
        assert UNIQUENESS_TOOL["name"] == "score_uniqueness"

    def test_strict_mode(self):
        assert UNIQUENESS_TOOL["strict"] is True

    def test_has_required_fields(self):
        required = set(UNIQUENESS_TOOL["parameters"]["required"])
        assert required == {"score", "reasoning"}

    def test_no_additional_properties(self):
        assert UNIQUENESS_TOOL["parameters"]["additionalProperties"] is False

    def test_score_is_number(self):
        props = UNIQUENESS_TOOL["parameters"]["properties"]
        assert props["score"]["type"] == "number"

    def test_reasoning_is_string(self):
        props = UNIQUENESS_TOOL["parameters"]["properties"]
        assert props["reasoning"]["type"] == "string"


class TestSwotToolSchema:
    def test_type_and_name(self):
        assert SWOT_TOOL["type"] == "function"
        assert SWOT_TOOL["name"] == "report_swot"

    def test_strict_mode(self):
        assert SWOT_TOOL["strict"] is True

    def test_has_required_keys(self):
        required = set(SWOT_TOOL["parameters"]["required"])
        assert required == {"strengths", "weaknesses", "opportunities"}

    def test_no_additional_properties(self):
        assert SWOT_TOOL["parameters"]["additionalProperties"] is False

    def test_all_arrays_of_strings(self):
        for key in ("strengths", "weaknesses", "opportunities"):
            prop = SWOT_TOOL["parameters"]["properties"][key]
            assert prop["type"] == "array"
            assert prop["items"]["type"] == "string"


class TestQueriesToolSchema:
    def test_type_and_name(self):
        assert QUERIES_TOOL["type"] == "function"
        assert QUERIES_TOOL["name"] == "suggest_queries"

    def test_strict_mode(self):
        assert QUERIES_TOOL["strict"] is True

    def test_has_queries_array(self):
        props = QUERIES_TOOL["parameters"]["properties"]
        assert "queries" in props
        assert props["queries"]["type"] == "array"
        assert props["queries"]["items"]["type"] == "string"

    def test_no_additional_properties(self):
        assert QUERIES_TOOL["parameters"]["additionalProperties"] is False


class TestCompetitorToolSchema:
    def test_type_and_name(self):
        assert COMPETITOR_TOOL["type"] == "function"
        assert COMPETITOR_TOOL["name"] == "list_competitors"

    def test_strict_mode(self):
        assert COMPETITOR_TOOL["strict"] is True

    def test_competitors_array_structure(self):
        props = COMPETITOR_TOOL["parameters"]["properties"]
        assert "competitors" in props
        assert props["competitors"]["type"] == "array"
        item_props = props["competitors"]["items"]["properties"]
        assert "domain" in item_props
        assert "reason" in item_props
        assert "authority_score" in item_props

    def test_competitor_items_no_additional_properties(self):
        items = COMPETITOR_TOOL["parameters"]["properties"]["competitors"]["items"]
        assert items["additionalProperties"] is False

    def test_competitor_item_required_fields(self):
        items = COMPETITOR_TOOL["parameters"]["properties"]["competitors"]["items"]
        assert set(items["required"]) == {"domain", "reason", "authority_score"}


# ---------------------------------------------------------------------------
# Analyzer integration with a fake LLM that returns function call results
# ---------------------------------------------------------------------------


class FakeLLMClient:
    """Fake LLM client that returns predetermined function call results."""

    def __init__(self, function_call_results: dict[str, dict[str, Any]] | None = None):
        self._fc_results = function_call_results or {}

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
    ) -> dict[str, Any]:
        tool_name = tool["name"]
        if tool_name in self._fc_results:
            return self._fc_results[tool_name]
        raise ValueError(f"No fake result for tool '{tool_name}'")


class TestAnalyzerWithFunctionCalling:
    @pytest.fixture
    def sample_scrape(self):
        return {
            "url": "https://example.com",
            "html": "<html><body><p>Test content</p></body></html>",
        }

    @pytest.fixture
    def fake_llm(self):
        return FakeLLMClient(
            function_call_results={
                "score_uniqueness": {
                    "score": 0.7,
                    "reasoning": "Content shows original insights",
                },
                "report_swot": {
                    "strengths": ["Good citations", "Clear writing"],
                    "weaknesses": ["Missing structured data"],
                    "opportunities": ["Add statistics"],
                },
                "suggest_queries": {
                    "queries": ["example query 1", "example query 2"],
                },
            }
        )

    @pytest.mark.asyncio
    async def test_analyze_page_uses_function_calling(self, fake_llm, sample_scrape):
        analyzer = GEOAnalyzer(fake_llm)
        result = await analyzer.analyze_page(sample_scrape, "Test content")
        assert isinstance(result, ContentAnalysis)
        assert result.url == "https://example.com"

    @pytest.mark.asyncio
    async def test_uniqueness_from_function_call(self, fake_llm, sample_scrape):
        analyzer = GEOAnalyzer(fake_llm)
        result = await analyzer.analyze_page(sample_scrape, "Test content")
        assert result.geo16.uniqueness == 0.7

    @pytest.mark.asyncio
    async def test_swot_from_function_call(self, fake_llm, sample_scrape):
        analyzer = GEOAnalyzer(fake_llm)
        result = await analyzer.analyze_page(sample_scrape, "Test content")
        assert "Good citations" in result.strengths
        assert "Missing structured data" in result.weaknesses
        assert "Add statistics" in result.opportunities

    @pytest.mark.asyncio
    async def test_queries_from_function_call(self, fake_llm, sample_scrape):
        analyzer = GEOAnalyzer(fake_llm)
        result = await analyzer.analyze_page(sample_scrape, "Test content")
        assert "example query 1" in result.competitor_queries

    @pytest.mark.asyncio
    async def test_uniqueness_fallback_on_error(self, sample_scrape):
        """When uniqueness function call fails, should default to 0.5."""
        llm = FakeLLMClient(function_call_results={
            "report_swot": {
                "strengths": [], "weaknesses": [], "opportunities": [],
            },
            "suggest_queries": {"queries": []},
        })
        analyzer = GEOAnalyzer(llm)
        result = await analyzer.analyze_page(sample_scrape, "Test content")
        assert result.geo16.uniqueness == 0.5

    @pytest.mark.asyncio
    async def test_swot_fallback_on_error(self, sample_scrape):
        """When SWOT function call fails, lists should be empty."""
        llm = FakeLLMClient(function_call_results={
            "score_uniqueness": {"score": 0.5, "reasoning": "N/A"},
            "suggest_queries": {"queries": []},
        })
        analyzer = GEOAnalyzer(llm)
        result = await analyzer.analyze_page(sample_scrape, "Test content")
        assert result.strengths == []
        assert result.weaknesses == []
        assert result.opportunities == []

    @pytest.mark.asyncio
    async def test_queries_fallback_on_error(self, sample_scrape):
        """When queries function call fails, list should be empty."""
        llm = FakeLLMClient(function_call_results={
            "score_uniqueness": {"score": 0.5, "reasoning": "N/A"},
            "report_swot": {
                "strengths": [], "weaknesses": [], "opportunities": [],
            },
        })
        analyzer = GEOAnalyzer(llm)
        result = await analyzer.analyze_page(sample_scrape, "Test content")
        assert result.competitor_queries == []

    @pytest.mark.asyncio
    async def test_analyze_competitors_uses_function_calling(self):
        llm = FakeLLMClient(function_call_results={
            "list_competitors": {
                "competitors": [
                    {"domain": "example.org", "reason": "High authority", "authority_score": 0.9},
                ],
            },
        })
        analyzer = GEOAnalyzer(llm)
        results = await analyzer.analyze_competitors("https://example.com", ["test query"])
        assert len(results) == 1
        assert results[0]["query"] == "test query"
        assert results[0]["competitors"][0]["domain"] == "example.org"

    @pytest.mark.asyncio
    async def test_analyze_competitors_fallback_on_error(self):
        llm = FakeLLMClient(function_call_results={})
        analyzer = GEOAnalyzer(llm)
        results = await analyzer.analyze_competitors("https://example.com", ["test query"])
        assert len(results) == 1
        assert results[0]["competitors"] == []


# ---------------------------------------------------------------------------
# Uniqueness score clamping
# ---------------------------------------------------------------------------


class TestUniquenessClamping:
    @pytest.mark.asyncio
    async def test_uniqueness_clamped_to_0_1(self):
        """Uniqueness score outside 0-1 should be clamped."""
        llm = FakeLLMClient(function_call_results={
            "score_uniqueness": {"score": 1.5, "reasoning": "Too high"},
            "report_swot": {"strengths": [], "weaknesses": [], "opportunities": []},
            "suggest_queries": {"queries": []},
        })
        analyzer = GEOAnalyzer(llm)
        result = await analyzer.analyze_page(
            {"url": "https://example.com", "html": "<html></html>"},
            "Test",
        )
        assert 0.0 <= result.geo16.uniqueness <= 1.0


# ---------------------------------------------------------------------------
# Config value for new model
# ---------------------------------------------------------------------------


class TestFunctionCallingConfig:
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
