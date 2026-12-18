# Firmable Org Chart Inference — Evidence-First Review Workbench

A deterministic, explainable org-chart inference prototype that reconstructs likely reporting relationships from flat employee-directory records. The system is designed for noisy inputs: it ranks plausible manager candidates, validates the resulting hierarchy, and abstains when the available evidence is insufficient or ambiguous.

The application combines an inference pipeline with an interactive review workbench. Users can explore a company's inferred hierarchy, inspect why a relationship was proposed, identify unresolved cases, and examine data-quality and organizational signals.

## Project Highlights

- **Explainable manager inference:** Uses job titles, seniority, department/function context, and specialization tracks to identify plausible reporting relationships.
- **Strict and best-effort modes:** Offers a precision-oriented mode and a higher-coverage mode, making the trade-off explicit.
- **Evidence-based decisions:** Exposes candidate manager scores, score margins, and reason codes instead of hiding the decision process.
- **Explicit abstention:** Leaves relationships unresolved when the evidence is weak or ambiguous rather than forcing a potentially incorrect manager assignment.
- **Graph validation:** Checks the inferred hierarchy for structural issues, including cycles and invalid seniority relationships.
- **Human-review workflow:** Allows unresolved cases to be exported as a CSV for investigation.
- **Input data-quality diagnostics:** Reports synthetic data imperfections separately from the inference features.
- **Org-design review signals:** Surfaces heuristic patterns in the inferred hierarchy that may warrant human investigation.

## How It Works

The workflow has three main stages:

1. **Generate employee-directory data.** The generator creates synthetic companies and employee records, including job titles, departments, functions, locations, tenure, and controlled data imperfections. It also creates ground-truth reporting relationships for evaluation.
2. **Infer and validate reporting relationships.** The inference engine parses employee attributes, identifies eligible manager candidates, scores the available evidence, selects relationships where appropriate, and validates the resulting graph. It supports strict and best-effort inference modes.
3. **Explore and review the results.** The application loads a selected company's inferred hierarchy and provides employee search, unresolved-case inspection, decision evidence, data-quality metrics, and review-oriented organizational signals.

## Explainability, Data Quality & Human Review

The project goes beyond producing a hierarchy. It is designed to make inferred reporting relationships transparent, reviewable, and useful for further investigation. Employee directories can contain inconsistent titles, missing department information, and ambiguous leadership structures. The application therefore exposes evidence and uncertainty rather than treating every inferred relationship as ground truth.

### 1. Decision Audit & Evidence

When a user selects an employee, the application displays up to three eligible manager candidates with their evidence scores and supporting reason codes. It also shows the score margin between the leading candidates and provides a copyable decision summary.

The audit view helps answer questions such as:
- Which manager candidates were considered?
- What evidence contributed to each candidate's score?
- How close was the leading candidate to the next alternative?
- Why might a relationship need further review?

**Design decision:** Candidate scores are evidence-strength indices, not calibrated probabilities. Showing the candidates, reasons, and score margin makes uncertainty visible without implying statistical probability calibration.

### 2. Human-Review Queue

Some employees cannot be assigned a reliable manager from the available information. The inference engine can abstain when the evidence is insufficient or ambiguous. The application allows unresolved employees to be exported to CSV with relevant review context, including:
- Employee identifier, name, title, and function.
- Abstention or unresolved reason.
- Top candidate score and score margin, when available.
- Candidate manager identifiers, when available.

**Design decision:** Ambiguous relationships should remain visible for human review rather than being forced into the graph. This helps prevent uncertain predictions from being mistaken for confirmed reporting lines.

### 3. Input Data-Quality Profile

The synthetic data generator introduces controlled imperfections to represent challenges that can occur in employee directories. For each company, it records counts and percentages for:
- Changed or noisy job titles.
- Missing department information.
- Misclassified department information.
- Missing employee locations.
- Missing tenure information.

The application displays these metrics as an input data-quality profile.

**Design decision:** Data-quality metadata is diagnostic only and is not passed into the inference logic. Keeping it separate prevents the inference engine from using generator-side quality labels as shortcuts and allows users to interpret results in the context of the input data.

### 4. Org-Design Signals

The application surfaces heuristic signals from the inferred hierarchy to help users identify patterns that may deserve closer inspection. Current signals include:
- **Potentially high span of control:** Managers or senior profiles with a large number of inferred direct reports.
- **Function-level review opportunity:** Functions with a relatively high proportion of unresolved employees.
- **Leadership profiles without inferred reports:** Senior profiles that currently have no inferred direct reports.

These signals are review prompts, not definitive organizational diagnoses. They do not establish that a team is incorrectly structured or that a manager has an inappropriate number of reports.

**Design decision:** The signals are intentionally lightweight and interpretable. They help prioritize investigation without presenting simple graph heuristics as authoritative organizational conclusions.

### 5. Explainability-First Architecture

The enhancements preserve the deterministic inference engine and do not introduce an external LLM or AI API dependency. The design prioritizes:
- Reproducible inference results.
- Transparent evidence and reason codes.
- Explicit abstention when evidence is weak.
- Human oversight for ambiguous decisions.
- Separation of diagnostic metadata from inference inputs.
- Lightweight analysis of the inferred graph for review signals.

The goal is not simply to predict reporting relationships, but to provide an auditable workflow in which users can inspect, challenge, and review the output.

## Repository Structure

```text
.
├── app.py                 # Web application and interactive review interface
├── generator.py           # Synthetic company and employee data generator
├── infer_org.py           # Deterministic org-chart inference and graph validation
├── evaluate.py            # Leakage-safe evaluation and metrics
├── test_infer_org.py      # Automated tests for inference and evaluation behavior
├── data/                  # Generated input data and inference outputs (created locally)
└── README.md              # Project documentation
```

## Requirements

- Python 3.10 or newer.
- The application and pipeline use the Python standard library; no external LLM API is required.

## Run Locally

Run the following commands from the project root:

```bash
python generator.py --num-companies 500 --out-dir data --seed 42
python infer_org.py --data-dir data
python app.py
```

Then open [http://localhost:8000](http://localhost:8000).

Regenerate the dataset after updating `generator.py` so that the per-company data-quality metadata is included in `data/companies.json` and displayed by the application. The inference command should be run after generating the input data to create the inferred company shards and index.

## API

The application exposes the following endpoints:

- `GET /api/meta` — returns dataset and inference-mode metadata.
- `GET /api/companies` — returns the available company list.
- `GET /api/companies/{company_id}/org?mode=strict|best_effort&department=all&search=` — returns the selected company's inferred organization data, including unresolved employees and candidate evidence.

## Tests

Run the test suite from the project root:

```bash
python -m unittest discover -v
```

The included tests cover title parsing, specialization separation, candidate selection, abstention behavior, evaluation splitting, exact-parent metrics, and graph integrity.

## Evaluation & Limitations

- The inference engine is deterministic and rule-based; it does not call an LLM or external AI API.
- Candidate scores are evidence-strength indices, not calibrated probabilities.
- Strict mode prioritizes precision, while best-effort mode aims for greater coverage.
- Evaluation uses synthetic ground truth and company-level data splits to reduce company-level leakage between training/tuning and evaluation partitions.
- Synthetic benchmark performance is not a guarantee of performance on real employee directories.
- Real-world titles, reporting structures, matrix organizations, interim roles, and cross-functional relationships may not follow the assumptions represented in synthetic data.
- Org-design signals are heuristic prompts for human review, not assertions that a manager or team is incorrectly structured.
- Human review remains important when source data is incomplete or multiple manager candidates have similar evidence.

## Deployment

Configure the hosting platform to install or select Python 3.10+, generate the dataset, run inference, and then start the web application. The start command is:

```bash
python app.py
```

The server uses the `PORT` environment variable when supplied by the hosting platform and binds to `0.0.0.0` by default.

## Future Improvements

Potential next steps include evaluating against a manually reviewed real-world sample, calibrating scores using labeled validation data, adding review feedback to measure and improve inference quality, and supporting more complex organizational structures such as matrix reporting. These should be introduced only when suitable data and evaluation criteria are available.
