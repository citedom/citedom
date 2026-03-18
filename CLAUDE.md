# GEO Optimizer

Research-backed Generative Engine Optimization (GEO/AEO/C-SEO) analyzer.

## Quick Start

```bash
cd geo-optimizer
uv sync
uv run geo-optimizer quick https://steel.dev
uv run geo-optimizer analyze https://steel.dev --pages 5 --output report.md
```

## Architecture

- `src/geo_optimizer/cli.py` - Typer CLI entry point (`analyze` and `quick` commands)
- `src/geo_optimizer/scraper.py` - Steel CLI web scraping + BeautifulSoup parsing
- `src/geo_optimizer/metrics.py` - GEO-16 quality pillar heuristic evaluation
- `src/geo_optimizer/analyzer.py` - Core GEO analysis engine (LLM + heuristics)
- `src/geo_optimizer/llm.py` - OpenAI async client with retry logic
- `src/geo_optimizer/report.py` - Report generation (terminal + markdown)
- `src/geo_optimizer/prompts/` - LLM evaluation prompt templates

## Environment Requirements

- `OPENAI_API_KEY` - Required for LLM analysis
- `STEEL_API_KEY` - Required for Steel CLI web scraping
- Steel CLI must be installed and on PATH

## Research Basis

Built on findings from 7 academic papers:
- GEO (arXiv:2311.09735) - foundational optimization strategies
- GEO-16 (arXiv:2509.10762) - 16-pillar technical scoring
- Multimodal GEO (arXiv:2511.04080) - image/caption integration
- AutoGEO (arXiv:2510.11438) - automated preference discovery
- C-SEO Bench (arXiv:2506.11097) - competitive dynamics
- CORE (arXiv:2602.03608) - ranking manipulation
- Attention study (arXiv:2601.01750) - external attention markets

## Testing

```bash
uv run pytest tests/ -v
```
