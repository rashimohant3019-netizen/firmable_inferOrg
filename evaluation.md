# Org Chart Inference — Evaluation Report

## Executive summary

The inference engine was evaluated on four independently generated synthetic datasets (generation seeds **42, 43, 44 and 45**), each containing **500 companies**. Each dataset was split by company into 300 training, 100 validation and 100 held-out test companies. The same inference rules and thresholds were used for every seed.

On the combined four-seed held-out test results:

- **Strict mode:** mean precision **99.1%**, recall **72.4%**, F1 **83.7%**, coverage **72.8%**.
- **Best-effort mode:** mean precision **93.7%**, recall **75.5%**, F1 **83.6%**, coverage **80.2%**.
- **Detected graph cycles:** zero in all four seeds and both modes.

These results indicate a consistent precision/coverage trade-off on the generated benchmark. They do **not** establish real-world accuracy.

## Dataset and protocol

| Generation seed | Companies | Employee records |
|---:|---:|---:|
| 42 | 500 | 110,517 |
| 43 | 500 | 110,951 |
| 44 | 500 | 108,511 |
| 45 | 500 | 108,874 |
| **Total** | **2,000** | **438,853** |

For each generated dataset:

- 60% of companies (300) are assigned to train.
- 20% (100) are assigned to validation.
- 20% (100) are assigned to test.
- Splitting is performed on sorted company IDs after a deterministic shuffle using split seed `20261217`.
- Employees from a given company remain in one partition; the split is not performed at employee level.
- Both `strict` and `best_effort` modes are evaluated on all three partitions.
- The multi-seed summary reports the held-out test metrics across the four generation seeds.

The inference rules and thresholds are held fixed across all runs. The generator seed changes the synthetic dataset; it does not train or tune the inference engine.

## Held-out test results across seeds

Values below are the mean and population standard deviation across the four seed-specific test scores. Metrics are calculated separately within each seed's 100-company test partition, then summarized across seeds.

| Metric | Strict | Best effort |
|---|---:|---:|
| Precision | **99.1% ± 0.1 pp** | **93.7% ± 0.7 pp** |
| Recall | 72.4% ± 2.3 pp | 75.5% ± 2.2 pp |
| F1 | 83.7% ± 1.5 pp | 83.6% ± 1.6 pp |
| Coverage | 72.8% ± 2.2 pp | 80.2% ± 1.8 pp |
| Non-ambiguous recall | 98.8% ± 0.2 pp | 98.9% ± 0.2 pp |
| Detected cycles | 0 in every seed | 0 in every seed |

`pp` means percentage points. The raw per-seed values are provided in `evaluation_multiseed/multi_seed_test_metrics.csv`; the full aggregate and per-seed data are in `evaluation_multiseed/multi_seed_summary.json`.

### Per-seed held-out test scores

| Seed | Mode | Precision | Recall | F1 | Coverage | Non-ambiguous recall | Cycles |
|---:|---|---:|---:|---:|---:|---:|---:|
| 42 | Strict | 98.84% | 70.10% | 82.03% | 70.60% | 98.46% | 0 |
| 42 | Best effort | 93.20% | 73.30% | 82.06% | 78.29% | 98.50% | 0 |
| 43 | Strict | 99.12% | 70.59% | 82.46% | 70.92% | 98.82% | 0 |
| 43 | Best effort | 92.83% | 73.89% | 82.28% | 79.26% | 98.88% | 0 |
| 44 | Strict | 99.13% | 73.17% | 84.20% | 73.49% | 99.09% | 0 |
| 44 | Best effort | 94.29% | 76.12% | 84.24% | 80.37% | 99.09% | 0 |
| 45 | Strict | 99.14% | 75.76% | 85.89% | 76.06% | 98.96% | 0 |
| 45 | Best effort | 94.45% | 78.78% | 85.91% | 83.03% | 98.98% | 0 |

## Metric definitions

- **Precision:** correctly inferred manager edges divided by all inferred manager edges (`TP / (TP + FP)`).
- **Recall:** correctly inferred manager edges divided by all ground-truth non-root manager edges (`TP / (TP + FN)`). A missed edge, including an abstention on a true non-root relationship, contributes to a false negative.
- **F1:** harmonic mean of precision and recall.
- **Coverage:** employees receiving a predicted manager edge divided by all employees in the evaluated partition. It measures how many employees receive an assignment, not whether those assignments are correct.
- **Non-ambiguous recall:** recall calculated only against ground-truth edges that the synthetic generator labels non-ambiguous. The meaning depends on the generator's ambiguity labels.
- **Cycles:** count of detected directed cycles in the inferred manager graph. Zero cycles is a structural-integrity result, not a measure of relationship correctness.

The evaluator also records macro-company precision/recall, metrics by function and seniority, ambiguous-edge abstention rate, abstention reasons, root counts, self-edges, missing manager references and seniority diagnostics. These are retained in each seed's `evaluation_report.json`.

## Interpretation and engineering trade-offs

### Strict mode

Strict mode achieves the strongest precision (99.1% mean) while assigning managers to a smaller share of employees (72.8% mean coverage). This is appropriate when an incorrect reporting line is more costly than leaving a relationship unresolved.

### Best-effort mode

Best-effort mode increases mean coverage to 80.2% and mean recall to 75.5%, while mean precision falls to 93.7%. It is useful when users prefer a more complete draft hierarchy and can review less-certain assignments.

### Stability across generated datasets

The four seeds show relatively small variation in precision and F1. Recall and coverage vary more than precision, which is consistent with the inference engine making different numbers of assignments as the generated company structures and ambiguity cases change. The results support repeatability across these generator seeds, not broad statistical guarantees about real organizations.

### Why recall is lower than precision

The engine is intentionally designed to abstain when titles are ambiguous or candidate managers are too close in score. Those abstentions reduce false positives but also leave some true manager edges unassigned, reducing recall. This is a deliberate precision/coverage trade-off rather than evidence that every missed edge is necessarily an algorithmic defect. Error analysis is needed to distinguish appropriate abstentions from avoidable misses.

## Tests and structural checks

The user-run command `python -m unittest -v test_infer_org.py` completed with **15 tests passing**. Across the four reported test runs, the graph cycle count was zero in both inference modes. The reports also include additional graph diagnostics; consult the per-seed JSON files before making broader claims about every structural invariant.

## Limitations and threats to validity

1. **Synthetic-to-real gap:** generated companies, titles, noise patterns and org structures may not represent real company directories.
2. **Generator-defined ambiguity:** non-ambiguous recall is conditional on labels created by the same synthetic generator and should not be treated as a real-world ambiguity benchmark.
3. **No probability calibration:** inference confidence is an evidence-strength index, not a calibrated probability of correctness.
4. **Limited seed count:** four seeds provide a useful robustness check but are not enough to characterize every possible data distribution.
5. **Company-level split is not external validation:** it reduces within-company leakage in this benchmark, but all partitions still come from the same synthetic generation process.
6. **Ground-truth assumptions:** evaluation assumes the generator's labelled manager relationship is the target relationship; real organizations can have matrix, dotted-line, interim and changing reporting structures.

## Recommended next work

Before changing inference thresholds, inspect false positives, false negatives and abstentions from held-out companies. Categorize errors by title ambiguity, function/track mismatch, seniority, company archetype and competing manager candidates. Use validation data to test targeted rule changes, then rerun the untouched test protocol. For a stronger claim about practical performance, obtain appropriately permissioned real-world labelled examples and evaluate them separately.

## Reproduction

From the repository root:

```bash
python -m unittest -v test_infer_org.py
python evaluate.py --multi-seed --seeds 42 43 44 45 --num-companies 500 --output-dir evaluation_multiseed
```

Expected artifacts:

```text
evaluation_multiseed/
  seed_42/data/evaluation_report.json
  seed_43/data/evaluation_report.json
  seed_44/data/evaluation_report.json
  seed_45/data/evaluation_report.json
  multi_seed_summary.json
  multi_seed_test_metrics.csv
```
