# ABOUTME: Report generation module for GEO analysis results.
# ABOUTME: Produces structured GEOReport models and renders them as markdown or rich terminal output.

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlparse

from pydantic import BaseModel, Field
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from geo_optimizer.config import get_config
from geo_optimizer.llm import LLMClient
from geo_optimizer.prompts import load_prompt

logger = logging.getLogger(__name__)


class ContentAnalysis(BaseModel):
    """Analysis results for a single page, consumed by the report generator."""

    url: str
    title: str = ""
    # Scores are normalized 0.0 - 1.0 unless noted otherwise.
    citation_density: float = 0.0
    statistical_evidence: float = 0.0
    structured_data: float = 0.0
    semantic_html: float = 0.0
    metadata_freshness: float = 0.0
    readability: float = 0.0
    expertise_signals: float = 0.0
    multimedia_integration: float = 0.0
    uniqueness: float = 0.0
    # GEO-16 pillar scores keyed by pillar name
    geo16_pillars: dict[str, float] = Field(default_factory=dict)
    # Free-form notes from LLM analysis
    notes: str = ""


class GEOReport(BaseModel):
    """Full GEO report produced after analyzing one or more pages."""

    url: str
    domain: str
    generated_at: str
    executive_summary: str = ""
    ai_visibility_score: float = 0.0
    geo16_score: float = 0.0
    geo16_pillar_count: int = 0
    geo16_details: dict[str, Any] = Field(default_factory=dict)
    content_strategy_scores: dict[str, float] = Field(default_factory=dict)
    strengths: list[str] = Field(default_factory=list)
    weaknesses: list[str] = Field(default_factory=list)
    recommendations: list[dict] = Field(default_factory=list)
    competitor_insights: list[dict] = Field(default_factory=list)
    pages_analyzed: int = 0


# ---------------------------------------------------------------------------
# Research-backed recommendation templates
# ---------------------------------------------------------------------------

_RECOMMENDATION_MAP: list[dict[str, Any]] = [
    {
        "metric": "citation_density",
        "threshold": 0.4,
        "priority": "high",
        "category": "Citations & References",
        "title": "Add authoritative citations",
        "description": (
            "Include inline citations to peer-reviewed studies, official statistics, "
            "and recognized authorities. Pages with strong citation density see "
            "30-40% visibility improvements in generative engine results."
        ),
        "expected_impact": "30-40% visibility improvement",
        "research_basis": "GEO paper (arXiv:2311.09735)",
    },
    {
        "metric": "statistical_evidence",
        "threshold": 0.4,
        "priority": "high",
        "category": "Quantitative Content",
        "title": "Add quantitative statistics",
        "description": (
            "Incorporate concrete numbers, percentages, and data points. "
            "Generative engines strongly favor content backed by quantitative evidence."
        ),
        "expected_impact": "30-40% visibility improvement",
        "research_basis": "GEO paper (arXiv:2311.09735)",
    },
    {
        "metric": "structured_data",
        "threshold": 0.4,
        "priority": "high",
        "category": "Technical SEO",
        "title": "Implement Schema.org markup",
        "description": (
            "Add JSON-LD structured data (Article, FAQPage, HowTo, Organization) "
            "so AI engines can parse entities and relationships directly."
        ),
        "expected_impact": "15-30% visibility improvement",
        "research_basis": "GEO-16 paper (arXiv:2509.10762)",
    },
    {
        "metric": "semantic_html",
        "threshold": 0.4,
        "priority": "medium",
        "category": "Technical SEO",
        "title": "Use semantic HTML5 elements",
        "description": (
            "Replace generic <div> wrappers with <article>, <section>, <nav>, <aside>, "
            "and <header>/<footer> to communicate document structure to crawlers."
        ),
        "expected_impact": "10-20% visibility improvement",
        "research_basis": "GEO-16 paper (arXiv:2509.10762)",
    },
    {
        "metric": "metadata_freshness",
        "threshold": 0.4,
        "priority": "medium",
        "category": "Technical SEO",
        "title": "Optimize meta tags and freshness signals",
        "description": (
            "Ensure accurate <title>, meta description, canonical URLs, and "
            "datePublished/dateModified in structured data so AI engines trust the recency."
        ),
        "expected_impact": "10-20% visibility improvement",
        "research_basis": "GEO-16 paper (arXiv:2509.10762)",
    },
    {
        "metric": "readability",
        "threshold": 0.4,
        "priority": "medium",
        "category": "Content Quality",
        "title": "Improve content fluency and readability",
        "description": (
            "Simplify sentence structure, use transition phrases, and target a "
            "Flesch-Kincaid grade level appropriate for the audience. "
            "Better fluency leads to higher source-level citation rates."
        ),
        "expected_impact": "15-30% visibility improvement",
        "research_basis": "GEO paper (arXiv:2311.09735)",
    },
    {
        "metric": "expertise_signals",
        "threshold": 0.4,
        "priority": "medium",
        "category": "E-E-A-T Signals",
        "title": "Add author attribution and credentials",
        "description": (
            "Display author bios, link to professional profiles, and reference "
            "first-hand experience. AI engines use expertise signals when selecting sources."
        ),
        "expected_impact": "10-20% visibility improvement",
        "research_basis": "GEO-16 paper (arXiv:2509.10762)",
    },
    {
        "metric": "multimedia_integration",
        "threshold": 0.4,
        "priority": "medium",
        "category": "Multimedia",
        "title": "Add images with descriptive captions",
        "description": (
            "Include relevant images, diagrams, or infographics with detailed "
            "alt text and visible captions. Multimodal GEO research shows these "
            "significantly boost AI visibility."
        ),
        "expected_impact": "15-25% visibility improvement",
        "research_basis": "Multimodal GEO paper (arXiv:2511.04080)",
    },
    {
        "metric": "uniqueness",
        "threshold": 0.4,
        "priority": "low",
        "category": "Content Differentiation",
        "title": "Differentiate content with unique insights",
        "description": (
            "Add original analysis, proprietary data, or first-hand perspectives "
            "that cannot be found on competing pages. Unique content is more likely "
            "to be cited by generative engines."
        ),
        "expected_impact": "10-20% visibility improvement",
        "research_basis": "AutoGEO paper (arXiv:2510.11438)",
    },
]


class ReportGenerator:
    """Generates a GEOReport from a list of per-page ContentAnalysis results."""

    def __init__(self, llm: LLMClient) -> None:
        self._llm = llm

    @staticmethod
    def score_category(score: float) -> str:
        """Categorize a 0-1 score as 'good', 'ok', or 'bad'."""
        thresholds = get_config().report.score_thresholds
        if score >= thresholds.good:
            return "good"
        if score >= thresholds.ok:
            return "ok"
        return "bad"

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def generate(self, analyses: list[ContentAnalysis]) -> GEOReport:
        """Aggregate page analyses into a single GEOReport.

        Args:
            analyses: Per-page analysis results.

        Returns:
            A fully populated GEOReport.
        """
        if not analyses:
            raise ValueError("At least one ContentAnalysis is required to generate a report.")

        url = analyses[0].url
        domain = urlparse(url).netloc

        content_scores = self._aggregate_content_scores(analyses)
        geo16_details = self._aggregate_geo16(analyses)
        geo16_score = self._mean(list(geo16_details.values())) if geo16_details else 0.0
        ai_visibility = self._compute_visibility_score(content_scores, geo16_score)

        strengths = self._identify_strengths(content_scores)
        weaknesses = self._identify_weaknesses(content_scores)
        recommendations = self._build_recommendations(content_scores)

        executive_summary = await self._generate_executive_summary(
            domain=domain,
            ai_visibility=ai_visibility,
            strengths=strengths,
            weaknesses=weaknesses,
            pages_analyzed=len(analyses),
        )

        return GEOReport(
            url=url,
            domain=domain,
            generated_at=datetime.now(timezone.utc).isoformat(),
            executive_summary=executive_summary,
            ai_visibility_score=round(ai_visibility, 1),
            geo16_score=round(geo16_score, 3),
            geo16_pillar_count=len(geo16_details),
            geo16_details=geo16_details,
            content_strategy_scores=content_scores,
            strengths=strengths,
            weaknesses=weaknesses,
            recommendations=recommendations,
            pages_analyzed=len(analyses),
        )

    # ------------------------------------------------------------------
    # Markdown output
    # ------------------------------------------------------------------

    @staticmethod
    def to_markdown(report: GEOReport) -> str:
        """Render *report* as a rich Markdown document."""
        lines: list[str] = []
        _a = lines.append

        _a(f"# GEO Analysis Report: {report.domain}")
        _a("")
        _a(f"**URL:** {report.url}  ")
        _a(f"**Generated:** {report.generated_at}  ")
        _a(f"**Pages Analyzed:** {report.pages_analyzed}")
        _a("")

        # Executive Summary
        _a("## Executive Summary")
        _a("")
        _a(report.executive_summary)
        _a("")

        # AI Visibility Score
        vis = report.ai_visibility_score
        indicator = _score_emoji(vis / 100)
        _a("## AI Visibility Score")
        _a("")
        _a(f"**{vis:.1f} / 100** {indicator}")
        _a("")

        # GEO-16 Scorecard
        if report.geo16_details:
            _a("## GEO-16 Scorecard")
            _a("")
            _a(f"**Composite Score:** {report.geo16_score:.3f}  ")
            _a(f"**Pillars Evaluated:** {report.geo16_pillar_count}")
            _a("")
            _a("| Pillar | Score |")
            _a("|--------|-------|")
            for pillar, score in sorted(report.geo16_details.items()):
                _a(f"| {pillar} | {score:.2f} |")
            _a("")

        # Content Strategy Analysis
        if report.content_strategy_scores:
            _a("## Content Strategy Analysis")
            _a("")
            _a("| Metric | Score |")
            _a("|--------|-------|")
            for metric, score in sorted(report.content_strategy_scores.items()):
                label = metric.replace("_", " ").title()
                _a(f"| {label} | {score:.2f} |")
            _a("")

        # Strengths & Weaknesses
        _a("## Strengths")
        _a("")
        for s in report.strengths:
            _a(f"- {s}")
        _a("")

        _a("## Weaknesses")
        _a("")
        for w in report.weaknesses:
            _a(f"- {w}")
        _a("")

        # Recommendations grouped by priority
        _a("## Recommendations")
        _a("")
        for priority in ("high", "medium", "low"):
            group = [r for r in report.recommendations if r.get("priority") == priority]
            if not group:
                continue
            _a(f"### {priority.upper()} Priority")
            _a("")
            for rec in group:
                _a(f"#### {rec['title']}")
                _a("")
                _a(f"**Category:** {rec.get('category', 'General')}  ")
                _a(f"**Expected Impact:** {rec.get('expected_impact', 'N/A')}  ")
                _a(f"**Research Basis:** {rec.get('research_basis', 'N/A')}")
                _a("")
                _a(rec.get("description", ""))
                _a("")

        # Competitor Insights
        if report.competitor_insights:
            _a("## Competitor Insights")
            _a("")
            for insight in report.competitor_insights:
                _a(f"- **{insight.get('competitor', 'Unknown')}:** {insight.get('note', '')}")
            _a("")

        # Methodology
        _a("## Methodology")
        _a("")
        _a(
            "This report is generated using research-backed GEO techniques from "
            "the following academic papers:"
        )
        _a("")
        _a(
            "1. **GEO: Generative Engine Optimization** (arXiv:2311.09735) -- "
            "foundational strategies such as citation addition, statistics, "
            "and fluency optimization."
        )
        _a(
            "2. **GEO-16 Framework** (arXiv:2509.10762) -- 16-pillar technical "
            "scoring covering structured data, semantic HTML, metadata freshness, "
            "and expertise signals."
        )
        _a(
            "3. **Multimodal GEO** (arXiv:2511.04080) -- impact of images, "
            "captions, and multimedia on AI engine visibility."
        )
        _a(
            "4. **AutoGEO** (arXiv:2510.11438) -- automated optimization with "
            "emphasis on content uniqueness and differentiation."
        )
        _a("")

        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Terminal output
    # ------------------------------------------------------------------

    @staticmethod
    def to_terminal(report: GEOReport) -> None:
        """Print *report* to the terminal using rich formatting."""
        console = Console()

        # Header
        console.print()
        console.print(
            Panel(
                f"[bold]GEO Analysis Report[/bold]\n"
                f"[dim]{report.url}[/dim]\n"
                f"Generated: {report.generated_at}  |  Pages analyzed: {report.pages_analyzed}",
                title=f"[bold cyan]{report.domain}[/bold cyan]",
                border_style="cyan",
            )
        )

        # Executive Summary
        console.print(
            Panel(report.executive_summary, title="Executive Summary", border_style="blue")
        )

        # AI Visibility Score
        vis = report.ai_visibility_score
        color = _score_color(vis / 100)
        console.print(
            Panel(
                f"[bold {color}]{vis:.1f}[/bold {color}] / 100",
                title="AI Visibility Score",
                border_style=color,
            )
        )

        # GEO-16 table
        if report.geo16_details:
            table = Table(title="GEO-16 Scorecard", show_lines=True)
            table.add_column("Pillar", style="bold")
            table.add_column("Score", justify="right")
            for pillar, score in sorted(report.geo16_details.items()):
                c = _score_color(score)
                table.add_row(pillar, f"[{c}]{score:.2f}[/{c}]")
            console.print(table)

        # Content strategy table
        if report.content_strategy_scores:
            table = Table(title="Content Strategy Scores", show_lines=True)
            table.add_column("Metric", style="bold")
            table.add_column("Score", justify="right")
            for metric, score in sorted(report.content_strategy_scores.items()):
                label = metric.replace("_", " ").title()
                c = _score_color(score)
                table.add_row(label, f"[{c}]{score:.2f}[/{c}]")
            console.print(table)

        # Strengths & Weaknesses
        if report.strengths:
            strength_text = Text()
            for s in report.strengths:
                strength_text.append(f"  + {s}\n", style="green")
            console.print(Panel(strength_text, title="Strengths", border_style="green"))

        if report.weaknesses:
            weak_text = Text()
            for w in report.weaknesses:
                weak_text.append(f"  - {w}\n", style="red")
            console.print(Panel(weak_text, title="Weaknesses", border_style="red"))

        # Recommendations
        for priority in ("high", "medium", "low"):
            group = [r for r in report.recommendations if r.get("priority") == priority]
            if not group:
                continue
            border = {"high": "red", "medium": "yellow", "low": "blue"}[priority]
            rec_lines: list[str] = []
            for rec in group:
                rec_lines.append(
                    f"[bold]{rec['title']}[/bold]  ({rec.get('category', '')})\n"
                    f"  Impact: {rec.get('expected_impact', 'N/A')}\n"
                    f"  Basis:  {rec.get('research_basis', 'N/A')}\n"
                    f"  {rec.get('description', '')}\n"
                )
            console.print(
                Panel(
                    "\n".join(rec_lines),
                    title=f"{priority.upper()} Priority Recommendations",
                    border_style=border,
                )
            )

        # Competitor insights
        if report.competitor_insights:
            ci_lines: list[str] = []
            for insight in report.competitor_insights:
                ci_lines.append(
                    f"[bold]{insight.get('competitor', 'Unknown')}[/bold]: "
                    f"{insight.get('note', '')}"
                )
            console.print(
                Panel("\n".join(ci_lines), title="Competitor Insights", border_style="magenta")
            )

        console.print()

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _aggregate_content_scores(analyses: list[ContentAnalysis]) -> dict[str, float]:
        """Average the per-page content strategy metrics."""
        metrics = [
            "citation_density",
            "statistical_evidence",
            "structured_data",
            "semantic_html",
            "metadata_freshness",
            "readability",
            "expertise_signals",
            "multimedia_integration",
            "uniqueness",
        ]
        totals: dict[str, float] = {m: 0.0 for m in metrics}
        for a in analyses:
            for m in metrics:
                totals[m] += getattr(a, m, 0.0)
        count = len(analyses)
        return {m: round(totals[m] / count, 3) for m in metrics}

    @staticmethod
    def _aggregate_geo16(analyses: list[ContentAnalysis]) -> dict[str, float]:
        """Average GEO-16 pillar scores across pages."""
        all_keys: set[str] = set()
        for a in analyses:
            all_keys.update(a.geo16_pillars.keys())
        if not all_keys:
            return {}
        result: dict[str, float] = {}
        for key in sorted(all_keys):
            values = [a.geo16_pillars.get(key, 0.0) for a in analyses]
            result[key] = round(sum(values) / len(values), 3)
        return result

    @staticmethod
    def _mean(values: list[float]) -> float:
        if not values:
            return 0.0
        return sum(values) / len(values)

    @staticmethod
    def _compute_visibility_score(
        content_scores: dict[str, float], geo16_score: float
    ) -> float:
        """Derive a 0-100 AI visibility score from content metrics and GEO-16 composite."""
        weights = get_config().report.visibility_weights
        content_avg = ReportGenerator._mean(list(content_scores.values()))
        raw = content_avg * weights.content + geo16_score * weights.geo16
        return round(min(100.0, max(0.0, raw * 100)), 1)

    @staticmethod
    def _identify_strengths(scores: dict[str, float]) -> list[str]:
        threshold = get_config().report.score_thresholds.good
        strengths: list[str] = []
        for metric, score in scores.items():
            if score >= threshold:
                label = metric.replace("_", " ").title()
                strengths.append(f"{label} is strong ({score:.2f})")
        return strengths

    @staticmethod
    def _identify_weaknesses(scores: dict[str, float]) -> list[str]:
        threshold = get_config().report.score_thresholds.ok
        weaknesses: list[str] = []
        for metric, score in scores.items():
            if score < threshold:
                label = metric.replace("_", " ").title()
                weaknesses.append(f"{label} needs improvement ({score:.2f})")
        return weaknesses

    @staticmethod
    def _build_recommendations(scores: dict[str, float]) -> list[dict]:
        """Match low-scoring metrics to research-backed recommendations."""
        trigger = get_config().report.recommendation_trigger
        recs: list[dict] = []
        for template in _RECOMMENDATION_MAP:
            metric = template["metric"]
            current_score = scores.get(metric, 0.0)
            if current_score < trigger:
                recs.append(
                    {
                        "priority": template["priority"],
                        "category": template["category"],
                        "title": template["title"],
                        "description": template["description"],
                        "expected_impact": template["expected_impact"],
                        "research_basis": template["research_basis"],
                    }
                )
        return recs

    async def _generate_executive_summary(
        self,
        *,
        domain: str,
        ai_visibility: float,
        strengths: list[str],
        weaknesses: list[str],
        pages_analyzed: int,
    ) -> str:
        """Ask the LLM to write an executive summary using gpt-5.4 with reasoning.

        Uses the Responses API with high reasoning effort for a thorough,
        research-backed executive summary.
        """
        strengths_str = ", ".join(strengths) if strengths else "None identified"
        weaknesses_str = ", ".join(weaknesses) if weaknesses else "None identified"
        prompt = load_prompt(
            "executive_summary.j2",
            domain=domain,
            ai_visibility=f"{ai_visibility:.1f}",
            pages_analyzed=pages_analyzed,
            strengths=strengths_str,
            weaknesses=weaknesses_str,
        )
        instructions = load_prompt("executive_summary_system.j2")
        try:
            # Use the Responses API with reasoning (effort from config)
            return await self._llm.think(
                prompt,
                instructions=instructions,
            )
        except Exception:
            # Fall back to chat completions if Responses API fails
            logger.warning("Responses API failed for executive summary, falling back to chat")
            try:
                messages = [
                    {"role": "system", "content": instructions},
                    {"role": "user", "content": prompt},
                ]
                return await self._llm.chat(messages, temperature=0.4, max_tokens=512)
            except Exception:
                logger.exception("Failed to generate executive summary via LLM")
                return (
                    f"Analysis of {domain} across {pages_analyzed} page(s) yielded an "
                    f"AI Visibility Score of {ai_visibility:.1f}/100."
                )


# ---------------------------------------------------------------------------
# Module-level helpers
# ---------------------------------------------------------------------------


def _score_color(score: float) -> str:
    """Return a rich color name based on a 0-1 score."""
    thresholds = get_config().report.score_thresholds
    if score >= thresholds.good:
        return "green"
    if score >= thresholds.ok:
        return "yellow"
    return "red"


def _score_emoji(score: float) -> str:
    """Return a text indicator for markdown output based on a 0-1 score."""
    thresholds = get_config().report.score_thresholds
    if score >= thresholds.good:
        return "(Good)"
    if score >= thresholds.ok:
        return "(Moderate)"
    return "(Needs Work)"
