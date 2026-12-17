"""Leakage-safe evaluation for the Firmable org-chart inference take-home.

Splits whole companies (never employees) into deterministic 60/20/20 partitions.
The held-out test set is evaluation-only; do not tune rules against it.
"""
from __future__ import annotations
import argparse, csv, json, random, tempfile
from collections import defaultdict
from pathlib import Path
from statistics import mean, pstdev
from infer_org import MODES, infer_company_mode

SEED = 20261217


def load_data(data_dir: str):
    base = Path(data_dir)
    companies = json.loads((base / "companies.json").read_text(encoding="utf-8"))
    with (base / "employees_noisy.csv").open(encoding="utf-8", newline="") as f:
        noisy = list(csv.DictReader(f))
    with (base / "ground_truth.csv").open(encoding="utf-8", newline="") as f:
        truth = {r["employee_id"]: r for r in csv.DictReader(f)}
    by_company = defaultdict(list)
    truth_by_company = defaultdict(dict)
    for row in noisy:
        by_company[row["company_id"]].append(row)
    for emp_id, row in truth.items():
        truth_by_company[row["company_id"]][emp_id] = row
    return companies, by_company, truth_by_company


def company_splits(company_ids: list[str], seed: int = SEED):
    ids = sorted(company_ids)
    random.Random(seed).shuffle(ids)
    n = len(ids)
    n_train, n_val = int(n * .60), int(n * .20)
    return {"train": ids[:n_train], "validation": ids[n_train:n_train+n_val], "test": ids[n_train+n_val:]}


def graph_diagnostics(predictions: dict[str, dict], rows: list[dict], truth: dict[str, dict]):
    row_by_id = {r["employee_id"]: r for r in rows}
    parent = {eid: p.get("pred_manager_id", "") for eid, p in predictions.items() if p.get("pred_manager_id")}
    self_edges = sum(eid == pid for eid, pid in parent.items())
    missing_parent = sum(pid not in row_by_id for pid in parent.values())
    seniority_violations = 0
    # Reuse ground-truth seniority only for diagnostics on the synthetic labelled set.
    for eid, pid in parent.items():
        e, m = truth.get(eid, {}), truth.get(pid, {})
        try:
            if int(m.get("true_seniority", 0)) <= int(e.get("true_seniority", 0)):
                seniority_violations += 1
        except (TypeError, ValueError):
            pass
    cycles = 0
    globally_seen = set()
    for start in parent:
        if start in globally_seen:
            continue
        path, cursor = set(), start
        while cursor and cursor in parent and cursor not in path and cursor not in globally_seen:
            path.add(cursor)
            cursor = parent[cursor]
        if cursor in path:
            cycles += 1
        globally_seen.update(path)
    roots = sum(1 for eid, p in predictions.items() if p.get("status") == "root")
    return {"accepted_edges": len(parent), "roots": roots, "self_reporting_edges": self_edges,
            "missing_manager_references": missing_parent, "cycles": cycles,
            "seniority_violations_against_ground_truth": seniority_violations}


def score_partition(company_ids, by_company, truth_by_company, company_meta, mode):
    tp = fp = fn = 0
    nonamb_tp = nonamb_fp = nonamb_fn = 0
    ambiguous_total = ambiguous_abstained = 0
    by_function = defaultdict(lambda: [0, 0, 0])
    by_seniority = defaultdict(lambda: [0, 0, 0])
    per_company = []
    reason_counts = defaultdict(int)
    graph_total = defaultdict(int)
    total_people = 0

    for cid in company_ids:
        rows, truth = by_company[cid], truth_by_company[cid]
        preds = {p["employee_id"]: p for p in infer_company_mode(rows, mode)}
        c_tp = c_fp = c_fn = 0
        for eid, t in truth.items():
            p = preds.get(eid, {})
            actual, predicted = str(t.get("true_manager_id", "")).strip(), str(p.get("pred_manager_id", "")).strip()
            ambiguous = str(t.get("is_ambiguous", "false")).lower() == "true"
            fn_name = t.get("true_function", "Unknown")
            seniority = str(t.get("true_seniority", "unknown"))
            if ambiguous:
                ambiguous_total += 1
                if not predicted:
                    ambiguous_abstained += 1
            if p.get("status") == "abstained":
                reason_counts[p.get("reason", "unspecified_abstention")] += 1
            if not actual:
                continue
            if predicted == actual:
                tp += 1; c_tp += 1
                by_function[fn_name][0] += 1; by_seniority[seniority][0] += 1
                if not ambiguous: nonamb_tp += 1
            elif predicted:
                fp += 1; fn += 1; c_fp += 1; c_fn += 1
                by_function[fn_name][1] += 1; by_function[fn_name][2] += 1
                by_seniority[seniority][1] += 1; by_seniority[seniority][2] += 1
                if not ambiguous: nonamb_fp += 1; nonamb_fn += 1
            else:
                fn += 1; c_fn += 1
                by_function[fn_name][2] += 1; by_seniority[seniority][2] += 1
                if not ambiguous: nonamb_fn += 1
        total_people += len(truth)
        per_company.append({"company_id": cid, "archetype": company_meta[cid].get("archetype", "unknown"),
                            "tp": c_tp, "fp": c_fp, "fn": c_fn,
                            "precision": c_tp/(c_tp+c_fp) if c_tp+c_fp else None,
                            "recall": c_tp/(c_tp+c_fn) if c_tp+c_fn else None})
        gd = graph_diagnostics(preds, rows, truth)
        for key, value in gd.items(): graph_total[key] += value

    def prf(a, b, c):
        precision = a/(a+b) if a+b else 0.0
        recall = a/(a+c) if a+c else 0.0
        f1 = 2*precision*recall/(precision+recall) if precision+recall else 0.0
        return {"precision": round(precision, 4), "recall": round(recall, 4), "f1": round(f1, 4), "tp": a, "fp": b, "fn": c}
    macro_p = [x["precision"] for x in per_company if x["precision"] is not None]
    macro_r = [x["recall"] for x in per_company if x["recall"] is not None]
    def group_metrics(groups):
        return {k: prf(*v) for k, v in sorted(groups.items())}
    return {
        "companies": len(company_ids), "employees": total_people,
        "micro": prf(tp, fp, fn),
        "macro_company": {"precision": round(mean(macro_p),4) if macro_p else 0,
                          "recall": round(mean(macro_r),4) if macro_r else 0},
        "non_ambiguous_only": prf(nonamb_tp, nonamb_fp, nonamb_fn),
        "coverage": round((tp+fp)/total_people,4) if total_people else 0,
        "ambiguous_abstention_rate": round(ambiguous_abstained/ambiguous_total,4) if ambiguous_total else None,
        "by_function": group_metrics(by_function), "by_seniority": group_metrics(by_seniority),
        "abstention_reasons": dict(sorted(reason_counts.items())),
        "graph_integrity": dict(graph_total),
        "exact_parent_accuracy_assigned": round(tp/(tp+fp),4) if tp+fp else 0,
        "exact_parent_accuracy_all_nonroot": round(tp/(tp+fn),4) if tp+fn else 0,
    }


def run(data_dir="data", output=None, split_seed: int = SEED):
    companies, by_company, truth_by_company = load_data(data_dir)
    meta = {c["company_id"]: c for c in companies}
    splits = company_splits(list(by_company), seed=split_seed)
    report = {"split_seed": split_seed, "split_policy": "whole-company 60/20/20; deterministic; no employee-level leakage",
              "splits": {k: {"company_count": len(v), "company_ids": v} for k,v in splits.items()}, "modes": {}}
    for mode in MODES:
        report["modes"][mode] = {part: score_partition(ids, by_company, truth_by_company, meta, mode)
                                  for part, ids in splits.items()}
    out = Path(output or Path(data_dir)/"evaluation_report.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"Saved leakage-safe evaluation report: {out}")
    for mode, parts in report["modes"].items():
        print(f"\n{mode}")
        for part in ("train", "validation", "test"):
            m = parts[part]
            print(f" {part:10s} companies={m['companies']:3d} P={m['micro']['precision']:.3f} R={m['micro']['recall']:.3f} F1={m['micro']['f1']:.3f} coverage={m['coverage']:.1%} non-ambig-R={m['non_ambiguous_only']['recall']:.3f} cycles={m['graph_integrity']['cycles']}")
    return report

def run_multi_seed(seeds, output_dir="evaluation_multiseed", num_companies=500, split_seed=SEED):
    """Generate independent datasets, evaluate each, and summarize held-out test metrics.

    Inference thresholds/rules are never changed. Each seed gets a fresh dataset and
    its own deterministic company-level split. Per-seed reports are retained.
    """
    from generator import main as generate_dataset

    output_root = Path(output_dir)
    output_root.mkdir(parents=True, exist_ok=True)
    reports = []
    for seed in seeds:
        seed_dir = output_root / f"seed_{seed}" / "data"
        seed_dir.mkdir(parents=True, exist_ok=True)
        generate_dataset(num_companies=num_companies, out_dir=str(seed_dir), seed=seed)
        report = run(str(seed_dir), str(seed_dir / "evaluation_report.json"), split_seed=split_seed)
        reports.append({"generation_seed": seed, "report": report})

    metrics = ("precision", "recall", "f1")
    summary = {
        "generation_seeds": list(seeds),
        "split_seed": split_seed,
        "companies_per_seed": num_companies,
        "methodology": "Independent synthetic datasets per generation seed; whole-company 60/20/20 split within each dataset; inference logic and thresholds held fixed.",
        "warning": "Synthetic-data robustness only; results do not establish real-world accuracy.",
        "test_results": {},
        "per_seed": [],
    }
    for item in reports:
        row = {"generation_seed": item["generation_seed"], "modes": {}}
        for mode, parts in item["report"]["modes"].items():
            test = parts["test"]
            row["modes"][mode] = {
                "micro": test["micro"],
                "coverage": test["coverage"],
                "non_ambiguous_only": test["non_ambiguous_only"],
                "ambiguous_abstention_rate": test["ambiguous_abstention_rate"],
                "graph_integrity": test["graph_integrity"],
            }
        summary["per_seed"].append(row)

    for mode in MODES:
        summary["test_results"][mode] = {}
        for metric in metrics:
            values = [x["modes"][mode]["micro"][metric] for x in summary["per_seed"]]
            summary["test_results"][mode][metric] = {
                "mean": round(mean(values), 4),
                "population_stddev": round(pstdev(values), 4),
                "min": round(min(values), 4),
                "max": round(max(values), 4),
                "values": [round(v, 4) for v in values],
            }
        for metric in ("coverage",):
            values = [x["modes"][mode][metric] for x in summary["per_seed"]]
            summary["test_results"][mode][metric] = {
                "mean": round(mean(values), 4), "population_stddev": round(pstdev(values), 4),
                "min": round(min(values), 4), "max": round(max(values), 4),
                "values": [round(v, 4) for v in values],
            }
        values = [x["modes"][mode]["non_ambiguous_only"]["recall"] for x in summary["per_seed"]]
        summary["test_results"][mode]["non_ambiguous_recall"] = {
            "mean": round(mean(values), 4), "population_stddev": round(pstdev(values), 4),
            "min": round(min(values), 4), "max": round(max(values), 4),
            "values": [round(v, 4) for v in values],
        }

    json_path = output_root / "multi_seed_summary.json"
    json_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    csv_path = output_root / "multi_seed_test_metrics.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["generation_seed", "mode", "precision", "recall", "f1", "coverage", "non_ambiguous_recall", "cycles"])
        writer.writeheader()
        for item in summary["per_seed"]:
            for mode, result in item["modes"].items():
                writer.writerow({
                    "generation_seed": item["generation_seed"], "mode": mode,
                    "precision": result["micro"]["precision"], "recall": result["micro"]["recall"],
                    "f1": result["micro"]["f1"], "coverage": result["coverage"],
                    "non_ambiguous_recall": result["non_ambiguous_only"]["recall"],
                    "cycles": result["graph_integrity"]["cycles"],
                })
    print(f"\nSaved multi-seed summary: {json_path}")
    print(f"Saved per-seed CSV: {csv_path}")
    for mode in MODES:
        print(f"\n{mode} — held-out test across {len(seeds)} seeds")
        for metric in ("precision", "recall", "f1", "coverage", "non_ambiguous_recall"):
            m = summary["test_results"][mode][metric]
            print(f" {metric:24s} mean={m['mean']:.3f} std={m['population_stddev']:.3f} range={m['min']:.3f}–{m['max']:.3f}")
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Evaluate org-chart inference on synthetic data.")
    parser.add_argument("--data-dir", default="data", help="Existing dataset directory for single-seed evaluation")
    parser.add_argument("--output", default=None, help="Single-seed JSON report path")
    parser.add_argument("--multi-seed", action="store_true", help="Generate and evaluate independent datasets across seeds")
    parser.add_argument("--seeds", nargs="+", type=int, default=[42, 43, 44, 45], help="Dataset generation seeds")
    parser.add_argument("--output-dir", default="evaluation_multiseed", help="Multi-seed artifacts directory")
    parser.add_argument("--num-companies", type=int, default=500)
    parser.add_argument("--split-seed", type=int, default=SEED, help="Company split seed, fixed across generated datasets")
    args = parser.parse_args()
    if args.multi_seed:
        run_multi_seed(args.seeds, args.output_dir, args.num_companies, args.split_seed)
    else:
        run(args.data_dir, args.output, split_seed=args.split_seed)
