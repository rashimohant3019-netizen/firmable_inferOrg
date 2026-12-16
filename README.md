# Firmable Org Chart Inference — Updated Take-Home Version

A deterministic, rule-based org-chart inference demo. It deliberately abstains when the available evidence cannot distinguish a reporting line.

## Run locally

```bash
python generator.py
python infer_org.py --data-dir data
python app.py
```

Open `http://127.0.0.1:8000`.

## Dataset

`generator.py` creates 500 synthetic companies (at least 100 employees each), noisy employee records, and a separate hidden ground-truth mapping. Ground truth is used only for evaluation.

## Inference updates in v2.3

- **Exact specialization matching:** distinguishes sub-teams such as Enterprise vs Mid-Market, Platform vs Core Systems, and Applied AI vs Analytics & BI. The prior broad track buckets incorrectly treated different sub-teams as identical, producing false peer-manager ties.
- **Known IC abbreviations:** recognizes common titles such as SWE, DE, AE, Sec Eng, and Prod Analyst as individual-contributor roles. Unrecognized titles remain unknown and are not silently treated as ICs.
- **Expanded C-suite parsing:** recognizes CDO, CPO, CMO, CRO, CIO, CHRO and their expanded titles as senior functional leaders.
- **Conservative abstention remains:** if the employee has no sub-team signal and multiple equivalent managers remain, the engine abstains instead of guessing.
- Confidence remains an evidence-strength index, not a calibrated probability.

## Tests

```bash
python -m unittest -v
```

## Evaluation caveat

On the included deterministic synthetic dataset (seed 42; 500 companies; 110,517 employee records), v2.3 achieved:

| Mode | Precision | Recall | F1 | Coverage |
|---|---:|---:|---:|---:|
| High-Precision | 97.3% | 61.3% | 75.2% | 61.7% |
| Best-Effort | 94.3% | 62.6% | 75.3% | 63.7% |

These are synthetic benchmark results, not real-world accuracy estimates. Re-run with alternate seeds and held-out company cohorts before making generalization claims. The evaluation currently counts ambiguous ground-truth rows in recall; abstentions on those rows are intentional and should be interpreted separately.

## Render

Build command:

```bash
python generator.py && python infer_org.py --data-dir data
```

Start command:

```bash
python app.py
```

Health check path: `/health`.
