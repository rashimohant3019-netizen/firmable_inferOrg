# Firmable Org Chart Inference — Recall Improvement

This revision improves reporting-line inference by extracting **function-specific sub-team labels** instead of grouping unrelated teams into broad track categories.

## Main change

Previously, `Enterprise` and `Mid-Market` both mapped to `sales_segment`; `Core Product` and `Growth & Onboarding` both mapped to `product_track`. Employees in these teams therefore received equal scores for different managers and were unnecessarily abstained.

The updated parser distinguishes:

- Engineering: Platform, Product, Core Systems
- Data & AI: Data Platform, Analytics & BI, Applied AI
- Security: Cloud Security, SecOps & IAM, AppSec
- Sales & RevOps: Enterprise, Mid-Market, APAC & EMEA
- Marketing: Demand Gen, Product Marketing, Brand & Lifecycle
- Product: Core Product, Growth & Onboarding, Integrations
- Finance & Ops: Revenue Ops, Strategic Finance, Business Ops

Track extraction is function-aware, so a word such as `Product` is interpreted in the context of Engineering vs Product teams. Unresolved peer ties still abstain.

## Benchmark (seed 42, 500 companies, 109,955 employees)

| Mode | Previous precision | New precision | Previous recall | New recall |
|---|---:|---:|---:|---:|
| High-Precision / Strict | 97.8% | **98.3%** | 44.1% | **71.4%** |
| Best-Effort | 86.9% | **90.4%** | 70.0% | **80.6%** |

These are synthetic benchmark results, not real-world accuracy guarantees. Precision/recall should also be checked on additional generator seeds and held-out companies before making generalization claims.

## Run locally

```bash
python generator.py
python infer_org.py --data-dir data
python app.py
```

Open `http://127.0.0.1:8000`.

## Tests

```bash
python -m unittest -v
```

## Deployment

Keep the existing sharded data format. For Render, generate data during build:

```bash
python generator.py && python infer_org.py --data-dir data
```

Start command:

```bash
python app.py
```

The app and API structure are unchanged; only inference logic, track metadata and the benchmark outputs are updated.
