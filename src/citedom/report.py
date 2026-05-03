# ABOUTME: Report generation module for GEO analysis results.
# ABOUTME: Produces structured GEOReport models and renders them as markdown or rich terminal output.

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any
from urllib.parse import urlparse

from pydantic import BaseModel, Field
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from citedom.analyzer import ContentAnalysis
from citedom.config import get_config
from citedom.prompts import load_prompt

if TYPE_CHECKING:
    from citedom.llm import LLMClient

logger = logging.getLogger(__name__)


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
    strengths: list[str] = Field(default_factory=list)
    weaknesses: list[str] = Field(default_factory=list)
    recommendations: list[dict] = Field(default_factory=list)
    competitor_insights: list[dict] = Field(default_factory=list)
    pages_analyzed: int = 0
    site_type: str = "unknown"
    site_type_recommendations: list[str] = Field(default_factory=list)
    agent_readiness_score: float = Field(default=0.0, ge=0.0, le=1.0)
    agent_readiness_details: dict[str, Any] = Field(default_factory=dict)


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
        "research_link": "https://arxiv.org/abs/2311.09735",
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
        "research_link": "https://arxiv.org/abs/2311.09735",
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
        "research_link": "https://arxiv.org/abs/2509.10762",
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
        "research_link": "https://arxiv.org/abs/2509.10762",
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
        "research_link": "https://arxiv.org/abs/2509.10762",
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
        "research_link": "https://arxiv.org/abs/2311.09735",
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
        "research_link": "https://arxiv.org/abs/2509.10762",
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
        "research_link": "https://arxiv.org/abs/2511.04080",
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
        "research_link": "https://arxiv.org/abs/2510.11438",
    },
]


def _serialize_agent_readiness(ar: Any) -> dict[str, Any]:
    """Serialize an AgentReadinessScore into a report-friendly dict."""
    dimensions: dict[str, Any] = {}
    for dim_name in ("discoverability", "content", "bot_access", "api_auth_mcp"):
        dim_checks = [c for c in ar.checks if c.dimension == dim_name]
        score_attr = f"{dim_name}_score"
        dimensions[dim_name] = {
            "score": getattr(ar, score_attr, 0.0),
            "checks": [
                {"name": c.name, "status": c.status, "detail": c.detail}
                for c in dim_checks
            ],
        }

    commerce = [
        {"name": c.name, "status": c.status, "detail": c.detail}
        for c in ar.commerce_checks
    ]

    return {
        "overall_score": ar.overall_score,
        "checks_passed": ar.checks_passed,
        "checks_total": ar.checks_total,
        "dimensions": dimensions,
        "commerce": commerce,
    }


class ReportGenerator:
    """Generates a GEOReport from a list of per-page ContentAnalysis results."""

    def __init__(self, llm: "LLMClient | None" = None) -> None:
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
            analyses: Per-page analysis results from GEOAnalyzer.

        Returns:
            A fully populated GEOReport.
        """
        if not analyses:
            raise ValueError("At least one ContentAnalysis is required to generate a report.")

        url = analyses[0].url
        domain = urlparse(url).netloc

        # Aggregate GEO-16 scores across pages
        geo16_details = self._aggregate_geo16(analyses)
        geo16_score = self._mean([a.geo16.overall_score for a in analyses])

        # Use average AI visibility score from analyses
        ai_visibility = self._mean([a.ai_visibility_score for a in analyses])

        # Identify strengths/weaknesses from GEO-16 pillars
        strengths = self._identify_strengths(geo16_details)
        weaknesses = self._identify_weaknesses(geo16_details)
        recommendations = self._build_recommendations(geo16_details)

        # Detect site type and get tailored recommendations
        site_type = self._detect_site_type(analyses)
        site_recommendations = self._get_site_type_recommendations(site_type, geo16_details)

        # Aggregate SWOT from analyses
        all_strengths = self._dedupe_preserve_order(
            s for a in analyses for s in a.strengths
        )
        all_weaknesses = self._dedupe_preserve_order(
            w for a in analyses for w in a.weaknesses
        )

        executive_summary = await self._generate_executive_summary(
            domain=domain,
            ai_visibility=ai_visibility,
            strengths=all_strengths[:5],  # Limit to top 5
            weaknesses=all_weaknesses[:5],
            pages_analyzed=len(analyses),
            geo16_details=geo16_details,
            site_type=site_type,
        )

        # Extract agent readiness from first analysis that has it
        report_kwargs: dict[str, Any] = {}
        ar = next((a.agent_readiness for a in analyses if a.agent_readiness is not None), None)
        if ar:
            report_kwargs["agent_readiness_score"] = ar.overall_score
            report_kwargs["agent_readiness_details"] = _serialize_agent_readiness(ar)

        return GEOReport(
            url=url,
            domain=domain,
            generated_at=datetime.now(timezone.utc).isoformat(),
            executive_summary=executive_summary,
            ai_visibility_score=round(ai_visibility, 1),
            geo16_score=round(geo16_score, 3),
            geo16_pillar_count=len(geo16_details),
            geo16_details=geo16_details,
            strengths=all_strengths[:5],
            weaknesses=all_weaknesses[:5],
            recommendations=recommendations,
            pages_analyzed=len(analyses),
            site_type=site_type,
            site_type_recommendations=site_recommendations,
            **report_kwargs,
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

        # Agent Readiness Score
        ar_details = report.agent_readiness_details
        if ar_details:
            _a("## Agent Readiness Score")
            _a("")
            _a(f"**Overall:** {ar_details['overall_score']:.2f} ({ar_details['checks_passed']}/{ar_details['checks_total']} checks passed)")
            _a("")
            _a("| Dimension | Score | Check | Status | Detail |")
            _a("|-----------|-------|-------|--------|--------|")
            for dim_name, dim_data in ar_details.get("dimensions", {}).items():
                dim_label = dim_name.replace("_", " ").title()
                for chk in dim_data.get("checks", []):
                    status_label = chk["status"].upper()
                    _a(f"| {dim_label} | {dim_data['score']:.2f} | {chk['name']} | {status_label} | {chk['detail']} |")
            if ar_details.get("commerce"):
                _a("")
                _a("### Commerce Protocols (Informational)")
                _a("")
                for chk in ar_details["commerce"]:
                    _a(f"- **{chk['name']}:** {chk['detail']}")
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
                basis = rec.get("research_basis", "N/A")
                basis_link = rec.get("research_link")
                if basis_link:
                    _a(f"**Research Basis:** [{basis}]({basis_link})")
                else:
                    _a(f"**Research Basis:** {basis}")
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
        research_snapshot_date = report.generated_at.split("T")[0] if report.generated_at else "unknown"
        _a(f"**Research Snapshot Date:** {research_snapshot_date} (UTC)  ")
        _a("**Evidence Status:** Mixed maturity (peer-reviewed + preprint sources)")
        _a("")
        _a(
            "This report is generated using research-backed GEO techniques from "
            "the following academic papers:"
        )
        _a("")
        _a(
            "1. **GEO: Generative Engine Optimization** "
            "([arXiv:2311.09735](https://arxiv.org/abs/2311.09735)) -- "
            "foundational strategies such as citation addition, statistics, "
            "and fluency optimization."
        )
        _a(
            "2. **GEO-16 Framework** "
            "([arXiv:2509.10762](https://arxiv.org/abs/2509.10762)) -- 16-pillar technical "
            "scoring covering structured data, semantic HTML, metadata freshness, "
            "and expertise signals."
        )
        _a(
            "3. **Multimodal GEO** "
            "([arXiv:2511.04080](https://arxiv.org/abs/2511.04080)) -- impact of images, "
            "captions, and multimedia on AI engine visibility."
        )
        _a(
            "4. **AutoGEO** "
            "([arXiv:2510.11438](https://arxiv.org/abs/2510.11438)) -- automated optimization with "
            "emphasis on content uniqueness and differentiation."
        )
        _a(
            "5. **Citation Failure** "
            "([arXiv:2510.20303](https://arxiv.org/abs/2510.20303)) -- analysis of citation "
            "failure modes and efficient mitigation strategies in retrieval-augmented systems."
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

        # Agent Readiness Score
        ar_details = report.agent_readiness_details
        if ar_details:
            ar_score = ar_details["overall_score"]
            ar_color = _score_color(ar_score)
            console.print(
                Panel(
                    f"[bold {ar_color}]{ar_score:.2f}[/bold {ar_color}] "
                    f"({ar_details['checks_passed']}/{ar_details['checks_total']} checks passed)",
                    title="Agent Readiness Score",
                    border_style=ar_color,
                )
            )

            ar_table = Table(title="Agent Readiness Checks", show_lines=True)
            ar_table.add_column("Dimension", style="bold")
            ar_table.add_column("Score", justify="right")
            ar_table.add_column("Check", style="bold")
            ar_table.add_column("Status")
            ar_table.add_column("Detail")

            for dim_name, dim_data in ar_details.get("dimensions", {}).items():
                dim_label = dim_name.replace("_", " ").title()
                for chk in dim_data.get("checks", []):
                    status = chk["status"]
                    if status == "pass":
                        status_str = "[green]PASS[/green]"
                    elif status == "fail":
                        status_str = "[red]FAIL[/red]"
                    elif status == "skip":
                        status_str = "[dim]SKIP[/dim]"
                    else:
                        status_str = "[blue]INFO[/blue]"
                    ar_table.add_row(
                        dim_label,
                        f"[{_score_color(dim_data['score'])}]{dim_data['score']:.2f}[/{_score_color(dim_data['score'])}]",
                        chk["name"],
                        status_str,
                        chk["detail"],
                    )

            console.print(ar_table)

            if ar_details.get("commerce"):
                comm_lines: list[str] = []
                for chk in ar_details["commerce"]:
                    comm_lines.append(f"[blue]INFO[/blue]  {chk['name']}: {chk['detail']}")
                console.print(
                    Panel("\n".join(comm_lines), title="Commerce Protocols", border_style="blue")
                )

        # Site type specific recommendations
        if hasattr(report, 'site_type_recommendations') and report.site_type_recommendations:
            site_rec_text = Text()
            for rec in report.site_type_recommendations:
                site_rec_text.append(f"  • {rec}\n")
            console.print(
                Panel(
                    site_rec_text,
                    title=f"Recommendations for {getattr(report, 'site_type', 'general').title()} Sites",
                    border_style="magenta",
                )
            )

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
                basis = rec.get("research_basis", "N/A")
                basis_link = rec.get("research_link")
                basis_line = f"  Basis:  {basis}"
                if basis_link:
                    basis_line += f" ({basis_link})"
                rec_lines.append(
                    f"[bold]{rec['title']}[/bold]  ({rec.get('category', '')})\n"
                    f"  Impact: {rec.get('expected_impact', 'N/A')}\n"
                    f"{basis_line}\n"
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
    def _aggregate_geo16(analyses: list[ContentAnalysis]) -> dict[str, float]:
        """Average GEO-16 pillar scores across pages."""
        from citedom.metrics import _pillar_values

        all_pillars = list(_pillar_values(analyses[0].geo16, include_missing=True).keys())

        result: dict[str, float] = {}
        for pillar in all_pillars:
            values: list[float] = []
            for a in analyses:
                pillar_values = _pillar_values(a.geo16)
                if pillar in pillar_values:
                    values.append(pillar_values[pillar])
            if values:
                result[pillar] = round(sum(values) / len(values), 3)

        return result

    @staticmethod
    def _mean(values: list[float]) -> float:
        if not values:
            return 0.0
        return sum(values) / len(values)

    @staticmethod
    def _dedupe_preserve_order(values: list[str] | Any) -> list[str]:
        seen: set[str] = set()
        result: list[str] = []
        for value in values:
            if value not in seen:
                seen.add(value)
                result.append(value)
        return result

    @staticmethod
    def _detect_site_type(analyses: list[ContentAnalysis]) -> str:
        """Detect site type based on content patterns and URL."""
        # Simple heuristics for site type detection
        url = analyses[0].url.lower() if analyses else ""

        if any(kw in url for kw in ["blog", "news", "article"]):
            return "blog"
        if any(kw in url for kw in ["shop", "store", "product", "cart"]):
            return "ecommerce"
        if any(kw in url for kw in ["agency", "studio", "consulting"]):
            return "agency"
        if any(kw in url for kw in ["app", "platform", "saas", "dashboard"]):
            return "saas"
        if any(kw in url for kw in ["docs", "documentation", "api", "guide"]):
            return "documentation"

        # Fallback: analyze content patterns
        avg_expertise = sum(a.geo16.expertise_signals for a in analyses) / len(analyses) if analyses else 0
        avg_commercial = sum(a.geo16.trustworthiness for a in analyses) / len(analyses) if analyses else 0

        if avg_expertise > 0.6:
            return "blog"
        if avg_commercial > 0.6:
            return "saas"

        return "general"

    @staticmethod
    def _get_site_type_recommendations(site_type: str, scores: dict[str, float]) -> list[str]:
        """Get site-type-specific recommendations."""
        recommendations = {
            "saas": [
                "Add case studies with specific metrics (e.g., 'Reduced costs by 40%')",
                "Include customer testimonials with names and titles",
                "Create comparison pages vs competitors with objective data",
                "Add integration/partner logos and documentation links",
            ],
            "agency": [
                "Showcase portfolio items with results metrics",
                "Add client logos and testimonials with company details",
                "Include team member bios with credentials",
                "Create industry-specific landing pages with case studies",
            ],
            "blog": [
                "Cite research papers and studies (add DOI/arXiv links)",
                "Include author bylines with expertise credentials",
                "Add 'sources' sections with formatted references",
                "Update content with current year statistics",
            ],
            "ecommerce": [
                "Add product specifications with comparison tables",
                "Include customer reviews with ratings breakdown",
                "Create buying guides with feature comparisons",
                "Add trust badges and security certifications",
            ],
            "documentation": [
                "Add code examples with expected outputs",
                "Include version numbers and last-updated dates",
                "Link to related documentation and tutorials",
                "Add troubleshooting sections with solutions",
            ],
            "general": [
                "Add authoritative citations and sources",
                "Include quantitative statistics and data",
                "Improve content structure with clear headings",
                "Add author attribution and expertise signals",
            ],
        }
        return recommendations.get(site_type, recommendations["general"])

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
            if metric not in scores:
                continue
            current_score = scores[metric]
            if current_score < trigger:
                recs.append(
                    {
                        "priority": template["priority"],
                        "category": template["category"],
                        "title": template["title"],
                        "description": template["description"],
                        "expected_impact": template["expected_impact"],
                        "research_basis": template["research_basis"],
                        "research_link": template.get("research_link"),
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
        geo16_details: dict[str, float],
        site_type: str,
    ) -> str:
        """Ask the LLM to write an executive summary using gpt-5.4 with reasoning.

        The OSS package keeps only one simple example prompt for optional summary generation.
        """
        if self._llm is None:
            return (
                f"Analysis of {domain} across {pages_analyzed} page(s) yielded an "
                f"AI Visibility Score of {ai_visibility:.1f}/100. "
                f"The strongest opportunities are reflected in the GEO-16 pillar breakdown."
            )

        strengths_str = ", ".join(strengths) if strengths else "None identified"
        weaknesses_str = ", ".join(weaknesses) if weaknesses else "None identified"

        prompt = load_prompt(
            "example_summary.j2",
            domain=domain,
            ai_visibility=f"{ai_visibility:.1f}",
            pages_analyzed=pages_analyzed,
            strengths=strengths_str,
            weaknesses=weaknesses_str,
            site_type=site_type,
        )
        try:
            messages = [{"role": "user", "content": prompt}]
            return await self._llm.chat(messages, temperature=0.4, max_tokens=256)
        except Exception:
            logger.exception("Failed to generate example summary via LLM")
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
