# Refactor Plan: Citedom OSS/Core Split

## Purpose

This document turns [`../REFACTOR.md`](/Users/nikola/dev/citedom/REFACTOR.md) and [`review.md`](/Users/nikola/dev/citedom/citedom/review.md) into an execution plan for the dev team.

The goal is not just to move files. The goal is to create a clean product boundary:

- `citedom` becomes the OSS scoring engine
- `rest-api` becomes the commercial orchestration layer
- billing tiers map to concrete technical capabilities
- tests, docs, packaging, and deployment all reflect that split

## Current Reality

The current `citedom` package is still a monolith.

Files and responsibilities are mixed:

- Heuristic scoring lives in [`src/citedom/metrics.py`](/Users/nikola/dev/citedom/citedom/src/citedom/metrics.py), [`src/citedom/scraper.py`](/Users/nikola/dev/citedom/citedom/src/citedom/scraper.py), and parts of [`src/citedom/report.py`](/Users/nikola/dev/citedom/citedom/src/citedom/report.py)
- LLM orchestration lives in [`src/citedom/llm.py`](/Users/nikola/dev/citedom/citedom/src/citedom/llm.py), [`src/citedom/analyzer.py`](/Users/nikola/dev/citedom/citedom/src/citedom/analyzer.py), and [`src/citedom/prompts`](/Users/nikola/dev/citedom/citedom/src/citedom/prompts)
- API concerns live in [`src/citedom/api.py`](/Users/nikola/dev/citedom/citedom/src/citedom/api.py)
- observability and OpenAI coupling live in [`src/citedom/observability.py`](/Users/nikola/dev/citedom/citedom/src/citedom/observability.py)
- the config model in [`src/citedom/config.py`](/Users/nikola/dev/citedom/citedom/src/citedom/config.py) mixes OSS scoring settings with LLM task settings
- docs and tests still describe and validate the monolith, especially [`README.md`](/Users/nikola/dev/citedom/citedom/README.md), [`tests/test_prompts.py`](/Users/nikola/dev/citedom/citedom/tests/test_prompts.py), and [`tests/test_function_calling.py`](/Users/nikola/dev/citedom/citedom/tests/test_function_calling.py)

This means the repo already moved branding from `geo_optimizer` to `citedom`, but the architectural split described in `REFACTOR.md` has not happened yet.

## Target Outcome

After the refactor:

- `citedom` installs without OpenAI, FastAPI, Uvicorn, Logfire, or Jinja prompt dependencies
- `citedom` can scrape a page, compute heuristic GEO metrics, and emit a heuristic-only report with no API key requirement
- `rest-api` depends on `citedom` for scraping and heuristic scoring, then layers LLM analysis on top
- the free, pro, and enterprise tiers are implemented by composition in `rest-api`, not by conditional behavior inside the OSS package
- docs and tests are split so OSS promises are validated in `citedom`, and commercial promises are validated in `rest-api`

## Non-Negotiable Design Rules

1. `citedom` must not call an LLM anywhere.
2. `citedom` must not expose FastAPI app code.
3. `citedom` configuration must only describe heuristic scoring, scraping, CLI behavior, and heuristic report output.
4. `rest-api` must treat `citedom` as a dependency, not as a code copy.
5. Tier gating belongs in the commercial layer, never in the OSS engine.
6. Refactor work must preserve the existing brand/import path: `citedom`.

## Workstreams

The refactor breaks down into six parallelizable workstreams with a clear critical path.

### Workstream A: Define the OSS package surface

Owner:
- Core platform / package maintainer

Deliverables:
- final exported modules for `citedom`
- final dependency list for `citedom`
- final config schema for `citedom`

Files affected in this repo:
- [`src/citedom/__init__.py`](/Users/nikola/dev/citedom/citedom/src/citedom/__init__.py)
- [`src/citedom/config.py`](/Users/nikola/dev/citedom/citedom/src/citedom/config.py)
- [`pyproject.toml`](/Users/nikola/dev/citedom/citedom/pyproject.toml)
- [`README.md`](/Users/nikola/dev/citedom/citedom/README.md)

Output contract for OSS package:
- scrape URL or discover URLs
- compute heuristic GEO-16 scores
- compute deterministic AI visibility score from heuristics
- generate deterministic rule-based recommendations
- run local CLI
- persist outputs to `runs/`

Must stay in OSS:
- `scraper.py`
- `metrics.py`
- `run_context.py`
- `config.py` after cleanup
- `report.py` after removing LLM summary generation
- `cli.py` after making it heuristic-only

Must leave OSS:
- `api.py`
- `llm.py`
- `observability.py` if it remains OpenAI/Logfire specific
- `analyzer.py` in its current LLM-heavy form
- `prompts/`
- LLM-specific tests

### Workstream B: Extract heuristic reporting from LLM reporting

Owner:
- Core scoring/reporting engineer

Problem:
- [`src/citedom/report.py`](/Users/nikola/dev/citedom/citedom/src/citedom/report.py) is currently half heuristic aggregator and half LLM report writer

Required outcome:
- a pure heuristic report generator in `citedom`
- any executive summary, SWOT synthesis, or prompt-driven narrative moves to `rest-api`

Recommended implementation:
- keep `GEOReport` as the shared heuristic report model only if its fields are still valid without LLM augmentation
- remove `LLMClient` dependency from the OSS report generator
- remove `load_prompt()` usage from OSS report code
- replace LLM-generated executive summaries with deterministic summary text or remove the field from the OSS contract
- convert recommendations into deterministic rule triggers based on metric thresholds

Suggested decomposition:
- `HeuristicReportGenerator` in `citedom`
- separate commercial report enrichment layer in `rest-api`

Open choice:
- either keep a minimal `executive_summary` string in OSS with deterministic text
- or remove it from the OSS model and let `rest-api` add it in a wrapper response model

Recommendation:
- keep the OSS report payload lean and deterministic, then let `rest-api` wrap or extend it

### Workstream C: Remove LLM coupling from scoring

Owner:
- Core scoring engineer

Problem areas:
- [`src/citedom/analyzer.py`](/Users/nikola/dev/citedom/citedom/src/citedom/analyzer.py)
- [`src/citedom/domain_classifier.py`](/Users/nikola/dev/citedom/citedom/src/citedom/domain_classifier.py)
- [`src/citedom/metrics.py`](/Users/nikola/dev/citedom/citedom/src/citedom/metrics.py)

Critical decisions:

1. What becomes the OSS equivalent of `analyzer.py`?
2. How is citation authority scored without LLM domain classification?
3. What happens to uniqueness?

Recommended target:

- create an OSS heuristic analysis path that:
  - evaluates GEO-16 heuristics only
  - drops LLM uniqueness from the OSS pass
  - computes visibility score only from deterministic metrics
- move the current LLM-heavy `analyzer.py` logic into `rest-api`
- convert citation authority to one of:
  - a static curated authority list committed in OSS
  - simple deterministic domain heuristics
  - a pluggable authority provider interface, with the LLM-backed provider only implemented in `rest-api`

Recommendation:
- do not keep `domain_classifier.py` in its current form inside OSS
- keep a deterministic authority scoring helper in OSS
- move any "classify unknown domain via LLM" behavior to `rest-api`

Important bug to fix during this work:
- the stale uniqueness aggregate issue described in [`review.md`](/Users/nikola/dev/citedom/citedom/review.md) should be resolved as part of removing LLM uniqueness from the OSS core

### Workstream D: Split config into OSS and commercial concerns

Owner:
- Platform/config engineer

Problem:
- [`src/citedom/config.py`](/Users/nikola/dev/citedom/citedom/src/citedom/config.py) exposes `llm.*` task configuration directly in the OSS package

Required outcome:
- OSS config schema covers only:
  - scraping
  - heuristic metric normalization and weights
  - CLI behavior
  - heuristic report thresholds
- commercial LLM/task config lives in `rest-api`

Recommended change:
- create a smaller OSS `Settings` surface
- migrate `llm` config out of OSS entirely
- if compatibility is needed, do it with a short-lived migration layer, not by keeping dead LLM config forever

Migration note:
- this is a breaking config change
- treat it intentionally and document it

### Workstream E: Replace code duplication with dependency usage in `rest-api`

Owner:
- API/backend engineer

Required outcome in `rest-api`:
- `rest-api` depends on `citedom`
- `rest-api` does not keep its own duplicated scoring package
- tier orchestration lives in `rest-api/src/analysis/`

Recommended module structure:

- `analysis/tier1.py`
  - imports `citedom`
  - runs scrape + heuristic score + heuristic report
- `analysis/tier2.py`
  - adds SWOT and query suggestions
- `analysis/tier3.py`
  - adds uniqueness, competitors, multi-page orchestration, gap analysis, cross-engine logic
- `analysis/tier4.py`
  - adds scheduling, alerts, historical tracking, team features, API access

Recommended dependency direction:
- `rest-api` -> `citedom`
- never `citedom` -> `rest-api`

### Workstream F: Rebuild tests and docs around the split

Owner:
- QA / docs owner with support from package maintainers

Current problem:
- tests and docs currently encode the monolith as the product contract

Required outcome:

OSS tests should cover:
- scraper behavior
- metric evaluation
- heuristic report generation
- CLI behavior
- config loading for heuristic settings
- deterministic recommendations

Commercial tests should cover:
- prompt rendering
- LLM tool schemas
- tier orchestration
- billing gates
- API endpoints
- history/dashboard behavior

Docs split:
- OSS README: deterministic scoring engine
- commercial docs: API, tiers, billing, LLM features, dashboard behavior

## Proposed Execution Order

This sequence minimizes churn and keeps the critical path short.

### Phase 0: Discovery and decision freeze

Duration:
- 1 to 2 days

Tasks:
- diff `citedom` against the current `rest-api` copy and list drift
- decide the final OSS public API
- decide whether OSS keeps:
  - multi-page analysis
  - domain authority weighting
  - deterministic summary text
- decide package publishing name if still unresolved

Exit criteria:
- signed-off module ownership map
- signed-off OSS dependency list
- signed-off tier capability matrix

### Phase 1: Carve out the heuristic core inside `citedom`

Duration:
- 3 to 5 days

Tasks:
- remove OpenAI/FastAPI/Uvicorn/Logfire/Jinja2 dependencies from [`pyproject.toml`](/Users/nikola/dev/citedom/citedom/pyproject.toml)
- convert [`src/citedom/report.py`](/Users/nikola/dev/citedom/citedom/src/citedom/report.py) to heuristic-only behavior
- replace the current analysis entrypoint with a deterministic one
- move or delete LLM-specific modules from OSS package
- simplify [`src/citedom/config.py`](/Users/nikola/dev/citedom/citedom/src/citedom/config.py)
- fix the real scoring bugs already called out in [`review.md`](/Users/nikola/dev/citedom/citedom/review.md):
  - stale uniqueness aggregate
  - report score mismatch
  - nondeterministic strengths/weakness ordering

Exit criteria:
- `uv run citedom quick <url>` works without `OPENAI_API_KEY`
- heuristic tests pass
- no OSS module imports `openai`, `fastapi`, or `citedom.prompts`

### Phase 2: Rehome commercial modules into `rest-api`

Duration:
- 3 to 5 days

Tasks:
- move LLM client, prompts, API app, and orchestration logic into `rest-api`
- create tier orchestrators
- make `rest-api` consume the OSS package instead of local duplicate code
- rebuild API response models around tiered outputs

Exit criteria:
- `rest-api` runs using `citedom` as a dependency
- no duplicated `geo_optimizer`/`citedom` code remains in `rest-api`

### Phase 3: Rebuild docs/tests/packaging

Duration:
- 2 to 3 days

Tasks:
- rewrite OSS README
- add Apache 2.0 license to OSS package
- split tests by ownership
- adjust CI
- confirm local editable install and Docker builds

Exit criteria:
- OSS CI green
- commercial CI green
- docs describe the split accurately

### Phase 4: Billing and product-tier integration

Duration:
- 3 to 6 days depending on Paddle and frontend complexity

Tasks:
- connect tier routing in API
- update landing page feature gates and upsells
- define historical storage model for Pro/Enterprise
- add monitoring/scheduling paths for Enterprise

Exit criteria:
- free/pro/enterprise routes resolve to correct analysis pipelines
- end-to-end upgrade flow works

## Detailed Module Move Plan

### Modules to keep in `citedom`

- [`src/citedom/scraper.py`](/Users/nikola/dev/citedom/citedom/src/citedom/scraper.py)
- [`src/citedom/metrics.py`](/Users/nikola/dev/citedom/citedom/src/citedom/metrics.py)
- [`src/citedom/run_context.py`](/Users/nikola/dev/citedom/citedom/src/citedom/run_context.py)
- [`src/citedom/config.py`](/Users/nikola/dev/citedom/citedom/src/citedom/config.py), reduced
- [`src/citedom/report.py`](/Users/nikola/dev/citedom/citedom/src/citedom/report.py), rewritten to heuristic-only
- [`src/citedom/cli.py`](/Users/nikola/dev/citedom/citedom/src/citedom/cli.py), rewritten to heuristic-only

### Modules to move out of `citedom`

- [`src/citedom/api.py`](/Users/nikola/dev/citedom/citedom/src/citedom/api.py)
- [`src/citedom/llm.py`](/Users/nikola/dev/citedom/citedom/src/citedom/llm.py)
- [`src/citedom/observability.py`](/Users/nikola/dev/citedom/citedom/src/citedom/observability.py)
- [`src/citedom/prompts`](/Users/nikola/dev/citedom/citedom/src/citedom/prompts)
- the current LLM-heavy [`src/citedom/analyzer.py`](/Users/nikola/dev/citedom/citedom/src/citedom/analyzer.py)

### Modules that likely need to be split rather than moved wholesale

- [`src/citedom/domain_classifier.py`](/Users/nikola/dev/citedom/citedom/src/citedom/domain_classifier.py)
  - deterministic authority scoring stays or is replaced in OSS
  - LLM classification path moves to commercial layer
- [`src/citedom/report.py`](/Users/nikola/dev/citedom/citedom/src/citedom/report.py)
  - deterministic formatting stays
  - LLM summarization leaves

## Tier Capability Matrix

### Tier 1: OSS / local CLI

Must include:
- scrape one or more pages
- deterministic GEO scoring
- deterministic visibility score
- deterministic recommendations
- markdown and terminal output

Must exclude:
- SWOT
- query suggestions
- uniqueness
- competitors
- prompt-driven summaries
- billing
- dashboard/history

### Tier 2: Free web

Must include:
- Tier 1 output
- single-page only
- LLM SWOT
- LLM query suggestions

Must exclude:
- uniqueness
- competitors
- dashboard/history
- multi-page
- monitoring

### Tier 3: Pro

Must include:
- Tier 2 output
- uniqueness
- competitors
- multi-page orchestration
- dashboard/history
- prioritized action plans
- comparative analysis

### Tier 4: Enterprise

Must include:
- Tier 3 output
- scheduled runs
- alerting
- team/workspace primitives
- API access
- branded/white-label reporting
- custom weights

## Risks and Mitigations

### Risk 1: Breaking the current CLI while extracting LLM logic

Impact:
- high

Mitigation:
- introduce a temporary heuristic-only CLI path first
- preserve command names and output file structure where possible
- add regression tests around `quick` and `analyze`

### Risk 2: Ambiguous ownership of `analyzer.py`

Impact:
- high

Mitigation:
- do not try to keep the current file as-is
- explicitly split it into:
  - OSS deterministic analysis
  - commercial enrichment/orchestration

### Risk 3: Config migration churn

Impact:
- medium to high

Mitigation:
- version the config schema or add a compatibility layer for one release
- document removed keys clearly

### Risk 4: Hidden drift between this repo and `rest-api`

Impact:
- high

Mitigation:
- start with a real drift inventory, not assumptions
- block implementation until drift is catalogued

### Risk 5: Test coverage appears green while the product split is wrong

Impact:
- high

Mitigation:
- split CI jobs by product boundary
- require OSS tests to run with no OpenAI-related dependencies present

## Acceptance Criteria

The refactor is not complete until all of the following are true.

### OSS acceptance

- `pip install` or `uv sync` for `citedom` does not install OpenAI/FastAPI/Uvicorn
- `citedom quick` runs with no `OPENAI_API_KEY`
- heuristic tests pass in isolation
- README describes `citedom` as a deterministic scoring engine
- package license is Apache 2.0

### Commercial acceptance

- `rest-api` imports and uses `citedom`
- `rest-api` owns all LLM prompts and LLM orchestration
- tier routing is explicit and tested
- billing gates map to technical capabilities

### Architecture acceptance

- no duplicate scoring package exists across repos
- dependency direction is one-way: `rest-api` depends on `citedom`
- no FastAPI app lives in the OSS package
- no LLM prompt templates live in the OSS package

## Team Assignments

Recommended staffing:

1. Core package engineer
   - owns `citedom` boundary, dependencies, config, CLI
2. Scoring/report engineer
   - owns heuristic report generator and deterministic recommendations
3. API/commercial engineer
   - owns `rest-api` dependency integration and tier orchestrators
4. Frontend/product engineer
   - owns landing-page tier gating and Paddle feature mapping
5. QA/docs engineer
   - owns test split, CI, migration notes, README and release docs

## Suggested Ticket Breakdown

### Epic 1: OSS core extraction

- Audit drift between `citedom` and `rest-api`
- Remove OpenAI/FastAPI/Uvicorn/Logfire from OSS dependencies
- Split report generator into heuristic-only OSS implementation
- Replace analyzer entrypoint with deterministic analysis path
- Replace LLM domain classifier with deterministic authority scoring
- Simplify OSS config schema
- Fix score consistency and deterministic ordering bugs

### Epic 2: Commercial reassembly

- Move LLM modules and prompts to `rest-api`
- Create tier1 through tier4 orchestrators
- Rebuild API routes around tier orchestration
- Add subscription-to-tier routing

### Epic 3: Docs, tests, and release

- Split tests by ownership
- Rewrite OSS README and add LICENSE
- Update CI and Docker workflows
- Validate end-to-end local and deployed stack

## Immediate Next Steps

1. Freeze the final OSS feature set.
2. Produce the drift diff between this repo and `rest-api`.
3. Start Phase 1 with the package boundary cleanup, not with frontend or billing.
4. Do not begin tier UX work until `rest-api` actually depends on `citedom`.

## Notes For Implementation

- Keep the current `citedom` import path and CLI name stable.
- Treat the removal of LLM config and prompts from OSS as an intentional product change, not a side effect.
- Fix the known correctness bugs during the extraction rather than preserving them for compatibility.
- Avoid half-measures where `citedom` remains technically LLM-free in marketing but still imports LLM modules transitively.
