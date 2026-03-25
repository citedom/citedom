# Conservative Research Posture

Reviewed on 2026-03-25 (UTC).

## Principle

Research should act as a constraint on claims, not a driver of feature growth.

This project is an analyzer with research-backed heuristics. It should not drift into becoming:

- a full experimental GEO lab
- a benchmark runner
- an agentic optimizer
- an engine-specific tuning system

## How New Research Should Be Used

Use new papers in only three ways:

1. `Correct`
   Fix claims that are overstated, outdated, or too certain.

2. `Clarify`
   Add caveats where papers disagree or where evidence is still preprint-only.

3. `Prioritize`
   Slightly reorder existing recommendations if newer evidence shows some signals matter more than others.

## What To Avoid

Most "interesting" research should not change the product. In particular, avoid:

- new metric families
- new benchmark infrastructure
- new optimization loops
- engine-specific tuning logic
- agentic rewriting systems

Those are the most direct path to bloating the codebase.

## Where Research Can Land Safely

Only adopt changes that fit existing seams:

- `README.md`: wording, evidence maturity, source quality
- `src/geo_optimizer/report.py`: recommendation phrasing, citations, evidence notes
- prompts: small wording corrections, not new workflows
- tests: only enough to lock in corrected behavior

## Adoption Test

A paper should change this repository only if all of these are true:

- It is directly about citation, retrieval, ranking, or answer-engine behavior.
- It improves confidence in an existing recommendation or weakens one.
- The change can be expressed as a small doc/report/prompt patch.
- The repository remains understandable without reading the new paper.

This is why papers like `Citation Failure` are worth adopting for references, while papers like `AgenticGEO` are not obvious fits.

## Practical Rule

The goal is not to make the project more advanced. The goal is to make it:

- more honest
- slightly sharper
- still lightweight

That is the highest-ROI research posture for this repository.

## Operating Cadence

If research continues, use this cadence:

- run one monthly research pass
- append `adopt / monitor / ignore`
- only ship patches that reduce overclaiming or tighten recommendation wording

This keeps the project scientifically better without changing what it is.
