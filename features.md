# Out-of-the-box product ideas implemented

## 1. Evidence-first decision audit

A reporting-line prediction should be reviewable, not just displayed. The app now exposes the top candidate set, score, and reason codes for each employee. Reviewers can compare candidates and copy a compact decision summary.

## 2. Human-in-the-loop review workflow

Abstentions are treated as actionable work rather than hidden failures. The unresolved list remains searchable/filterable, and reviewers can export a CSV queue containing employee details, abstention reason, candidate IDs, top score, and score margin.

## 3. Org-design signal panel

The app derives lightweight review prompts from the inferred graph:

- Potentially high spans of control (12+ inferred direct reports).
- Functions with at least 20% unresolved employees and at least 8 records.
- Leadership-level profiles with no accepted direct reports.

These thresholds are heuristics. They should be configurable and validated with domain experts before being used operationally.

## 4. Synthetic data observability

The generator records a per-company quality profile: changed titles, missing departments, misclassified departments, missing locations, and missing tenure. The app shows these rates so a reviewer can understand the difficulty of the input before interpreting the inference results.

This metadata is generated from the source perturbations and is deliberately not passed to the inference engine. It is diagnostic metadata, not a shortcut or hidden feature.

## Why this is a good fit for the task

The ideas make the data, inference, and development decisions visible. They add a review workflow around uncertainty, instead of forcing a complete org chart or claiming that an opaque model knows the true reporting structure.
