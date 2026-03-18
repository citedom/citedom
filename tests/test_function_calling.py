# ABOUTME: Unit tests for function calling tool schemas and analyzer integration.
# ABOUTME: Validates tool schema structure, strict mode compliance, and analyzer method wiring.

import json
from typing import Any

import pytest

from geo_optimizer.analyzer import (
    COMPETITOR_TOOL,
    QUERIES_TOOL,
    SWOT_TOOL,
    ContentAnalysis,
    GEOAnalyzer,
    _build_strategy_tool,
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


class TestStrategyToolSchema:
    def test_builds_with_all_strategies(self):
        strategies = get_config().analysis.geo_strategies
        tool = _build_strategy_tool(strategies)
        assert tool["type"] == "function"
        assert tool["name"] == "score_strategies"
        assert tool["strict"] is True

    def test_all_strategies_in_properties(self):
        strategies = get_config().analysis.geo_strategies
        tool = _build_strategy_tool(strategies)
        props = tool["parameters"]["properties"]
        assert set(props.keys()) == set(strategies)

    def test_all_strategies_required(self):
        strategies = get_config().analysis.geo_strategies
        tool = _build_strategy_tool(strategies)
        assert set(tool["parameters"]["required"]) == set(strategies)

    def test_no_additional_properties(self):
        strategies = get_config().analysis.geo_strategies
        tool = _build_strategy_tool(strategies)
        assert tool["parameters"]["additionalProperties"] is False

    def test_each_property_is_number(self):
        strategies = get_config().analysis.geo_strategies
        tool = _build_strategy_tool(strategies)
        for prop in tool["parameters"]["properties"].values():
            assert prop["type"] == "number"

    def test_builds_with_custom_strategies(self):
        tool = _build_strategy_tool(["foo", "bar"])
        assert set(tool["parameters"]["properties"].keys()) == {"foo", "bar"}
        assert set(tool["parameters"]["required"]) == {"foo", "bar"}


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
                "score_strategies": {
                    "citing_sources": 0.8,
                    "statistical_evidence": 0.6,
                    "quotations": 0.3,
                    "fluency": 0.9,
                    "technical_terminology": 0.7,
                    "authoritative_tone": 0.5,
                    "simple_language": 0.8,
                    "unique_vocabulary": 0.4,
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
    async def test_strategy_scores_from_function_call(self, fake_llm, sample_scrape):
        analyzer = GEOAnalyzer(fake_llm)
        result = await analyzer.analyze_page(sample_scrape, "Test content")
        assert result.content_strategies["citing_sources"] == 0.8
        assert result.content_strategies["fluency"] == 0.9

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
    async def test_strategy_fallback_on_error(self, sample_scrape):
        """When function calling fails, strategies should default to 0.0."""
        llm = FakeLLMClient(function_call_results={
            "report_swot": {
                "strengths": [], "weaknesses": [], "opportunities": [],
            },
            "suggest_queries": {"queries": []},
        })
        analyzer = GEOAnalyzer(llm)
        result = await analyzer.analyze_page(sample_scrape, "Test content")
        strategies = get_config().analysis.geo_strategies
        for strategy in strategies:
            assert result.content_strategies[strategy] == 0.0

    @pytest.mark.asyncio
    async def test_swot_fallback_on_error(self, sample_scrape):
        """When SWOT function call fails, lists should be empty."""
        llm = FakeLLMClient(function_call_results={
            "score_strategies": {s: 0.5 for s in get_config().analysis.geo_strategies},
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
            "score_strategies": {s: 0.5 for s in get_config().analysis.geo_strategies},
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
# Strategy scores clamping
# ---------------------------------------------------------------------------


class TestStrategyClamping:
    @pytest.mark.asyncio
    async def test_scores_clamped_to_0_1(self):
        """Scores outside 0-1 should be clamped."""
        strategies = get_config().analysis.geo_strategies
        llm = FakeLLMClient(function_call_results={
            "score_strategies": {s: 1.5 for s in strategies},
            "report_swot": {"strengths": [], "weaknesses": [], "opportunities": []},
            "suggest_queries": {"queries": []},
        })
        analyzer = GEOAnalyzer(llm)
        result = await analyzer.analyze_page(
            {"url": "https://example.com", "html": "<html></html>"},
            "Test",
        )
        for score in result.content_strategies.values():
            assert 0.0 <= score <= 1.0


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
