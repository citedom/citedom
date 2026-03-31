# ABOUTME: FastAPI REST API wrapper around the GEO analysis engine.
# ABOUTME: Provides /analyze, /quick, and /health endpoints for programmatic access.

from __future__ import annotations

import asyncio
import logging
from typing import Any
from urllib.parse import urlparse

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from geo_optimizer.analyzer import ContentAnalysis, GEOAnalyzer
from geo_optimizer.config import get_config
from geo_optimizer.llm import LLMClient
from geo_optimizer.report import GEOReport, ReportGenerator
from geo_optimizer.scraper import ScrapeResult, discover_urls, scrape_url

logger = logging.getLogger(__name__)

app = FastAPI(
    title="GEO Optimizer API",
    description="Research-backed Generative Engine Optimization analyzer",
    version="0.1.0",
)


# ---------------------------------------------------------------------------
# Request / Response models
# ---------------------------------------------------------------------------


class AnalyzeRequest(BaseModel):
    url: str
    pages: int = Field(default=10, ge=1, le=10000)


class QuickRequest(BaseModel):
    url: str


class AnalysisResponse(BaseModel):
    report: dict[str, Any]
    pages: list[dict[str, Any]]


# ---------------------------------------------------------------------------
# Core analysis pipeline (mirrors cli._run_analysis without Rich/RunContext)
# ---------------------------------------------------------------------------


async def _run_api_analysis(
    url: str,
    pages: int,
    multi_page: bool,
) -> tuple[GEOReport, list[ContentAnalysis]]:
    """Run the GEO analysis pipeline and return both the report and per-page analyses."""
    cfg = get_config()
    model = cfg.llm.page_analysis.model
    llm = LLMClient(model=model)

    scrape_results: list[ScrapeResult] = []

    if multi_page:
        page_urls = await discover_urls(url, max_pages=pages)
        if not page_urls:
            raise HTTPException(status_code=400, detail="No pages discovered for the given URL.")

        concurrency = cfg.scraping.concurrency

        for batch_start in range(0, len(page_urls), concurrency):
            batch = page_urls[batch_start : batch_start + concurrency]

            async def _scrape_one(u: str) -> ScrapeResult | None:
                try:
                    return await scrape_url(u, stealth=True)
                except Exception:
                    logger.warning("Failed to scrape %s, skipping", u)
                    return None

            results = await asyncio.gather(*[_scrape_one(u) for u in batch])
            for r in results:
                if r is not None:
                    scrape_results.append(r)
    else:
        try:
            result = await scrape_url(url, stealth=True)
            scrape_results = [result]
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Failed to scrape URL: {exc}")

    if not scrape_results:
        raise HTTPException(status_code=400, detail="No pages could be scraped. Check the URL and try again.")

    # Analyze each page
    analyzer = GEOAnalyzer(llm)
    analyses: list[ContentAnalysis] = []
    for sr in scrape_results:
        scrape_dict = {"url": sr.url, "html": sr.html or ""}
        analysis = await analyzer.analyze_page(scrape_dict, sr.markdown or "")
        analyses.append(analysis)

    # Generate report
    generator = ReportGenerator(llm)
    report = await generator.generate(analyses)

    return report, analyses


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/analyze", response_model=AnalysisResponse)
async def analyze(request: AnalyzeRequest) -> AnalysisResponse:
    """Run a full multi-page GEO analysis."""
    report, analyses = await _run_api_analysis(
        url=request.url,
        pages=request.pages,
        multi_page=True,
    )
    return AnalysisResponse(
        report=report.model_dump(),
        pages=[a.model_dump() for a in analyses],
    )


@app.post("/quick", response_model=AnalysisResponse)
async def quick(request: QuickRequest) -> AnalysisResponse:
    """Run a quick single-page GEO analysis."""
    report, analyses = await _run_api_analysis(
        url=request.url,
        pages=1,
        multi_page=False,
    )
    return AnalysisResponse(
        report=report.model_dump(),
        pages=[a.model_dump() for a in analyses],
    )
