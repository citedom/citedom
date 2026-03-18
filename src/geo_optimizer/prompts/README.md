# Prompt Templates

All LLM prompts used by geo-optimizer live here as Jinja2 (`.j2`) templates. No prompts are hardcoded in Python source files.

## How it works

Templates are loaded via `load_prompt()` from `__init__.py`:

```python
from geo_optimizer.prompts import load_prompt

system = load_prompt("strategy_system.j2")
prompt = load_prompt("strategy_eval.j2", url="https://example.com", content="...")
```

Variables use Jinja2 syntax: `{{ variable_name }}`. Standard Jinja2 features (conditionals, loops, filters) are available if needed.

## Template inventory

Templates come in pairs: a `*_system.j2` (system/instructions prompt) and a `*_eval.j2` or unnamed variant (user prompt with variables).

### Analysis pipeline (gpt-5-mini via Chat Completions API)

| Template | Purpose | Variables |
|----------|---------|-----------|
| `strategy_system.j2` | System prompt for GEO content strategy scoring | — |
| `strategy_eval.j2` | Score 8 content strategies (citations, stats, fluency, etc.) | `url`, `content` |
| `swot_system.j2` | System prompt for strengths/weaknesses/opportunities | — |
| `swot_eval.j2` | Identify SWOT for AI search visibility | `geo16_json`, `url`, `content_preview` |
| `queries_system.j2` | System prompt for query suggestion | — |
| `queries_eval.j2` | Suggest queries the page would be cited for | `url`, `content_preview` |
| `competitor_system.j2` | System prompt for competitor identification | — |
| `competitor_eval.j2` | Identify top competing pages for a query | `query`, `url` |
| `enhance_analysis_system.j2` | System prompt for per-page metric enhancement | — |
| `enhance_analysis.j2` | Score 5 content metrics (citation density, readability, etc.) | — |
| `geval_system.j2` | System prompt for G-Eval numeric scoring (1-5) | — |

### Report generation (gpt-5.4 via Responses API with reasoning)

| Template | Purpose | Variables |
|----------|---------|-----------|
| `executive_summary_system.j2` | Instructions for the reasoning model | — |
| `executive_summary.j2` | Generate the executive summary paragraph | `domain`, `ai_visibility`, `pages_analyzed`, `strengths`, `weaknesses` |

## Customizing prompts

Edit any `.j2` file directly. Changes take effect on the next run with no code changes needed.

Things to keep in mind:

- **Strategy scoring** templates must instruct the LLM to return valid JSON with the exact strategy keys listed in `analyzer.py:GEO_STRATEGIES`
- **SWOT** templates must return JSON with `strengths`, `weaknesses`, `opportunities` keys
- **Query** templates must return a JSON array of strings
- **Enhance analysis** templates must return `metric_name: 0.X` lines (one per line)
- **G-Eval** system prompt must instruct the model to return only a number 1-5

## Research basis

The prompts encode findings from these papers:

- **arXiv:2311.09735** (GEO) — citations/stats/quotes give 30-40% visibility lift, fluency gives 15-30%
- **arXiv:2509.10762** (GEO-16) — 16 quality pillars, target score >= 0.70 with >= 12 pillars
- **arXiv:2511.04080** (Multimodal GEO) — image captions boost AI visibility
- **arXiv:2510.11438** (AutoGEO) — content uniqueness and differentiation
