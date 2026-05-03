# ABOUTME: CLI entry point for the citedom tool using Typer and Rich.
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

from citedom.config import get_config, load_config, reset_config
from citedom.engine import CitedomEngine
from citedom.report import GEOReport, ReportGenerator
from citedom.run_context import RunContext

console = Console()
app = typer.Typer(
    name="citedom",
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
            "[bold cyan]Citedom[/bold cyan]\n"
            "[dim]Research-backed AI Search Visibility Analyzer[/dim]\n"
            "[dim]Default: heuristic GEO-16 + Agent Readiness analysis | Optional: --llm[/dim]\n"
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


async def _run_analysis(
    url: str,
    pages: int,
    stealth: bool,
    model: str,
    multi_page: bool,
    use_llm: bool,
) -> tuple[GEOReport, RunContext]:
    """Core analysis pipeline shared by `analyze` and `quick` commands.

    Returns the report and the run context so callers can reference the run directory.
    """
    engine = CitedomEngine(use_llm=use_llm, model=model or None)

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
    ) as progress:
        analysis_mode = "LLM-backed" if use_llm else "heuristic"
        task = progress.add_task(f"Running {analysis_mode} analysis...", total=None)
        result = await engine.analyze(
            url,
            pages=pages,
            stealth=stealth,
            multi_page=multi_page,
        )
        progress.update(task, description="Report saved")

    return result.report, result.run_context


def _load_custom_config(config_path: Path | None) -> None:
    """Load a custom config.yaml if provided, replacing the singleton."""
    if config_path is not None:
        import citedom.config as _cfg_mod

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
    llm: bool = typer.Option(False, "--llm/--no-llm", help="Enable optional LLM-backed analysis."),
    model: str = typer.Option("", "--model", "-m", help="OpenAI model for --llm mode."),
    verbose: bool = typer.Option(False, "--verbose/--no-verbose", "-v", help="Enable debug logs."),
    config: Path | None = typer.Option(None, "--config", help="Path to custom config.yaml file."),
) -> None:
    """Analyze a website for AI search engine visibility (multi-page)."""
    signal.signal(signal.SIGINT, _handle_sigint)
    _setup_logging(verbose)
    _load_custom_config(config)
    _print_banner()

    cfg = get_config()
    effective_model = model or cfg.llm.page_analysis.model if llm else ""

    console.print(f"[bold]Target:[/bold] {url}")
    console.print(f"[bold]Pages:[/bold]  {'all discovered' if pages == 0 else f'up to {pages}'}")
    console.print(f"[bold]Mode:[/bold]   {'LLM-backed' if llm else 'Heuristic'}")
    if llm:
        console.print(f"[bold]Model:[/bold]  {effective_model}")
    console.print()

    # 0 means unlimited — pass a very large number through the pipeline
    effective_pages = pages if pages > 0 else cfg.scraping.default_max_pages

    try:
        report, ctx = asyncio.run(
            _run_analysis(
                url,
                effective_pages,
                stealth,
                effective_model,
                multi_page=True,
                use_llm=llm,
            )
        )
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
    llm: bool = typer.Option(False, "--llm/--no-llm", help="Enable optional LLM-backed analysis."),
    model: str = typer.Option("", "--model", "-m", help="OpenAI model for --llm mode."),
    verbose: bool = typer.Option(False, "--verbose/--no-verbose", "-v", help="Enable debug logs."),
    config: Path | None = typer.Option(None, "--config", help="Path to custom config.yaml file."),
) -> None:
    """Quick single-page GEO analysis (faster, cheaper)."""
    signal.signal(signal.SIGINT, _handle_sigint)
    _setup_logging(verbose)
    _load_custom_config(config)
    _print_banner()

    cfg = get_config()
    effective_model = model or cfg.llm.page_analysis.model if llm else ""

    console.print(f"[bold]Target:[/bold] {url}")
    console.print(f"[bold]Mode:[/bold]   Quick (single page)")
    console.print(f"[bold]Analysis:[/bold] {'LLM-backed' if llm else 'Heuristic'}")
    if llm:
        console.print(f"[bold]Model:[/bold]  {effective_model}")
    console.print()

    try:
        report, ctx = asyncio.run(
            _run_analysis(
                url,
                1,
                stealth,
                effective_model,
                multi_page=False,
                use_llm=llm,
            )
        )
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


# Allow running as `python -m citedom.cli`
if __name__ == "__main__":
    app()
