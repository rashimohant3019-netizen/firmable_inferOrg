import csv
import json
import re
from collections import defaultdict
from pathlib import Path

FUNCTION_PATTERNS: list[tuple[str, list[str]]] = [
    ("Security", [r"\bsec\b", r"\bsecops\b", r"\bsecurity\b", r"\bciso\b"]),
    ("Data & AI", [r"\bdata\b", r"\bai\b", r"\bml\b", r"\banalytics\b"]),
    ("Engineering", [r"\beng\b", r"\bengineering\b", r"\bswe\b", r"\bsoftware\b", r"\bcto\b"]),
    ("Sales & RevOps", [r"\bsales\b", r"\brevops\b", r"\bae\b", r"\baccount executive\b"]),
    ("Marketing", [r"\bmarketing\b", r"\bmktg\b", r"\bgrowth\b", r"\bdemand gen\b"]),
    ("Product", [r"\bproduct\b", r"\bprod\b"]),
    ("Finance & Ops", [r"\bfinance\b", r"\bfin\b", r"\bops\b", r"\boperations\b", r"\bchief of staff\b"]),
]

CANONICAL_DEPARTMENTS = {
    "engineering": "Engineering",
    "data & ai": "Data & AI",
    "security": "Security",
    "sales & revops": "Sales & RevOps",
    "marketing": "Marketing",
    "product": "Product",
    "finance & ops": "Finance & Ops",
    "executive": "Executive",
}

TRACK_KEYWORDS: dict[str, list[str]] = {
    "platform": [r"\bplatform\b", r"\bdata platform\b", r"\bcore systems\b", r"\bcore\b"],
    "product_track": [r"\bproduct\b", r"\bcore product\b", r"\bgrowth & onboarding\b", r"\bonboarding\b", r"\bintegrations\b"],
    "analytics_ai": [r"\banalytics\b", r"\bbi\b", r"\banalytics & bi\b", r"\bapplied ai\b", r"\bai\b"],
    "security_track": [r"\bcloud security\b", r"\bsecops\b", r"\biam\b", r"\bappsec\b"],
    "sales_segment": [r"\benterprise\b", r"\bmid-market\b", r"\bapac\b", r"\bemea\b", r"\bpac & emea\b"],
    "marketing_track": [r"\bdemand gen\b", r"\bproduct marketing\b", r"\bbrand\b", r"\blifecycle\b", r"\bgrowth\b"],
    "finops_track": [r"\brevenue ops\b", r"\bstrategic finance\b", r"\bbusiness ops\b"],
}

MODES = {
    "strict": {
        "label": "High-Precision (Strict Abstention)",
        "min_score": 0.84,
        "min_margin": 0.08,
        "abstain_on_ambig_title": True,
        "tie_bonus_scale": 0.0,
        "track_bonus": 0.08,
    },
    "best_effort": {
        "label": "Best-Effort Graph (Higher Recall)",
        "min_score": 0.65,
        "min_margin": 0.01,
        "abstain_on_ambig_title": True,
        "tie_bonus_scale": 1.0,
        "track_bonus": 0.14,
    },
}


def normalize_department(raw_dept: str) -> str:
    cleaned = re.sub(r"\s+", " ", (raw_dept or "").strip()).lower()
    return CANONICAL_DEPARTMENTS.get(cleaned, "")


def extract_tracks(text: str) -> set[str]:
    matched: set[str] = set()
    for track_key, patterns in TRACK_KEYWORDS.items():
        if any(re.search(pat, text) for pat in patterns):
            matched.add(track_key)
    return matched


def parse_title_and_seniority(raw_title: str, department: str) -> tuple[str, int, str, bool, set[str]]:
    text = re.sub(r"\s+", " ", (raw_title or "").strip()).lower()
    inferred_fn = normalize_department(department)
    tracks = extract_tracks(text)

    is_cos = "chief of staff" in text
    has_ambig_title = is_cos or bool(re.search(r"\b(generalist|special projects|advisory)\b", text))

    # Seniority rank: 5 = CEO/Exec, 4 = VP/Head, 3 = Director, 2 = Manager, 1 = IC
    if "chief executive" in text or re.search(r"\bceo\b", text):
        seniority = 5
    elif re.search(r"\b(svp|vp|vice president|head)\b", text):
        seniority = 4
    elif re.search(r"\b(director|dir|chief of staff)\b", text):
        seniority = 3
    elif re.search(r"\b(manager|mgr|lead)\b", text):
        seniority = 2
    else:
        seniority = 1

    if seniority == 5:
        inferred_fn = "Executive"

    if not inferred_fn:
        for fn_name, patterns in FUNCTION_PATTERNS:
            if any(re.search(pat, text) for pat in patterns):
                inferred_fn = fn_name
                break
    if not inferred_fn:
        inferred_fn = "Unknown"

    return inferred_fn, seniority, text, has_ambig_title, tracks


def score_candidate(
    emp: dict,
    cand: dict,
    tie_bonus_scale: float = 0.0,
    track_bonus: float = 0.08,
) -> tuple[float, str]:
    if cand["seniority"] <= emp["seniority"]:
        return -1.0, "lower_or_equal_seniority"

    if emp["seniority"] == 5:
        return -1.0, "ceo_has_no_manager"

    score = 0.0
    reasons: list[str] = []

    if emp["has_ambig_title"]:
        score -= 0.25
        reasons.append("ambig_emp_title")

    if cand["has_ambig_title"]:
        score -= 0.20
        reasons.append("ambig_cand_title")

    if cand["function"] == emp["function"] and emp["function"] != "Unknown":
        score += 0.55
        reasons.append("same_fn")
    elif cand["seniority"] == 5 and emp["seniority"] == 4:
        score += 0.55
        reasons.append("reports_to_ceo")
    elif cand["seniority"] == 5 and emp["seniority"] == 3 and not emp["has_ambig_title"]:
        score += 0.45
        reasons.append("dir_to_ceo")
    elif emp["function"] == "Security" and cand["function"] in ("Engineering", "Finance & Ops"):
        score += 0.30
        reasons.append("sec_fallback")
    elif emp["function"] == "Data & AI" and cand["function"] in ("Engineering", "Finance & Ops"):
        score += 0.30
        reasons.append("data_fallback")

    gap = cand["seniority"] - emp["seniority"]
    if gap == 1:
        score += 0.30
        reasons.append("next_tier")
    elif gap == 2:
        score += 0.15
        reasons.append("two_tiers")
    else:
        score += 0.05
        reasons.append("skip_tier")

    shared_tracks = emp.get("tracks", set()) & cand.get("tracks", set())
    if shared_tracks:
        score += track_bonus
        reasons.append("same_track")

    if emp.get("location") and cand.get("location") and emp["location"] == cand["location"]:
        loc_bonus = 0.02 + (0.015 * tie_bonus_scale)
        score += loc_bonus
        reasons.append("same_loc")

    if tie_bonus_scale > 0 and cand["tenure_months"] >= 24:
        score += 0.01 * tie_bonus_scale
        reasons.append("tenured_lead")

    return round(score, 4), "+".join(reasons) if reasons else "weak_match"


def infer_company_mode(rows: list[dict], mode_name: str) -> list[dict]:
    cfg = MODES[mode_name]
    min_score = cfg["min_score"]
    min_margin = cfg["min_margin"]
    abstain_ambig_title = cfg["abstain_on_ambig_title"]
    tie_scale = cfg["tie_bonus_scale"]
    track_bonus = cfg["track_bonus"]

    enriched = []
    for r in rows:
        fn, sen, norm_t, has_ambig, tracks = parse_title_and_seniority(r["raw_title"], r["department"])
        try:
            tenure = int(str(r.get("tenure_months", "0")).strip() or 0)
        except ValueError:
            tenure = 0
        enriched.append({
            **r,
            "tenure_months": tenure,
            "function": fn,
            "seniority": sen,
            "norm_title": norm_t,
            "has_ambig_title": has_ambig,
            "tracks": tracks,
        })

    results = []
    for emp in enriched:
        if emp["seniority"] == 5:
            results.append({
                "employee_id": emp["employee_id"],
                "pred_manager_id": "",
                "confidence": 1.0,
                "status": "root",
                "reason": "top_level_executive",
                "candidate_ids": [],
            })
            continue

        scored = []
        for cand in enriched:
            if cand["employee_id"] == emp["employee_id"]:
                continue
            s, reason = score_candidate(emp, cand, tie_bonus_scale=tie_scale, track_bonus=track_bonus)
            if s > 0:
                scored.append((s, cand, reason))

        scored.sort(key=lambda x: (-x[0], -x[1]["tenure_months"], x[1]["employee_id"]))

        if not scored:
            results.append({
                "employee_id": emp["employee_id"],
                "pred_manager_id": "",
                "confidence": 0.0,
                "status": "abstained",
                "reason": "no_higher_seniority_candidate",
                "candidate_ids": [],
            })
            continue

        top_score, top_cand, top_reason = scored[0]
        second_score = scored[1][0] if len(scored) > 1 else 0.0
        margin = round(top_score - second_score, 4)
        top_candidates = [c["employee_id"] for _, c, _ in scored[:3]]

        should_abstain = (
            (abstain_ambig_title and emp["has_ambig_title"])
            or top_score < min_score
            or (len(scored) > 1 and margin < min_margin)
        )

        if should_abstain:
            if abstain_ambig_title and emp["has_ambig_title"]:
                abstain_reason = "ambiguous_role_title"
            elif len(scored) > 1 and margin < min_margin:
                abstain_reason = f"peer_manager_tie(top={top_score:.2f},margin={margin:.2f})"
            else:
                abstain_reason = f"low_confidence(top={top_score:.2f})"

            results.append({
                "employee_id": emp["employee_id"],
                "pred_manager_id": "",
                "confidence": round(min(max(top_score, 0.0), 0.99), 2),
                "status": "abstained",
                "reason": abstain_reason,
                "candidate_ids": top_candidates,
            })
        else:
            conf = round(min(0.99, max(0.50, top_score * 0.85 + margin * 0.25)), 2)
            results.append({
                "employee_id": emp["employee_id"],
                "pred_manager_id": top_cand["employee_id"],
                "confidence": conf,
                "status": "predicted",
                "reason": f"{top_reason}->cand_sen_{top_cand['seniority']}",
                "candidate_ids": top_candidates,
            })

    return results


def evaluate_mode(
    mode_name: str,
    by_company: dict[str, list[dict]],
    truth: dict[str, dict],
    companies: dict[str, dict],
    inspect_fp_functions: set[str] | None = None,
) -> tuple[dict, dict[str, dict]]:
    preds_by_id: dict[str, dict] = {}
    for _, rows in sorted(by_company.items()):
        for p in infer_company_mode(rows, mode_name):
            preds_by_id[p["employee_id"]] = p

    noisy_by_id = {r["employee_id"]: r for rows in by_company.values() for r in rows}
    tp = fp = fn = abstained_ambig = total_ambig = 0
    by_arch = defaultdict(lambda: {"tp": 0, "fp": 0, "fn": 0})
    fp_examples = []

    for emp_id, t in truth.items():
        true_mgr = t["true_manager_id"].strip()
        pred_mgr = preds_by_id[emp_id]["pred_manager_id"].strip()
        is_ambig = t["is_ambiguous"].lower() == "true"
        arch = companies[t["company_id"]]["archetype"]

        if is_ambig:
            total_ambig += 1
            if not pred_mgr:
                abstained_ambig += 1

        if pred_mgr and pred_mgr == true_mgr:
            tp += 1
            by_arch[arch]["tp"] += 1
        elif pred_mgr and pred_mgr != true_mgr:
            fp += 1
            by_arch[arch]["fp"] += 1
            if inspect_fp_functions and t["true_function"] in inspect_fp_functions and len(fp_examples) < 12:
                fp_examples.append((emp_id, t["true_function"], noisy_by_id[emp_id], pred_mgr, true_mgr, preds_by_id[emp_id]["reason"]))
        elif not pred_mgr and true_mgr:
            fn += 1
            by_arch[arch]["fn"] += 1

    if fp_examples:
        print(f"\n--- [{mode_name}] Sample FPs in {sorted(inspect_fp_functions)} ---")
        for emp_id, fn_cat, r, pm, tm, reason in fp_examples:
            print(
                f"{emp_id} ({fn_cat}) | title={r['raw_title']!r} | dept={r['department']!r} "
                f"| pred={pm} | true={tm} | {reason}"
            )

    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    ambig_rate = (abstained_ambig / total_ambig * 100) if total_ambig else 0.0

    summary = {
        "mode": mode_name,
        "label": MODES[mode_name]["label"],
        "edges": tp + fp,
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "ambig_abstain_pct": round(ambig_rate, 1),
        "by_archetype": {
            a: {
                "precision": round(m["tp"] / (m["tp"] + m["fp"]), 3) if (m["tp"] + m["fp"]) else 0.0,
                "recall": round(m["tp"] / (m["tp"] + m["fn"]), 3) if (m["tp"] + m["fn"]) else 0.0,
                "tp": m["tp"],
                "fp": m["fp"],
                "fn": m["fn"],
            }
            for a, m in sorted(by_arch.items())
        },
    }
    return summary, preds_by_id


def main(data_dir: str = "data") -> None:
    base = Path(data_dir)
    companies = {
        c["company_id"]: c
        for c in json.loads((base / "companies.json").read_text(encoding="utf-8"))
    }
    with (base / "employees_noisy.csv").open(encoding="utf-8") as f:
        noisy = list(csv.DictReader(f))
    with (base / "ground_truth.csv").open(encoding="utf-8") as f:
        truth = {r["employee_id"]: r for r in csv.DictReader(f)}

    by_company = defaultdict(list)
    for r in noisy:
        by_company[r["company_id"]].append(r)

    export_records = []
    mode_summaries = {}
    all_mode_preds: dict[str, dict[str, dict]] = {}

    for mode_name in ("strict", "best_effort"):
        summary, preds_by_id = evaluate_mode(
            mode_name,
            by_company,
            truth,
            companies,
            inspect_fp_functions={"Data & AI", "Engineering"},
        )
        mode_summaries[mode_name] = summary
        all_mode_preds[mode_name] = preds_by_id
        print(
            f"\nMode [{mode_name}] ({summary['label']}): "
            f"Prec={summary['precision']:.3f} | Rec={summary['recall']:.3f} | "
            f"TP={summary['tp']} FP={summary['fp']} FN={summary['fn']} | "
            f"AmbigAbstain={summary['ambig_abstain_pct']}%"
        )
        for arch, m in summary["by_archetype"].items():
            print(
                f"  {arch:<11} -> Prec={m['precision']:.3f} | Rec={m['recall']:.3f} "
                f"(TP={m['tp']}, FP={m['fp']}, FN={m['fn']})"
            )

    for r in noisy:
        emp_id = r["employee_id"]
        fn_parsed, sen_parsed, _, has_ambig, _ = parse_title_and_seniority(r["raw_title"], r["department"])
        export_records.append({
            "employee_id": emp_id,
            "company_id": r["company_id"],
            "full_name": r["full_name"],
            "raw_title": r["raw_title"],
            "department": r["department"],
            "location": r["location"],
            "tenure_months": int(str(r.get("tenure_months", "0")).strip() or 0),
            "inferred_function": fn_parsed,
            "inferred_seniority": sen_parsed,
            "flagged_ambiguous_title": has_ambig,
            "modes": {
                m_name: all_mode_preds[m_name][emp_id]
                for m_name in ("strict", "best_effort")
            },
        })

    payload = {
        "modes_summary": mode_summaries,
        "employees": export_records,
    }
    out_path = base / "inferred_org.json"
    out_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"\nExported '{out_path}' with both 'strict' and 'best_effort' modes.")


if __name__ == "__main__":
    main()