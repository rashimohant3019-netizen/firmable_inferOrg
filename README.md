# Firmable Org Chart Inference — v2.3

This revision focuses on recoverable abstentions caused by inconsistent department labels and overlapping security sub-team extraction.

## Changes
- Specific, recognizable job titles now override stale/misclassified department labels. The department remains the fallback when a title does not identify a function.
- Recognizes common abbreviated titles including `Sec Eng`, `DE`, and `Growth Marketer` when department data is missing or incorrect.
- `SecOps Manager - Cloud Security` no longer receives a false `SecOps & IAM` track merely because `SecOps` appears in the job-family prefix.
- Keeps abstention for genuinely indistinguishable candidates. No arbitrary tie-breaking was added.
- Preserves the existing app and sharded JSON output structure.

## Run locally
```bash
python generator.py
python infer_org.py --data-dir data
python app.py
```

## Tests
```bash
python -m unittest -v
```

## Benchmark
The v2.3 comparison in the accompanying handoff was run on the same 500-company, 110,517-employee synthetic dataset and seed as v2.2. Confidence is an evidence-strength index, not a calibrated probability. Synthetic benchmark results should be validated on additional seeds and held-out companies before being generalized.
