# Org Chart Inference Explorer

Precision-first organizational chart inference engine and interactive web explorer built with zero external dependencies.

## Features
- Dual Modes (infer_org.py): Toggle between High-Precision (strict) and Best-Effort (best_effort) inference with explicit abstention on ambiguous titles and peer ties.
- Interactive Explorer (app.py): Switch companies, filter by function or search query, inspect employee confidence and rationale, view abstained leads, and export filtered results as CSV.
- Architectural Rationale (DECISIONS.md): Documents trade-offs around explicit abstention, dual modes, deterministic sub-track scoring, and zero external dependencies.

## Run Locally
Run:
  python infer_org.py
  python app.py
Then open http://127.0.0.1:8000 in your browser.
