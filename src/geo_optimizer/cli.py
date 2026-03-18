# ABOUTME: CLI entry point for the geo-optimizer tool using Typer and Rich.
# ABOUTME: Provides `analyze` and `quick` commands for GEO website analysis.

from __future__ import annotations

import asyncio
import logging
import signal
import sys
from pathlib import Path

import typer
from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn

from geo_optimizer.analyzer import ContentAnalysis, GEOAnalyzer
from geo_optimizer.config import get_config, load_config, reset_config
from geo_optimizer.llm import LLMClient
from geo_optimizer.prompts import load_prompt
from geo_optimizer.report import GEOReport, ReportGenerator
from geo_optimizer.run_context import RunContext
from geo_optimizer.scraper import ScrapeResult, discover_urls, scrape_sitemap, scrape_url

console = Console()
app = typer.Typer(
    name="geo-optimizer",
    help="Research-backed Generative Engine Optimization analyzer.",
    add_completion=False,
    no_args_is_help=True,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------


def _print_banner() -> None:
    """Display the startup banner."""
    console.print()
    console.print(
        Panel(
            "[bold cyan]GEO Optimizer[/bold cyan]\n"
            "[dim]Research-backed AI Search Visibility Analyzer[/dim]\n"
            "[dim]Analysis: gpt-5.4-mini | Report: gpt-5.4 (reasoning)[/dim]\n"
            "[dim]Powered by arXiv:2311.09735 | arXiv:2509.10762 | arXiv:2511.04080[/dim]",
            border_style="cyan",
        )
    )
    console.print()


def _setup_logging(verbose: bool) -> None:
    """Configure root logging based on verbosity flag."""
    level = logging.DEBUG if verbose else logging.WARNING
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )


def _handle_sigint(*_: object) -> None:
    """Gracefully handle Ctrl+C."""
    console.print("\n[yellow]Interrupted. Exiting...[/yellow]")
    sys.exit(130)


def _scrape_metadata(result: ScrapeResult) -> dict:
    """Extract a metadata dict from a ScrapeResult for persistence."""
    return {
        "url": result.url,
        "title": result.title,
        "meta_description": result.meta_description,
        "headings": result.headings,
        "structured_data": result.structured_data,
        "link_count": len(result.links),
        "status_code": result.status_code,
    }


async def _run_analysis(
    url: str,
    pages: int,
    stealth: bool,
    model: str,
    multi_page: bool,
) -> tuple[GEOReport, RunContext]:
    """Core analysis pipeline shared by `analyze` and `quick` commands.

    Returns the report and the run context so callers can reference the run directory.
    """
    llm = LLMClient(model=model)
    ctx = RunContext(url)

    scrape_results: list[ScrapeResult] = []

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
    ) as progress:
        # Scrape
        if multi_page:
            # Phase 1: Discover URLs from sitemap / link crawl
            task = progress.add_task("Discovering pages...", total=None)
            page_urls = await discover_urls(url, max_pages=pages)
            progress.update(task, description=f"Found {len(page_urls)} page(s)")

            # Phase 2: Scrape pages in parallel batches
            concurrency = get_config().scraping.concurrency
            total = len(page_urls)
            task = progress.add_task(f"Scraping 0/{total}...", total=total)
            done = 0

            for batch_start in range(0, total, concurrency):
                batch = page_urls[batch_start : batch_start + concurrency]
                progress.update(task, description=f"Scraping {done}/{total} ({len(batch)} parallel)...")

                async def _scrape_one(u: str) -> ScrapeResult | None:
                    try:
                        return await scrape_url(u, stealth=stealth)
                    except Exception:
                        logger.warning("Failed to scrape %s, skipping", u)
                        return None

                results = await asyncio.gather(*[_scrape_one(u) for u in batch])
                for r in results:
                    if r is not None:
                        scrape_results.append(r)
                done += len(batch)
                progress.update(task, advance=len(batch))

            progress.update(task, description=f"Scraped {len(scrape_results)} page(s)")
        else:
            task = progress.add_task(f"Scraping {url}...", total=None)
            result = await scrape_url(url, stealth=stealth)
            scrape_results = [result]
            progress.update(task, description="Scraped 1 page")

        if not scrape_results:
            console.print("[red]No pages could be scraped. Check the URL and try again.[/red]")
            raise typer.Exit(code=1)

        # Persist scraped data
        task = progress.add_task("Saving scraped data...", total=len(scrape_results))
        for sr in scrape_results:
            ctx.save_scrape(
                url=sr.url,
                html=sr.html,
                markdown=sr.markdown,
                metadata=_scrape_metadata(sr),
            )
            progress.advance(task)

        # Analyze each page using GEOAnalyzer
        analyzer = GEOAnalyzer(llm)
        analyses: list[ContentAnalysis] = []
        task = progress.add_task("Analyzing pages for GEO signals...", total=len(scrape_results))
        for sr in scrape_results:
            # Use the analyzer to get full ContentAnalysis with GEO-16 + LLM evaluation
            scrape_dict = {"url": sr.url, "html": sr.html or ""}
            analysis = await analyzer.analyze_page(scrape_dict, sr.markdown or "")
            analyses.append(analysis)
            # Persist per-page analysis
            ctx.save_analysis(sr.url, analysis.model_dump())
            progress.advance(task)

        # Generate report
        task = progress.add_task("Generating report...", total=None)
        generator = ReportGenerator(llm)
        report = await generator.generate(analyses)
        progress.update(task, description="Report ready")

        # Persist final report
        task = progress.add_task("Saving report...", total=None)
        report_md = ReportGenerator.to_markdown(report)
        ctx.save_report(report.model_dump(), report_md)
        progress.update(task, description="Report saved")

    return report, ctx


def _load_custom_config(config_path: Path | None) -> None:
    """Load a custom config.yaml if provided, replacing the singleton."""
    if config_path is not None:
        import geo_optimizer.config as _cfg_mod

        reset_config()
        _cfg_mod._cached_config = load_config(config_path)


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------


@app.command()
def analyze(
    url: str = typer.Argument(..., help="URL of the website to analyze."),
    pages: int = typer.Option(0, "--pages", "-p", help="Maximum pages to analyze (0 = all discovered pages)."),
    output: Path | None = typer.Option(None, "--output", "-o", help="Also save markdown report to this path."),
    stealth: bool = typer.Option(True, "--stealth/--no-stealth", help="Use stealth scraping mode."),
    model: str = typer.Option("", "--model", "-m", help="OpenAI model for fast tasks (gpt-5.4 used for report)."),
    verbose: bool = typer.Option(False, "--verbose/--no-verbose", "-v", help="Enable debug logs."),
    config: Path | None = typer.Option(None, "--config", help="Path to custom config.yaml file."),
) -> None:
    """Analyze a website for AI search engine visibility (multi-page)."""
    signal.signal(signal.SIGINT, _handle_sigint)
    _setup_logging(verbose)
    _load_custom_config(config)
    _print_banner()

    cfg = get_config()
    effective_model = model if model else cfg.llm.page_analysis.model

    console.print(f"[bold]Target:[/bold] {url}")
    console.print(f"[bold]Pages:[/bold]  {'all discovered' if pages == 0 else f'up to {pages}'}")
    console.print(f"[bold]Model:[/bold]  {effective_model}")
    console.print()

    # 0 means unlimited — pass a very large number through the pipeline
    effective_pages = pages if pages > 0 else cfg.scraping.default_max_pages

    try:
        report, ctx = asyncio.run(_run_analysis(url, effective_pages, stealth, effective_model, multi_page=True))
    except typer.Exit:
        raise
    except Exception as exc:
        console.print(f"[red]Analysis failed:[/red] {exc}")
        if verbose:
            console.print_exception()
        raise typer.Exit(code=1)

    ReportGenerator.to_terminal(report)

    console.print(f"\n[green]Run data saved to:[/green] {ctx.run_dir}")

    if output:
        md = ReportGenerator.to_markdown(report)
        output.write_text(md, encoding="utf-8")
        console.print(f"[green]Report also saved to {output}[/green]")


@app.command()
def quick(
    url: str = typer.Argument(..., help="URL of the page to analyze."),
    output: Path | None = typer.Option(None, "--output", "-o", help="Also save markdown report to this path."),
    stealth: bool = typer.Option(True, "--stealth/--no-stealth", help="Use stealth scraping mode."),
    model: str = typer.Option("", "--model", "-m", help="OpenAI model for fast tasks (gpt-5.4 used for report)."),
    verbose: bool = typer.Option(False, "--verbose/--no-verbose", "-v", help="Enable debug logs."),
    config: Path | None = typer.Option(None, "--config", help="Path to custom config.yaml file."),
) -> None:
    """Quick single-page GEO analysis (faster, cheaper)."""
    signal.signal(signal.SIGINT, _handle_sigint)
    _setup_logging(verbose)
    _load_custom_config(config)
    _print_banner()

    cfg = get_config()
    effective_model = model if model else cfg.llm.page_analysis.model

    console.print(f"[bold]Target:[/bold] {url}")
    console.print(f"[bold]Mode:[/bold]   Quick (single page)")
    console.print(f"[bold]Model:[/bold]  {effective_model}")
    console.print()

    try:
        report, ctx = asyncio.run(_run_analysis(url, 1, stealth, effective_model, multi_page=False))
    except typer.Exit:
        raise
    except Exception as exc:
        console.print(f"[red]Analysis failed:[/red] {exc}")
        if verbose:
            console.print_exception()
        raise typer.Exit(code=1)

    ReportGenerator.to_terminal(report)

    console.print(f"\n[green]Run data saved to:[/green] {ctx.run_dir}")

    if output:
        md = ReportGenerator.to_markdown(report)
        output.write_text(md, encoding="utf-8")
        console.print(f"[green]Report also saved to {output}[/green]")


# Allow running as `python -m geo_optimizer.cli`
if __name__ == "__main__":
    app()
