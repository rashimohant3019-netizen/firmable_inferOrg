# Firmable Org Chart Inference — Updated Take-Home Version

A deterministic, conservative, rule-based employee-to-manager inference demo.

## Run locally

```bash
python generator.py
python infer_org.py --data-dir data
python app.py
```

Open `http://127.0.0.1:8000`. The server binds to `0.0.0.0` and uses Render's `PORT` environment variable when deployed.

## Dataset guarantees

`generator.py` creates 500 companies with at least 100 employees each, noisy employee records, and a separate ground-truth mapping. It adds title variation, missing department/location/tenure fields, and a small rate of stale department labels. Ground truth remains separate from inference inputs.

## Inference changes in v2.2

- Unknown titles are no longer silently classified as individual contributors; uncertain employees are abstained.
- Department/title conflicts are treated as ambiguous and excluded from function-specific matching.
- Same-location and tenure bonuses have been removed as they are weak evidence of reporting authority.
- Cross-functional fallback is restricted to the CEO/root boundary rather than another function's VP.
- Candidate score details and margins are included in API output.
- Graph validation prevents cycles and invalid seniority inversions.
- Confidence is an evidence-strength index, not a calibrated probability.

Strict mode is the default. Best-effort remains available for comparison.

## Memory-conscious deployment

Inference exports a compact `data/inferred_org_index.json` and one JSON shard per company under `data/inferred_org_by_company/`. The app loads only metadata at startup and caches at most two company shards.

Render build command (if data is generated during deploy):

```bash
python generator.py && python infer_org.py --data-dir data
```

Start command:

```bash
python app.py
```

Health check path: `/health`.

## Tests

```bash
python -m unittest -v
```

## Evaluation note

The included evaluation is on synthetic data generated from known hidden manager links. Do not describe the score field as a probability. Re-run with alternate generation seeds and hold out whole companies when reporting generalization performance. Synthetic benchmark metrics do not establish real-world accuracy.
