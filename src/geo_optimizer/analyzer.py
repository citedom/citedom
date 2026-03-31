# ABOUTME: Core GEO analysis engine that combines heuristic pillar scoring with LLM evaluation.
# ABOUTME: Produces a full ContentAnalysis including strategies, strengths, weaknesses, and opportunities.
from __future__ import annotations

import json
import logging
from typing import Any, Protocol
from urllib.parse import urlparse

from bs4 import BeautifulSoup
from pydantic import BaseModel, Field

from geo_optimizer.config import get_config
from geo_optimizer.domain_classifier import get_classifier
from geo_optimizer.metrics import GEO16Score, evaluate_geo16
from geo_optimizer.prompts import load_prompt
from geo_optimizer.scraper import _extract_title

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# GEO content strategies and their research-backed impact ranges.
# Citations, statistics, and quotes: 30-40% improvement.
# Fluency optimization: 15-30% improvement.
# Keyword stuffing does NOT help — traditional SEO fails for GEO.
# Target: GEO-16 overall_score >= 0.70, pillar_count >= 12.
# Lower-ranked sites benefit most from optimization.
# ---------------------------------------------------------------------------


class LLMClientProtocol(Protocol):
    """Protocol that any LLM wrapper must satisfy."""

    async def chat(self, messages: list[dict], temperature: float = ..., max_tokens: int = ...) -> str: ...

    async def function_call(
        self,
        *,
        instructions: str,
        prompt: str,
        tool: dict[str, Any],
        model: str | None = ...,
        reasoning_effort: str | None = ...,
    ) -> dict[str, Any]: ...


class ContentAnalysis(BaseModel):
    """Full GEO analysis result for a single page."""

    url: str
    domain: str
    page_title: str = Field(
        default="",
        description="HTML document title from the analyzed page.",
    )
    geo16: GEO16Score
    strengths: list[str] = Field(default_factory=list)
    weaknesses: list[str] = Field(default_factory=list)
    opportunities: list[str] = Field(default_factory=list)
    ai_visibility_score: float = Field(
        default=0.0,
        ge=0.0,
        le=100.0,
        description="Composite AI visibility score on a 0-100 scale.",
    )
    competitor_queries: list[str] = Field(
        default_factory=list,
        description="Queries this page is likely to surface for in generative search.",
    )


# ---------------------------------------------------------------------------
# Function calling tool schemas (strict mode)
# ---------------------------------------------------------------------------


SWOT_TOOL: dict[str, Any] = {
    "type": "function",
    "name": "report_swot",
    "description": (
        "Report strengths, weaknesses, and opportunities for a web page's "
        "AI search visibility based on GEO-16 pillar scores and content analysis."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "strengths": {
                "type": "array",
                "items": {"type": "string"},
                "description": "3-5 specific strengths for AI search visibility.",
            },
            "weaknesses": {
                "type": "array",
                "items": {"type": "string"},
                "description": "3-5 specific weaknesses hurting AI search visibility.",
            },
            "opportunities": {
                "type": "array",
                "items": {"type": "string"},
                "description": "3-5 actionable optimization opportunities.",
            },
        },
        "required": ["strengths", "weaknesses", "opportunities"],
        "additionalProperties": False,
    },
    "strict": True,
}

QUERIES_TOOL: dict[str, Any] = {
    "type": "function",
    "name": "suggest_queries",
    "description": (
        "Suggest 5-10 search queries that an AI-powered search engine "
        "(e.g., Google AI Overviews, Perplexity, Bing Chat) would most likely "
        "cite this page for."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "queries": {
                "type": "array",
                "items": {"type": "string"},
                "description": "List of search query strings.",
            },
        },
        "required": ["queries"],
        "additionalProperties": False,
    },
    "strict": True,
}

UNIQUENESS_TOOL: dict[str, Any] = {
    "type": "function",
    "name": "score_uniqueness",
    "description": (
        "Score the originality and uniqueness of web page content on a scale of 0.0 to 1.0. "
        "Consider whether content is generic/templated vs containing unique insights."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "score": {
                "type": "number",
                "description": "Uniqueness score between 0.0 (generic) and 1.0 (highly original).",
            },
            "reasoning": {
                "type": "string",
                "description": "Brief explanation of the uniqueness score.",
            },
        },
        "required": ["score", "reasoning"],
        "additionalProperties": False,
    },
    "strict": True,
}

COMPETITOR_TOOL: dict[str, Any] = {
    "type": "function",
    "name": "list_competitors",
    "description": (
        "List the top 5 websites most likely to be cited by an AI search engine "
        "for a given query, with domain, reason, and authority score."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "competitors": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "domain": {
                            "type": "string",
                            "description": "The competitor's domain name.",
                        },
                        "reason": {
                            "type": "string",
                            "description": "Why this competitor would be cited.",
                        },
                        "authority_score": {
                            "type": "number",
                            "description": "Estimated authority score between 0.0 and 1.0.",
                        },
                    },
                    "required": ["domain", "reason", "authority_score"],
                    "additionalProperties": False,
                },
                "description": "Top competing pages for this query.",
            },
        },
        "required": ["competitors"],
        "additionalProperties": False,
    },
    "strict": True,
}


# ---------------------------------------------------------------------------
# Analyzer
# ---------------------------------------------------------------------------


class GEOAnalyzer:
    """Orchestrates GEO analysis by combining heuristic pillar scoring with LLM evaluation."""

    def __init__(self, llm: LLMClientProtocol) -> None:
        self._llm = llm

    async def analyze_page(
        self,
        scrape_result: dict[str, Any],
        markdown_content: str,
    ) -> ContentAnalysis:
        """Run a full GEO analysis on a scraped page.

        Args:
            scrape_result: Dict with at least ``url`` and ``html`` keys from the scraper.
            markdown_content: Extracted markdown/text representation of the page.

        Returns:
            A fully-populated ContentAnalysis.
        """
        url: str = scrape_result["url"]
        html: str = scrape_result.get("html", "")
        domain = urlparse(url).netloc

        page_title = ""
        if html.strip():
            soup = BeautifulSoup(html, "html.parser")
            page_title = _extract_title(soup)

        # Initialize domain classifier with LLM for smart citation detection
        get_classifier(self._llm)

        # Step 1: Heuristic GEO-16 evaluation
        geo16 = evaluate_geo16(html, markdown_content, url)

        # Step 2: LLM-based uniqueness evaluation (function calling)
        uniqueness = await self._evaluate_uniqueness(url, markdown_content, geo16)

        geo16.uniqueness = uniqueness.get("score", 0.0)

        # Step 3: LLM-based strengths / weaknesses / opportunities (function calling)
        swot = await self._evaluate_swot(url, markdown_content, geo16)

        # Step 4: LLM-based query suggestions (function calling)
        competitor_queries = await self._suggest_queries(url, markdown_content)

        # Step 5: Compute AI visibility score from GEO-16 only (0-100)
        ai_visibility_score = _compute_visibility_score(geo16)

        return ContentAnalysis(
            url=url,
            domain=domain,
            page_title=page_title,
            geo16=geo16,
            strengths=swot.get("strengths", []),
            weaknesses=swot.get("weaknesses", []),
            opportunities=swot.get("opportunities", []),
            ai_visibility_score=ai_visibility_score,
            competitor_queries=competitor_queries,
        )

    async def analyze_competitors(
        self,
        url: str,
        queries: list[str],
    ) -> list[dict[str, Any]]:
        """Identify top competing pages for a set of queries.

        For each query, uses function calling to get structured competitor data.

        Args:
            url: The page being optimized.
            queries: Queries the page targets.

        Returns:
            List of competitor analysis dicts, one per query.
        """
        task_cfg = get_config().llm.competitor_analysis
        results: list[dict[str, Any]] = []
        for query in queries:
            system = load_prompt("competitor_system.j2")
            prompt = load_prompt("competitor_eval.j2", query=query, url=url)
            try:
                result = await self._llm.function_call(
                    instructions=system,
                    prompt=prompt,
                    tool=COMPETITOR_TOOL,
                    model=task_cfg.model,
                    reasoning_effort=task_cfg.reasoning_effort,
                )
                competitors = result.get("competitors", [])
            except Exception:
                logger.warning("Failed to get competitor data for query: %s", query)
                competitors = []

            results.append(
                {
                    "query": query,
                    "competitors": competitors,
                }
            )
        return results

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------


    async def _evaluate_swot(
        self, url: str, content: str, geo16: GEO16Score
    ) -> dict[str, list[str]]:
        """Get strengths, weaknesses, and opportunities via function calling."""
        cfg = get_config().analysis
        task_cfg = get_config().llm.swot_analysis
        geo16_json = geo16.model_dump_json(indent=2)
        system = load_prompt("swot_system.j2")
        prompt = load_prompt(
            "swot_eval.j2",
            geo16_json=geo16_json,
            url=url,
            content_preview=_truncate(content, cfg.content_truncation_preview),
        )
        try:
            result = await self._llm.function_call(
                instructions=system,
                prompt=prompt,
                tool=SWOT_TOOL,
                model=task_cfg.model,
                reasoning_effort=task_cfg.reasoning_effort,
            )
            return {
                "strengths": list(result.get("strengths", [])),
                "weaknesses": list(result.get("weaknesses", [])),
                "opportunities": list(result.get("opportunities", [])),
            }
        except Exception:
            logger.warning("Failed to get SWOT analysis via function calling.")
            return {"strengths": [], "weaknesses": [], "opportunities": []}

    async def _evaluate_uniqueness(
        self, url: str, content: str, geo16: GEO16Score
    ) -> dict[str, float]:
        """Evaluate content uniqueness via LLM function calling.

        Returns:
            A dict with 'score' (0.0-1.0) and 'reasoning' (explanation).
        """
        cfg = get_config().analysis
        task_cfg = get_config().llm.strategy_scoring

        system = load_prompt("uniqueness_system.j2")

        # Build summary of strong pillars for context
        strong_pillars = {
            k: v for k, v in geo16.model_dump().items()
            if isinstance(v, (int, float)) and v >= 0.5
            and k not in ("overall_score", "pillar_count")
        }

        prompt = load_prompt(
            "uniqueness_eval.j2",
            url=url,
            content=_truncate(content, cfg.content_truncation_preview),
            geo16_summary=json.dumps(strong_pillars),
        )

        uniqueness_tool: dict[str, Any] = {
            "type": "function",
            "name": "score_uniqueness",
            "description": (
                "Score the originality and uniqueness of web page content on a scale of 0.0 (generic/templated) "
                "to 1.0 (highly original/proprietary insights)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                "score": {
                    "type": "number",
                    "description": "Uniqueness score between 0.0 (generic) and 1.0 (highly original/proprietary).",
                },
                "reasoning": {
                    "type": "string",
                    "description": "Brief explanation of the uniqueness score.",
                },
            },
            "required": ["score", "reasoning"],
            "additionalProperties": False,
            },
            "strict": True,
        }

        try:
            result = await self._llm.function_call(
                instructions=system,
                prompt=prompt,
                tool=uniqueness_tool,
                model=task_cfg.model,
                reasoning_effort=task_cfg.reasoning_effort,
            )
            return {
                "score": min(max(float(result.get("score", 0.5)), 0.0), 1.0),
                "reasoning": result.get("reasoning", "Could not assess"),
            }
        except Exception:
            logger.warning("Failed to evaluate uniqueness via function calling.")
            return {"score": 0.5, "reasoning": "Evaluation failed"}

    async def _suggest_queries(self, url: str, content: str) -> list[str]:
        """Suggest queries the page would surface for via function calling."""
        cfg = get_config().analysis
        task_cfg = get_config().llm.query_suggestions
        system = load_prompt("queries_system.j2")
        prompt = load_prompt(
            "queries_eval.j2",
            url=url,
            content_preview=_truncate(content, cfg.content_truncation_preview),
        )
        try:
            result = await self._llm.function_call(
                instructions=system,
                prompt=prompt,
                tool=QUERIES_TOOL,
                model=task_cfg.model,
                reasoning_effort=task_cfg.reasoning_effort,
            )
            queries = result.get("queries", [])
            return [str(q) for q in queries[:cfg.query_limit]]
        except Exception:
            logger.warning("Failed to get query suggestions via function calling.")
            return []


# ---------------------------------------------------------------------------
# Utility functions
# ---------------------------------------------------------------------------


def _compute_visibility_score(geo16: GEO16Score) -> float:
    """Convert GEO-16 overall score to a 0-100 visibility score.

    The visibility score is simply the GEO-16 overall_score scaled to 0-100.
    This ensures consistency between the pillar scores and the final score.
    """
    return round(geo16.overall_score * 100.0, 1)


def _truncate(text: str, max_chars: int) -> str:
    """Truncate text to max_chars, appending an ellipsis if trimmed."""
    if len(text) <= max_chars:
        return text
    return text[:max_chars] + "..."
