# ABOUTME: Reusable SDK engine for running citedom analyses outside the CLI.
# ABOUTME: Orchestrates scraping, heuristic analysis, optional LLM summary generation, and run persistence.

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

from citedom.analyzer import ContentAnalysis, GEOAnalyzer
from citedom.config import get_config
from citedom.report import GEOReport, ReportGenerator
from citedom.run_context import RunContext
from citedom.scraper import ScrapeResult, discover_urls, scrape_url

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class EngineResult:
    """Result of an engine run suitable for CLI, SDK, or API composition."""

    report: GEOReport
    analyses: list[ContentAnalysis]
    run_context: RunContext
    scrape_results: list[ScrapeResult]


class CitedomEngine:
    """Run citedom analysis as a reusable SDK entry point."""

    def __init__(
        self,
        *,
        use_llm: bool = False,
        model: str | None = None,
        base_dir: Path | None = None,
    ) -> None:
        self._use_llm = use_llm
        self._model = model
        self._base_dir = base_dir

    async def analyze(
        self,
        url: str,
        *,
        pages: int,
        stealth: bool = True,
        multi_page: bool = True,
    ) -> EngineResult:
        """Analyze one site or page and persist the run outputs."""
        llm = _create_llm_client(self._model) if self._use_llm else None
        ctx = RunContext(url, base_dir=self._base_dir)
        scrape_results = await self._collect_scrapes(url, pages=pages, stealth=stealth, multi_page=multi_page)

        if not scrape_results:
            raise ValueError("No pages could be scraped.")

        for sr in scrape_results:
            ctx.save_scrape(
                url=sr.url,
                html=sr.html,
                markdown=sr.markdown,
                metadata=_scrape_metadata(sr),
            )

        # Run agent readiness checks (site-level, once)
        agent_readiness = None
        if get_config().agent_readiness.enabled:
            try:
                from citedom.agent_readiness import evaluate_agent_readiness
                agent_readiness = await evaluate_agent_readiness(url)
            except Exception:
                logger.warning("Agent readiness evaluation failed", exc_info=True)

        analyzer = GEOAnalyzer(llm)
        analyses: list[ContentAnalysis] = []
        for i, sr in enumerate(scrape_results):
            scrape_dict = {"url": sr.url, "html": sr.html or ""}
            analysis = await analyzer.analyze_page(scrape_dict, sr.markdown or "")
            if i == 0 and agent_readiness is not None:
                analysis.agent_readiness = agent_readiness
            analyses.append(analysis)
            ctx.save_analysis(sr.url, analysis.model_dump())

        report = await ReportGenerator(llm).generate(analyses)
        report_md = ReportGenerator.to_markdown(report)
        ctx.save_report(report.model_dump(), report_md)

        return EngineResult(
            report=report,
            analyses=analyses,
            run_context=ctx,
            scrape_results=scrape_results,
        )

    async def quick(self, url: str, *, stealth: bool = True) -> EngineResult:
        """Analyze a single page."""
        return await self.analyze(url, pages=1, stealth=stealth, multi_page=False)

    async def _collect_scrapes(
        self,
        url: str,
        *,
        pages: int,
        stealth: bool,
        multi_page: bool,
    ) -> list[ScrapeResult]:
        if not multi_page:
            return [await scrape_url(url, stealth=stealth)]

        page_urls = await discover_urls(url, max_pages=pages)
        scrape_results: list[ScrapeResult] = []
        for page_url in page_urls:
            try:
                scrape_results.append(await scrape_url(page_url, stealth=stealth))
            except Exception:
                logger.warning("Failed to scrape %s, skipping", page_url)
        return scrape_results


def _create_llm_client(model: str | None):
    """Create an LLM client lazily so base installs stay import-safe."""
    try:
        from citedom.llm import LLMClient
    except ModuleNotFoundError as exc:
        if exc.name == "openai":
            raise RuntimeError(
                "LLM mode requires the optional dependencies. Install Citedom with the llm extra."
            ) from exc
        raise
    return LLMClient(model=model)


def _scrape_metadata(result: ScrapeResult) -> dict:
    """Extract a stable metadata payload for persisted scrape results."""
    return {
        "url": result.url,
        "title": result.title,
        "meta_description": result.meta_description,
        "headings": result.headings,
        "structured_data": result.structured_data,
        "link_count": len(result.links),
        "status_code": result.status_code,
    }
