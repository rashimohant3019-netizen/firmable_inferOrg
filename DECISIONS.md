# Architectural Decision Record (ADR)

## ADR-001: Precision-First Inference with Explicit Abstention
- False-positive reporting lines hurt GTM targeting and org mapping more than missing edges.
- Explicit abstention (`abstained`) with reason codes (`peer_manager_tie`, `low_confidence`, `ambiguous_role_title`) keeps high-precision mode reliable and surfaces review items clearly.

## ADR-002: Dual Inference Modes (`strict` vs. `best_effort`)
- `strict` prioritizes accuracy (`min_score = 0.84`, `min_margin = 0.08`) for precision-critical workflows.
- `best_effort` relaxes thresholds (`min_score = 0.65`, `min_margin = 0.01`) for broader graph coverage when higher recall is desired.

## ADR-003: Deterministic Scoring + Sub-Track Matching
- Combines function/seniority normalization, seniority-gap scoring, and sub-track keyword matching (`Platform`, `Analytics & BI`, `Cloud Security`, etc.) for auditable, fast, predictable results without black-box overhead.

## ADR-004: Zero-Dependency Stack
- Uses Python standard library (`ThreadingHTTPServer`, `csv`, `json`) and vanilla JS so it runs anywhere with zero external package setup.
