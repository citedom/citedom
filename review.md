# Python Best Practices Review — Citedom

Organized by category, severity high to low.

## 1. DRY — Massive retry/logfire duplication in `src/citedom/llm.py`

The retry + tracing block is copy-pasted 3 times across `src/citedom/llm.py:67-154`, `src/citedom/llm.py:160-246`, and `src/citedom/llm.py:252-358`. The only differences are the API call itself and the response field names.

**Fix:** Extract a generic `_retry` helper:

```python
async def _retry(fn, *, model, task_name, max_attempts):
    for attempt in range(1, max_attempts + 1):
        try:
            return await fn()
        except Exception:
            if attempt == max_attempts:
                raise
            await asyncio.sleep(2 ** (attempt - 1))
```

This eliminates ~120 lines of duplication and the unreachable `RuntimeError("Exhausted retries")` guards at the bottom of each method.

## 2. Closure-in-loop — `src/citedom/cli.py:119-130` and `src/citedom/api.py:72-82`

```python
for batch_start in range(0, total, concurrency):
    batch = page_urls[batch_start : batch_start + concurrency]
    async def _scrape_one(u: str) -> ScrapeResult | None:  # defined inside loop
        ...
    results = await asyncio.gather(*[_scrape_one(u) for u in batch])
```

The closure itself is fine here since `u` is a parameter, but defining a function inside a loop is a code smell and makes the code harder to test and lint. Move `_scrape_one` outside the loop (or to module level).

## 3. Unpythonic type patterns

| Location | Issue | Fix |
|---|---|---|
| `src/citedom/llm.py:53` | `model if model else cfg.page_analysis.model` | Use `model or cfg.page_analysis.model` |
| `src/citedom/llm.py:182,281` | Same ternary pattern | Same fix |
| `src/citedom/cli.py:218,264` | Same ternary pattern | Same fix |
| `src/citedom/domain_classifier.py:52` | `Any | None` for `llm_client` | Tighten to `LLMClientProtocol | None` if you want stricter typing |
| `src/citedom/metrics.py:8` | `Tag` imported but never used | Remove it |

## 4. `dict[str, Any]` where Pydantic models would be better

`_RECOMMENDATION_MAP` in `src/citedom/report.py:49-180` is a `list[dict[str, Any]]` — untyped and easy to drift. Every `.get()` call is a silent `None` if the key is typo'd. A Pydantic model would make the shape explicit:

```python
class Recommendation(BaseModel):
    metric: str
    threshold: float
    priority: str
    category: str
    title: str
    description: str
    expected_impact: str
    research_basis: str
    research_link: str | None = None
```

The same applies to the function-calling tool schemas in `src/citedom/analyzer.py` — they're raw dicts when they could be typed or at least validated by schema tests.

## 5. `_measure_uniqueness()` leaves stale aggregates

`src/citedom/metrics.py:382-388` returns a placeholder `0.5`, and `src/citedom/analyzer.py:238-241` then overwrites `geo16.uniqueness` after the `GEO16Score` model validator has already computed `overall_score` and `pillar_count`. Because assignment does not re-run validation here, `_compute_visibility_score()` still uses the stale placeholder-based aggregate.

**Fix:** Either make uniqueness optional and recompute aggregates after the LLM sets it, or exclude it from the initial score until the final value is known.

## 6. `to_terminal()` creates a new `Console()` every call

`src/citedom/report.py:401-405` — `Console()` is instantiated inside the static method. The CLI already has a module-level `console`. This means the terminal output won't share width/theme settings with the rest of the CLI.

## 7. Unused `success` and `error_msg` variables

`src/citedom/llm.py:89-91` and `src/citedom/llm.py:186-188` — `success` and `error_msg` are set but never read. They were likely intended for a finally-block or external metric. Dead code.

## 8. `_aggregate_geo16` hardcodes the pillar list

`src/citedom/report.py:520-526` duplicates the 16 pillar names as a literal list. These already exist as fields on `GEO16Score`. If someone adds a pillar to the model, this list silently goes stale.

**Fix:** Derive from the model:

```python
from citedom.metrics import _pillar_values
pillar_names = list(_pillar_values(analyses[0].geo16).keys())
```

## 9. `hasattr` on a Pydantic model

`src/citedom/report.py:445-453` — `hasattr(report, 'site_type_recommendations')` on a Pydantic model. Since the field is declared on the class, `hasattr` is always True. The `getattr` below is also unnecessary. This is dead-guard code.

## 10. `scrape_sitemap()` is dead code

`src/citedom/scraper.py:232-251` — `scrape_sitemap()` is imported in `src/citedom/cli.py:19` but never called anywhere. The CLI uses `discover_urls()` + batch `scrape_url()` instead.

## 11. Subprocess in async context

`src/citedom/scraper.py:142` — `asyncio.get_event_loop()` is deprecated in Python 3.12+. Use `asyncio.get_running_loop()`. Also, `subprocess.run` via executor works but `asyncio.create_subprocess_exec` would be more idiomatic for async code.

## 12. Report scoring is inconsistent with the analyzer

`src/citedom/report.py:218-220` computes `geo16_score` as a simple arithmetic mean of the aggregated pillar values, while `src/citedom/metrics.py:25-52` defines a weighted `GEO16Score.overall_score` and `src/citedom/analyzer.py:440-446` converts that weighted score into the final visibility score. The report can therefore show a composite GEO score that disagrees with the analyzer's score.

## 13. Strength / weakness ordering is nondeterministic

`src/citedom/report.py:234-258` dedupes `strengths` and `weaknesses` with `set()`, then slices the first five items. Set iteration order is not stable, so the report can reshuffle which strengths and weaknesses survive from run to run.

## 14. Minor style nits

- `src/citedom/scraper.py:13` — `import warnings` on its own line separated from other stdlib imports
- `_CATEGORY_WEIGHTS` in `src/citedom/domain_classifier.py` is a module-level `ClassVar` dict but used like a constant — `Final` would be more appropriate, or just a plain module-level constant
- `src/citedom/report.py:273` — `_a = lines.append` alias saves 6 chars per call but hurts readability

## 15. OSS package boundary is not clean

`src/citedom` still contains commercial/API-layer concerns that conflict with the target split in `REFACTOR.md`. In particular:

- `src/citedom/api.py` embeds a FastAPI app inside the OSS package
- `src/citedom/llm.py` and `src/citedom/observability.py` pull in OpenAI and Logfire
- `src/citedom/analyzer.py` and `src/citedom/prompts/` are LLM orchestration, not heuristic scoring
- `src/citedom/report.py` currently depends on `LLMClient` and prompt rendering for executive summaries

As long as these modules live in the package, `citedom` is not actually the "heuristic-only scoring engine" described in the refactor brief.

## 16. Config is coupling OSS scoring with LLM/commercial behavior

`src/citedom/config.py:13-144` defines a single `Settings` model that mixes heuristic scoring config (`geo16`, `scraping`, report thresholds) with LLM orchestration config (`llm`, per-task models, reasoning effort). That makes it hard to ship a truly LLM-free OSS package without either keeping dead config in the public surface or introducing a breaking config migration later.

## 17. Tests and docs still validate the monolith, not the target split

The current repo still treats prompts, function calling, and API behavior as part of the OSS package surface:

- `tests/test_prompts.py:4-74` validates Jinja prompt loading from `citedom.prompts`
- `tests/test_function_calling.py:9-317` treats analyzer-level function-calling behavior as part of the package contract
- `README.md:22-28`, `README.md:30-44`, and `README.md:204-220` still document OpenAI-backed analysis and bundled API/model behavior as core `citedom` features

That will create churn during the split unless the team explicitly separates OSS tests/docs from commercial tests/docs as part of the refactor.

---

**Summary:** The biggest wins are deduplicating the retry logic in `src/citedom/llm.py`, fixing the stale-aggregate uniqueness path in `src/citedom/metrics.py` + `src/citedom/analyzer.py`, making the report scoring/order deterministic, and then cleaning the OSS/package boundary so `citedom` can actually become the heuristic-only core described in `REFACTOR.md`.
