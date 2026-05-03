# ABOUTME: Core GEO analysis engine for heuristic GEO scoring.
# ABOUTME: Produces deterministic page analysis results suitable for OSS CLI and SDK use.
from __future__ import annotations

import logging
from typing import Any, Protocol
from urllib.parse import urlparse

from bs4 import BeautifulSoup
from pydantic import BaseModel, Field

from citedom.agent_readiness import AgentReadinessScore
from citedom.domain_classifier import get_classifier
from citedom.metrics import GEO16Score, evaluate_geo16
from citedom.scraper import _extract_title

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
    agent_readiness: AgentReadinessScore | None = Field(
        default=None,
        description="Agent readiness evaluation (site-level, populated for first page only).",
    )


# ---------------------------------------------------------------------------
# Analyzer
# ---------------------------------------------------------------------------


class GEOAnalyzer:
    """Orchestrates deterministic GEO analysis for a scraped page."""

    def __init__(self, llm: LLMClientProtocol | None = None) -> None:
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

        # Initialize domain classifier. Heuristic mode must not require an LLM.
        get_classifier(self._llm) if self._llm else get_classifier()

        # Step 1: Heuristic GEO-16 evaluation
        geo16 = evaluate_geo16(html, markdown_content, url)

        swot = _heuristic_swot(geo16)
        competitor_queries = []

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
    ) -> list[dict[str, str | list[str]]]:
        """Placeholder hook retained for compatibility with future commercial workflows."""
        return [{"query": query, "competitors": []} for query in queries]


# ---------------------------------------------------------------------------
# Utility functions
# ---------------------------------------------------------------------------


def _compute_visibility_score(geo16: GEO16Score) -> float:
    """Convert GEO-16 overall score to a 0-100 visibility score.

    The visibility score is simply the GEO-16 overall_score scaled to 0-100.
    This ensures consistency between the pillar scores and the final score.
    """
    return round(geo16.overall_score * 100.0, 1)


def _heuristic_swot(geo16: GEO16Score) -> dict[str, list[str]]:
    """Produce deterministic strengths/weaknesses from GEO-16 scores."""
    values = {
        key: value
        for key, value in geo16.model_dump().items()
        if key not in {"overall_score", "pillar_count"} and isinstance(value, (bool, int, float))
    }
    normalized = {
        key: (1.0 if value is True else 0.0 if value is False else float(value))
        for key, value in values.items()
    }
    strengths = [
        f"Strong {name.replace('_', ' ')} signal"
        for name, score in sorted(normalized.items())
        if score >= 0.7
    ]
    weaknesses = [
        f"Improve {name.replace('_', ' ')}"
        for name, score in sorted(normalized.items())
        if score < 0.4
    ]
    opportunities = weaknesses[:5]
    return {
        "strengths": strengths[:5],
        "weaknesses": weaknesses[:5],
        "opportunities": opportunities,
    }

