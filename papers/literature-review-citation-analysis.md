# Literature Review: Backward and Forward Citation Analysis

Reviewed on 2026-03-24 (UTC).

## Scope

This review starts from the seven GEO papers explicitly referenced in this repository and then expands:

- backward to the strongest scientific antecedents they build on
- forward to the most relevant follow-on work extending, challenging, or operationalizing GEO

The goal is not to collect every GEO-adjacent citation. The goal is to keep the papers that are both scientifically useful and directly relevant to this codebase.

## Quality Criteria

`High`
- peer-reviewed in a strong venue, or clearly seminal with broad uptake
- direct empirical relevance to generative search, citations, retrieval, or ranking
- clear methodological contribution: benchmark, evaluation protocol, system, or strong audit

`Medium`
- credible and relevant, but still preprint-stage or early in field uptake
- interesting new direction, but evidence base is still provisional

`Low`
- generic SEO review/survey, opinion piece, or weakly related background
- limited direct value for this repository's scientific claims

## Tracking Table

| Paper | Relation | Venue / Status | Quality | Why it matters for this repo | Decision | Sources |
|---|---|---|---|---|---|---|
| GEO: Generative Engine Optimization (2024) | Seed | KDD 2024 | High | Foundational GEO paper; underlies the repo's claims about citations, statistics, quotations, and fluency interventions. | Keep core | [ACM DOI](https://doi.org/10.1145/3637528.3671900), [arXiv](https://arxiv.org/abs/2311.09735) |
| AI Answer Engine Citation Behavior: An Empirical Analysis of the GEO-16 Framework (2025) | Seed | arXiv preprint | Medium | Most directly aligned with `metrics.py` and the GEO-16-style audit logic in the repo. Strong practical relevance, but still preprint-stage. | Keep core, treat as provisional | [arXiv](https://arxiv.org/abs/2509.10762), [OpenAlex](https://openalex.org/W4415086910) |
| C-SEO Bench: Does Conversational SEO Work? (2025) | Seed / Forward | arXiv preprint | Medium-High | Important correction to single-actor GEO assumptions; introduces competitive, multi-actor evaluation. | Keep core benchmark | [arXiv](https://arxiv.org/abs/2506.11097), [code](https://github.com/parameterlab/c-seo-bench) |
| What Generative Search Engines Like and How to Optimize Web Content Cooperatively / AutoGEO (2025) | Seed / Forward | arXiv preprint | Medium-High | Strong methodological contribution: learns GEO rules automatically instead of hand-coding them. Relevant to this repo's prompt-driven analysis. | Keep and monitor | [arXiv](https://arxiv.org/abs/2510.11438), [code](https://github.com/cxcscmu/AutoGEO) |
| Caption Injection for Optimization in Generative Search Engine (2025) | Seed / Forward | arXiv preprint | Medium | Useful frontier paper for multimodal GEO. Relevant to the repo's multimedia signal, but evidence base is still narrow. | Keep as frontier work | [arXiv](https://arxiv.org/abs/2511.04080), [OpenAlex](https://openalex.org/W4416023979) |
| When Attention Becomes Exposure in Generative Search (2026) | Seed / Forward | arXiv preprint | Medium | Adds fairness and exposure-bias perspective; helpful for interpreting why content quality alone may not explain citations. | Keep contextual | [arXiv](https://arxiv.org/abs/2601.01750), [OpenAlex](https://openalex.org/W7118335282) |
| Controlling Output Rankings in Generative Engines for LLM-based Search / CORE (2026) | Seed / Forward | arXiv preprint | Medium | Strong ranking-control result in product search; important for adversarial/manipulation threat modeling more than for core repo metrics. | Keep contextual | [arXiv](https://arxiv.org/abs/2602.03608), [OpenAlex](https://openalex.org/W7127604536) |
| Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks (2020) | Backward | Foundational RAG paper | High | Core technical ancestor for search-augmented answer generation. GEO papers inherit this retrieval-plus-generation framing. | Keep foundational | [arXiv](https://arxiv.org/abs/2005.11401), [OpenAlex](https://openalex.org/W3098425262) |
| WebGPT: Browser-assisted question-answering with human feedback (2021) | Backward | arXiv preprint | High | Early concrete model of web-grounded long-form QA with gathered references; scientifically upstream of citation-aware answer engines. | Keep foundational | [arXiv](https://arxiv.org/abs/2112.09332), [OpenAlex](https://openalex.org/W4226227340) |
| Evaluating Verifiability in Generative Search Engines (2023) | Backward | Findings of EMNLP 2023 | High | Strong audit paper on citation recall and precision in commercial generative search engines. Directly relevant to this repo's focus on citations and trustworthiness. | Keep core | [ACL Anthology](https://aclanthology.org/2023.findings-emnlp.467/), [arXiv](https://arxiv.org/abs/2304.09848) |
| Enabling Large Language Models to Generate Text with Citations (2023) | Backward | EMNLP 2023 | High | Introduces ALCE benchmark and automatic evaluation for citation quality. Strongest upstream paper for citation-grounded answer generation. | Keep core | [ACL Anthology](https://aclanthology.org/2023.emnlp-main.398/), [arXiv](https://arxiv.org/abs/2305.14627) |
| Academic Search Engine Optimization (ASEO): Optimizing Scholarly Literature for Google Scholar & Co. (2010) | Backward | Journal of Scholarly Publishing | Medium | Historical conceptual ancestor for optimization in search environments. Useful context, but not direct evidence for generative engines. | Keep as historical antecedent | [DOI](https://doi.org/10.1353/scp.0.0082), [OpenAlex](https://openalex.org/W4245167715) |
| Ranking Manipulation for Conversational Search Engines (2024) | Backward / Forward-adjacent | EMNLP 2024 | High | One of the best robustness papers in the area. Shows prompt-injection-style ranking attacks can alter cited product ordering in conversational search. | Keep core robustness paper | [ACL Anthology](https://aclanthology.org/2024.emnlp-main.534/), [arXiv](https://arxiv.org/abs/2406.03589) |
| Adversarial Search Engine Optimization for Large Language Models (2024) | Forward-adjacent | arXiv preprint | Medium-High | Extends GEO discussion into preference manipulation and prisoner's-dilemma dynamics. Important counterweight to purely positive optimization framing. | Keep robustness context | [arXiv](https://arxiv.org/abs/2406.18382), [OpenAlex](https://openalex.org/W4400104821) |
| Automatic Document Editing for Improved Ranking (2025) | Forward-adjacent | SIGIR 2025 | High | High-quality adjacent paper on LLM-guided document rewriting for ranking under undisclosed ranking functions. Useful bridge between classic ranking and GEO-style content rewriting. | Keep adjacent method paper | [ACM DOI](https://doi.org/10.1145/3726302.3730168), [OpenAlex](https://openalex.org/W4412376948) |
| SAGEO Arena: A Realistic Environment for Evaluating Search-Augmented Generative Engine Optimization (2026) | Forward | arXiv preprint | Medium-High | Important new benchmark because it restores end-to-end retrieval, reranking, and structural document signals that simplified GEO benchmarks omit. | Monitor closely | [arXiv](https://arxiv.org/abs/2602.12187), [OpenAlex](https://openalex.org/W7128775378) |
| Diagnosing and Repairing Citation Failures in Generative Engine Optimization (2026) | Forward | arXiv preprint | Medium-High | Scientifically interesting because it shifts GEO from generic rewriting to diagnosis of why a document fails to be cited. Very relevant to future versions of this repo. | Monitor closely | [arXiv](https://arxiv.org/abs/2603.09296), [OpenAlex](https://openalex.org/W7134981048) |

## Backward Citation Analysis

### Strongest upstream lineage

The seed papers do **not** mainly descend from generic SEO literature. The most useful scientific ancestry is:

1. `RAG / retrieval-grounded generation`
   - Lewis et al. (2020) gives the retrieval-plus-generation foundation.
   - WebGPT (2021) operationalizes browsing plus source-supported answers.

2. `Citation quality and verifiability`
   - Liu et al. (2023) audits whether citations actually support claims.
   - Gao et al. (2023) introduces ALCE for citation-aware generation and evaluation.

3. `IR and ranking manipulation`
   - Ranking Manipulation for Conversational Search Engines (2024) shows how fragile citation/ranking order can be under adversarial pressure.
   - This robustness line matters because GEO methods operate in a space where incentives to manipulate rankings are real.

### What to de-emphasize

Several newer GEO papers cite generic SEO surveys and review articles. Those papers are acceptable background context, but they are **not** the best evidence base for this repository. For the repo's core claims, the stronger anchors are:

- GEO (2024)
- Verifiability in Generative Search Engines (2023)
- ALCE / text-with-citations (2023)
- RAG and WebGPT as technical ancestors

## Forward Citation Analysis

### Main downstream branches from GEO

The field is already splitting into four distinct branches:

1. `Optimization methods`
   - AutoGEO
   - Caption Injection
   - CORE

2. `Evaluation and benchmarking`
   - GEO-16
   - C-SEO Bench
   - SAGEO Arena

3. `Robustness and manipulation`
   - Ranking Manipulation for Conversational Search Engines
   - Adversarial SEO for LLMs
   - Diagnosing and Repairing Citation Failures in GEO

4. `Fairness and exposure bias`
   - When Attention Becomes Exposure in Generative Search

### What looks scientifically strongest right now

As of 2026-03-24, the strongest downstream work for this repo is not the most aggressive optimization paper. It is the work that improves evaluation realism or diagnoses failure modes:

- `C-SEO Bench` because it breaks the unrealistic single-actor assumption
- `GEO-16` because it connects citation behavior to observable page features
- `SAGEO Arena` because it restores realistic retrieval/reranking stages
- `Diagnosing and Repairing Citation Failures` because it focuses on citation success, not just generic contribution

### What to treat carefully

Many 2025-2026 GEO papers are still preprints with little citation traction. They are useful for direction-finding, but they do **not** yet justify strong consensus claims. The original GEO paper remains the most established seed, while newer papers are best treated as:

- hypothesis-generating
- method-suggesting
- useful for roadmap design, not yet definitive ground truth

## Implications for This Repository

### Papers that best justify current implementation choices

- `GEO (2024)` supports the repo's intervention logic around citations, statistics, quotations, and fluency.
- `GEO-16 (2025)` best supports the repo's page-audit framing and threshold-style reporting.
- `AutoGEO (2025)` supports the repo's interest in uniqueness and cooperative content shaping.
- `Caption Injection (2025)` supports the repo's multimedia-related audit dimensions.

### Papers the repo should absorb more explicitly

- `Evaluating Verifiability in Generative Search Engines`:
  the repo currently emphasizes being cited, but not whether citations are actually faithful.
- `Enabling LLMs to Generate Text with Citations`:
  useful if the repo evolves toward evaluation of citation quality rather than citation density alone.
- `Ranking Manipulation` and `Adversarial SEO for LLMs`:
  useful for a future robustness section so the project does not frame GEO as only beneficial optimization.
- `Diagnosing and Repairing Citation Failures in GEO`:
  likely the best forward-looking paper for a next-generation version of this project.

## Shortlist

If we keep only the highest-signal papers for ongoing review, the shortlist is:

- GEO: Generative Engine Optimization (2024)
- Evaluating Verifiability in Generative Search Engines (2023)
- Enabling Large Language Models to Generate Text with Citations (2023)
- AI Answer Engine Citation Behavior / GEO-16 (2025)
- C-SEO Bench (2025)
- Ranking Manipulation for Conversational Search Engines (2024)
- SAGEO Arena (2026)
- Diagnosing and Repairing Citation Failures in GEO (2026)

## Delta Pass (2026-03-24)

One additional forward scan was run on 2026-03-24 using arXiv query expansion around GEO/SAGEO/citation-failure terms. The goal was to find only high-signal additions without expanding project scope.

| Candidate | Quality | Decision | Why (for this project) | Source |
|---|---|---|---|---|
| AgenticGEO: A Self-Evolving Agentic System for GEO (2603.20213) | Medium | Monitor | Relevant method paper, but still preprint-only and likely high implementation complexity for this codebase. | [arXiv](https://arxiv.org/abs/2603.20213) |
| Citation Failure: Definition, Analysis and Efficient Mitigation (2510.20303) | Medium-High | **Adopt for references** | Strongly aligned with our citation-quality gap (failure modes and mitigation), even though not GEO-specific. Good evidence to cite in docs/reports. | [arXiv](https://arxiv.org/abs/2510.20303) |
| E-GEO: A Testbed for GEO in E-Commerce (2511.20867) | Medium | Monitor | Useful benchmark contribution, but domain-specific to e-commerce and not an obvious quick win for current generalized analyzer. | [arXiv](https://arxiv.org/abs/2511.20867) |
| IF-GEO: Conflict-Aware Instruction Fusion (2601.13938) | Medium | Monitor | Interesting multi-query optimization method, but optimization-heavy and not a clear low-complexity improvement for current repo. | [arXiv](https://arxiv.org/abs/2601.13938) |
| MGEO: Rank Manipulation for Vision-Language Rankers (2601.12263) | Medium | Monitor (robustness) | Important robustness signal for multimodal ranking systems; not directly actionable for current feature set. | [arXiv](https://arxiv.org/abs/2601.12263) |
| Algorithmic Trust and Compliance for UK iGaming (2603.12282) | Low-Medium | Ignore for now | Vertical case study/report framing; limited transferability to core GEO analyzer logic. | [arXiv](https://arxiv.org/abs/2603.12282) |
| Pinterest GEO VLM+Agent Framework (2602.02961) | Low-Medium | Ignore for now | Product/company-specific framework and growth framing; low generalizability for lightweight core improvements. | [arXiv](https://arxiv.org/abs/2602.02961) |
| Discovery Gap in LLM Organic Discovery Queries (2601.00912) | Low-Medium | Monitor (fairness context) | Useful directional signal on exposure gaps, but limited methodological depth for immediate adoption. | [arXiv](https://arxiv.org/abs/2601.00912) |

### Actionable Outcome From This Pass

- Keep the project architecture as-is.
- Only one immediate research update is justified: reference `Citation Failure` (2510.20303) as supporting evidence when discussing citation quality limitations.
- No new metrics or subsystems are recommended from this pass.
