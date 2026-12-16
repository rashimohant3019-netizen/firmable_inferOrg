"""Rule-based organizational reporting-line inference.

The engine deliberately abstains when evidence is weak or competing manager
candidates are too similar.  `confidence` is an evidence-strength index, not
an empirically calibrated probability.
"""

from __future__ import annotations

import csv
import json
import re
from collections import defaultdict
from functools import lru_cache
from pathlib import Path
from typing import Any

# Canonical function aliases. Department data is preferred when it is usable;
# title-based inference is the fallback for missing or noisy department values.
FUNCTION_ALIASES: dict[str, tuple[str, ...]] = {
    "Security": ("security", "secops", "sec ops", "cybersecurity", "cyber security", "appsec", "iam"),
    "Data & AI": ("data & ai", "data and ai", "data/ai", "data", "analytics", "artificial intelligence", "machine learning", " ml ", "bi"),
    "Engineering": ("engineering", "engineer", "eng", "software", "swe", "platform engineering", "cto"),
    "Sales & RevOps": ("sales & revops", "sales", "revops", "revenue operations", "account executive", " ae "),
    "Marketing": ("marketing", "mktg", "demand gen", "growth marketing"),
    "Product": ("product", "prod", "product management"),
    "Finance & Ops": ("finance & ops", "finance", "finops", "operations", " ops ", "business ops", "strategic finance", "chief of staff"),
    "Executive": ("executive", "chief executive", "ceo"),
}

TRACK_PATTERNS: dict[str, tuple[str, ...]] = {
    # Keep sibling teams distinct. Broad buckets such as "sales_segment" or
    # "product_track" collapse useful evidence and create avoidable ties.
    "engineering_platform": (r"\bplatform\b",),
    "engineering_product": (r"\bproduct\b",),
    "engineering_core_systems": (r"\bcore systems\b",),
    "data_platform": (r"\bdata platform\b",),
    "analytics_bi": (r"\banalytics\b", r"\banalytics\s*&\s*bi\b", r"\bbi\b"),
    "applied_ai": (r"\bapplied ai\b",),
    "cloud_security": (r"\bcloud security\b",),
    "secops_iam": (r"\bsecops\s*&?\s*iam\b", r"\biam\b"),
    "appsec": (r"\bappsec\b",),
    "sales_enterprise": (r"\benterprise\b",),
    "sales_mid_market": (r"\bmid[- ]market\b",),
    "sales_apac_emea": (r"\bapac\b", r"\bemea\b"),
    "demand_gen": (r"\bdemand gen\b",),
    "product_marketing": (r"\bproduct marketing\b",),
    "brand_lifecycle": (r"\bbrand\b", r"\blifecycle\b"),
    "core_product": (r"\bcore product\b",),
    "growth_onboarding": (r"\bgrowth\s*&?\s*onboarding\b", r"\bonboarding\b"),
    "integrations": (r"\bintegrations\b",),
    "revenue_ops": (r"\brevenue ops\b",),
    "strategic_finance": (r"\bstrategic finance\b",),
    "business_ops": (r"\bbusiness ops\b",),
}

# Management authority is deliberately separate from technical seniority.
# A Principal/Staff Engineer can be highly senior without being a manager.
TITLE_RULES: tuple[tuple[int, str, tuple[str, ...]], ...] = (
    (5, "executive", (r"\bchief executive officer\b", r"\bceo\b", r"\bpresident\b")),
    (4, "executive_leader", (r"\bsvp\b", r"\bsenior vice president\b", r"\bvice president\b", r"\bvp\b", r"\bhead\b", r"\bchief technology officer\b", r"\bcto\b", r"\bcfo\b", r"\bciso\b", r"\bcoo\b")),
    (3, "director", (r"\bsenior director\b", r"\bdirector\b", r"\bdir\b", r"\bchief of staff\b")),
    (2, "manager", (r"\bsenior manager\b", r"\bmanager\b", r"\bmgr\b", r"\bteam lead\b", r"\btech lead\b", r"\blead\b")),
)

MODES = {
    "strict": {
        "label": "High-Precision (Strict Abstention)",
        "min_score": 0.65,
        "min_margin": 0.05,
        "abstain_on_ambig_title": True,
    },
    "best_effort": {
        "label": "Best-Effort Graph (Higher Recall)",
        "min_score": 0.55,
        "min_margin": 0.015,
        "abstain_on_ambig_title": True,
    },
}


def _clean(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip().lower()


def normalize_department(raw_dept: str) -> str:
    text = _clean(raw_dept).replace("/", " & ")
    aliases = {
        "engineering": "Engineering", "eng": "Engineering", "software engineering": "Engineering",
        "data & ai": "Data & AI", "data and ai": "Data & AI", "data ai": "Data & AI",
        "security": "Security", "secops": "Security", "sales & revops": "Sales & RevOps",
        "sales and revops": "Sales & RevOps", "sales": "Sales & RevOps", "revops": "Sales & RevOps",
        "marketing": "Marketing", "mktg": "Marketing", "product": "Product", "prod": "Product",
        "finance & ops": "Finance & Ops", "finance and ops": "Finance & Ops", "finance": "Finance & Ops",
        "operations": "Finance & Ops", "executive": "Executive",
    }
    return aliases.get(text, "")


def infer_function_from_title(title: str) -> str:
    text = f" {_clean(title)} "
    # More specific patterns first to avoid broad tokens winning prematurely.
    checks = [
        ("Security", (r"\bsecurity\b", r"\bsecops\b", r"\bsec ops\b", r"\bsec(?:urity)?\s+eng(?:ineer)?\b", r"\bappsec\b", r"\bciso\b", r"\biam\b")),
        ("Data & AI", (r"\bdata\b", r"\bde\b", r"\banalytics\b", r"\bapplied ai\b", r"\bmachine learning\b", r"\bml\b", r"\bbi\b")),
        ("Engineering", (r"\bengineering\b", r"\bengineer\b", r"\beng\b", r"\bsoftware\b", r"\bswe\b", r"\bplatform\b", r"\bcto\b")),
        ("Sales & RevOps", (r"\bsales\b", r"\brevops\b", r"\brevenue operations\b", r"\baccount executive\b", r"\bae\b")),
        ("Marketing", (r"\bmarketing\b", r"\bmarketer\b", r"\bmktg\b", r"\bdemand gen\b")),
        ("Product", (r"\bproduct\b", r"\bprod\b")),
        ("Finance & Ops", (r"\bfinance\b", r"\bfin\b", r"\boperations\b", r"\bops\b", r"\bchief of staff\b")),
    ]
    for function, patterns in checks:
        if any(re.search(pattern, text) for pattern in patterns):
            return function
    return "Unknown"


def extract_tracks(text: str, function: str = "Unknown") -> set[str]:
    normalized = _clean(text)
    # Restrict ambiguous words to the employee's inferred function. For
    # example, "Product" is a valid Engineering sub-team but also a separate
    # company function; the function context disambiguates it.
    function_tracks = {
        "Engineering": {"engineering_platform", "engineering_product", "engineering_core_systems"},
        "Data & AI": {"data_platform", "analytics_bi", "applied_ai"},
        "Security": {"cloud_security", "secops_iam", "appsec"},
        "Sales & RevOps": {"sales_enterprise", "sales_mid_market", "sales_apac_emea"},
        "Marketing": {"demand_gen", "product_marketing", "brand_lifecycle"},
        "Product": {"core_product", "growth_onboarding", "integrations"},
        "Finance & Ops": {"revenue_ops", "strategic_finance", "business_ops"},
    }
    allowed = function_tracks.get(function, set(TRACK_PATTERNS))
    return {
        key for key, patterns in TRACK_PATTERNS.items()
        if key in allowed and any(re.search(pattern, normalized) for pattern in patterns)
    }


@lru_cache(maxsize=8192)
def parse_title_and_seniority(raw_title: str, department: str) -> tuple[str, int, str, bool, set[str]]:
    text = _clean(raw_title)
    department_function = normalize_department(department)
    title_function = infer_function_from_title(text)
    # A specific, recognizable title is stronger evidence than a possibly
    # stale or misclassified department field. Use the department only when
    # the title itself does not identify a function.
    function = title_function if title_function != "Unknown" else department_function

    seniority = 1
    role_type = "individual_contributor"
    for rank, role, patterns in TITLE_RULES:
        if any(re.search(pattern, text) for pattern in patterns):
            seniority, role_type = rank, role
            break

    if seniority == 5:
        function = "Executive"

    ambiguous = bool(re.search(r"\b(generalist|special projects|advisory|chief of staff)\b", text))
    tracks = extract_tracks(text, function)
    return function or "Unknown", seniority, text, ambiguous, tracks


def _enrich(rows: list[dict]) -> list[dict]:
    enriched = []
    for row in rows:
        function, seniority, normalized_title, ambiguous, tracks = parse_title_and_seniority(
            row.get("raw_title", ""), row.get("department", "")
        )
        try:
            tenure = max(0, int(str(row.get("tenure_months", "0") or 0).strip()))
        except (TypeError, ValueError):
            tenure = 0
        enriched.append({
            **row,
            "tenure_months": tenure,
            "function": function,
            "seniority": seniority,
            "norm_title": normalized_title,
            "has_ambig_title": ambiguous,
            "tracks": tracks,
            "is_managerial": seniority >= 2,
        })
    return enriched


def _candidate_eligibility(emp: dict, cand: dict) -> tuple[bool, str]:
    if emp["employee_id"] == cand["employee_id"]:
        return False, "same_employee"
    if not cand["is_managerial"]:
        return False, "candidate_not_managerial"
    if cand["seniority"] <= emp["seniority"]:
        return False, "lower_or_equal_management_level"
    if emp["seniority"] == 5:
        return False, "executive_root_has_no_manager"

    same_function = emp["function"] == cand["function"] and emp["function"] != "Unknown"
    # The synthetic benchmark and common org structures allow cross-functional
    # reporting mainly at executive/fallback boundaries, not peer team levels.
    if emp["seniority"] <= 2 and not same_function and cand["seniority"] < 4:
        return False, "cross_function_non_executive_candidate"
    if emp["seniority"] == 3 and not same_function and cand["seniority"] < 5:
        return False, "cross_function_director_candidate"
    return True, "eligible"


def score_candidate(emp: dict, cand: dict, tie_bonus_scale: float = 0.0, track_bonus: float = 0.08) -> tuple[float, str]:
    """Return an interpretable 0..1 evidence score and compact reason codes."""
    eligible, eligibility_reason = _candidate_eligibility(emp, cand)
    if not eligible:
        return -1.0, eligibility_reason

    same_function = emp["function"] == cand["function"] and emp["function"] != "Unknown"
    same_track = bool(emp.get("tracks", set()) & cand.get("tracks", set()))
    gap = cand["seniority"] - emp["seniority"]
    score = 0.0
    reasons: list[str] = []

    if same_function:
        score += 0.43
        reasons.append("same_function")
    elif cand["seniority"] == 5:
        score += 0.40
        reasons.append("executive_reporting_boundary")
    else:
        score += 0.12
        reasons.append("cross_function_fallback")

    if gap == 1:
        score += 0.20
        reasons.append("adjacent_management_level")
    elif gap == 2:
        score += 0.14
        reasons.append("two_level_gap")
    else:
        score += 0.07
        reasons.append("large_level_gap")

    # Prefer actual people managers over ambiguous or non-managerial senior ICs.
    score += 0.16
    reasons.append("managerial_title")

    if same_track:
        score += 0.17
        reasons.append("same_specialization_track")
    elif emp.get("tracks") and cand.get("tracks"):
        score -= 0.07
        reasons.append("different_specialization_track")

    if emp.get("location") and cand.get("location"):
        if _clean(emp["location"]) == _clean(cand["location"]):
            score += 0.025
            reasons.append("same_location_weak_signal")

    if cand.get("has_ambig_title"):
        score -= 0.12
        reasons.append("candidate_title_ambiguous")
    if emp.get("has_ambig_title"):
        score -= 0.12
        reasons.append("employee_title_ambiguous")

    # Tenure is only a tiny tie-break signal; it cannot outweigh role/function.
    if tie_bonus_scale and cand.get("tenure_months", 0) >= 24:
        score += 0.005 * tie_bonus_scale
        reasons.append("tenure_tiebreak_only")

    return round(max(0.0, min(1.0, score)), 4), "+".join(reasons)


def _confidence_index(top_score: float, margin: float) -> float:
    """Evidence-strength index (not a calibrated probability)."""
    return round(min(0.99, max(0.0, 0.70 * top_score + 0.30 * min(margin, 0.5))), 2)


def _make_result(emp: dict, manager_id: str = "", confidence: float = 0.0,
                 status: str = "abstained", reason: str = "", candidate_ids: list[str] | None = None,
                 candidate_details: list[dict] | None = None, top_score: float = 0.0,
                 margin: float = 0.0) -> dict:
    return {
        "employee_id": emp["employee_id"],
        "pred_manager_id": manager_id,
        "confidence": confidence,
        "status": status,
        "reason": reason,
        "candidate_ids": candidate_ids or [],
        # Additive diagnostics; existing app consumers can safely ignore them.
        "candidate_details": candidate_details or [],
        "top_score": round(top_score, 4),
        "score_margin": round(margin, 4),
        "confidence_type": "evidence_strength_index",
    }


def _validate_parent_graph(results: list[dict], enriched_by_id: dict[str, dict]) -> None:
    """Defensive graph validation; remove any edge that creates a cycle."""
    parent = {r["employee_id"]: r["pred_manager_id"] for r in results if r.get("pred_manager_id")}
    result_by_id = {r["employee_id"]: r for r in results}
    for employee_id in list(parent):
        seen = {employee_id}
        cursor = parent.get(employee_id, "")
        cycle = False
        while cursor:
            if cursor in seen:
                cycle = True
                break
            seen.add(cursor)
            cursor = parent.get(cursor, "")
        if cycle:
            item = result_by_id[employee_id]
            item.update({"pred_manager_id": "", "confidence": 0.0, "status": "abstained", "reason": "graph_cycle_prevented"})

    # Validate every accepted edge still points to a strictly higher
    # management-authority level. This catches malformed or duplicate IDs too.
    for item in results:
        manager_id = item.get("pred_manager_id")
        if not manager_id:
            continue
        employee = enriched_by_id.get(item["employee_id"])
        manager = enriched_by_id.get(manager_id)
        if not employee or not manager or manager["seniority"] <= employee["seniority"]:
            item.update({"pred_manager_id": "", "confidence": 0.0, "status": "abstained", "reason": "invalid_reporting_edge_prevented"})


def infer_company_mode(rows: list[dict], mode_name: str) -> list[dict]:
    if mode_name not in MODES:
        raise ValueError(f"Unknown inference mode: {mode_name!r}. Expected one of {sorted(MODES)}")
    cfg = MODES[mode_name]
    enriched = _enrich(rows)
    results: list[dict] = []
    # Index only plausible manager candidates. This avoids comparing every
    # employee with every other employee in a company (quadratic scan).
    managers_by_function: dict[str, list[dict]] = defaultdict(list)
    senior_executives: list[dict] = []
    for candidate in enriched:
        if candidate["is_managerial"]:
            managers_by_function[candidate["function"]].append(candidate)
            if candidate["seniority"] >= 4:
                senior_executives.append(candidate)

    for emp in enriched:
        if emp["seniority"] == 5:
            results.append(_make_result(emp, confidence=1.0, status="root", reason="top_level_executive"))
            continue

        scored: list[tuple[float, dict, str]] = []
        rejected_counts: dict[str, int] = defaultdict(int)
        same_function_candidates = [
            candidate for candidate in managers_by_function.get(emp["function"], [])
            if candidate["seniority"] > emp["seniority"]
        ]
        if same_function_candidates:
            # Prefer the nearest available management layer. More senior leaders
            # are fallback managers only when the function has no closer layer.
            nearest_level = min(candidate["seniority"] for candidate in same_function_candidates)
            candidate_pool = [c for c in same_function_candidates if c["seniority"] == nearest_level]
        else:
            # Executive leaders are the only cross-functional fallback.
            candidate_pool = list(senior_executives)
        seen_candidate_ids: set[str] = set()
        for candidate in candidate_pool:
            if candidate["employee_id"] in seen_candidate_ids:
                continue
            seen_candidate_ids.add(candidate["employee_id"])
            score, reason = score_candidate(emp, candidate, tie_bonus_scale=(1.0 if mode_name == "best_effort" else 0.0))
            if score >= 0:
                scored.append((score, candidate, reason))
            else:
                rejected_counts[reason] += 1

        scored.sort(key=lambda item: (-item[0], item[1]["employee_id"]))
        if not scored:
            reason = "no_eligible_manager_candidate"
            if rejected_counts.get("cross_function_non_executive_candidate"):
                reason = "no_same_function_manager_candidate"
            results.append(_make_result(emp, reason=reason))
            continue

        top_score, top_candidate, top_reason = scored[0]
        second_score = scored[1][0] if len(scored) > 1 else 0.0
        margin = round(top_score - second_score, 4)
        candidate_details = [
            {"employee_id": candidate["employee_id"], "score": score, "reasons": reason}
            for score, candidate, reason in scored[:3]
        ]
        candidate_ids = [item["employee_id"] for item in candidate_details]

        if cfg["abstain_on_ambig_title"] and emp["has_ambig_title"]:
            abstain_reason = "ambiguous_role_title"
        elif top_score < cfg["min_score"]:
            abstain_reason = f"low_confidence(top={top_score:.2f})"
        elif len(scored) > 1 and margin < cfg["min_margin"]:
            abstain_reason = f"peer_manager_tie(top={top_score:.2f},margin={margin:.2f})"
        else:
            abstain_reason = ""

        if abstain_reason:
            results.append(_make_result(
                emp, confidence=_confidence_index(top_score, margin), status="abstained",
                reason=abstain_reason, candidate_ids=candidate_ids,
                candidate_details=candidate_details, top_score=top_score, margin=margin,
            ))
        else:
            results.append(_make_result(
                emp, manager_id=top_candidate["employee_id"],
                confidence=_confidence_index(top_score, margin), status="predicted",
                reason=f"{top_reason}->manager_level_{top_candidate['seniority']}",
                candidate_ids=candidate_ids, candidate_details=candidate_details,
                top_score=top_score, margin=margin,
            ))

    _validate_parent_graph(results, {row["employee_id"]: row for row in enriched})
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
        for prediction in infer_company_mode(rows, mode_name):
            preds_by_id[prediction["employee_id"]] = prediction

    noisy_by_id = {row["employee_id"]: row for rows in by_company.values() for row in rows}
    tp = fp = fn = abstained_ambig = total_ambig = 0
    by_arch: dict[str, dict[str, int]] = defaultdict(lambda: {"tp": 0, "fp": 0, "fn": 0})
    by_function: dict[str, dict[str, int]] = defaultdict(lambda: {"tp": 0, "fp": 0, "fn": 0})
    fp_examples = []

    for emp_id, truth_row in truth.items():
        prediction = preds_by_id.get(emp_id, {})
        true_manager = str(truth_row.get("true_manager_id", "")).strip()
        predicted_manager = str(prediction.get("pred_manager_id", "")).strip()
        ambiguous = str(truth_row.get("is_ambiguous", "false")).lower() == "true"
        archetype = companies.get(truth_row.get("company_id", ""), {}).get("archetype", "unknown")
        function = truth_row.get("true_function", "Unknown")

        if ambiguous:
            total_ambig += 1
            if not predicted_manager:
                abstained_ambig += 1

        if predicted_manager and predicted_manager == true_manager:
            tp += 1
            by_arch[archetype]["tp"] += 1
            by_function[function]["tp"] += 1
        elif predicted_manager and predicted_manager != true_manager:
            # A wrong parent creates both an unsupported predicted edge (FP)
            # and a missed true edge (FN). Counting only FP overstates recall.
            fp += 1
            fn += 1
            by_arch[archetype]["fp"] += 1
            by_arch[archetype]["fn"] += 1
            by_function[function]["fp"] += 1
            by_function[function]["fn"] += 1
            if inspect_fp_functions and function in inspect_fp_functions and len(fp_examples) < 12:
                fp_examples.append((emp_id, function, noisy_by_id.get(emp_id, {}), predicted_manager, true_manager, prediction.get("reason", "")))
        elif not predicted_manager and true_manager:
            fn += 1
            by_arch[archetype]["fn"] += 1
            by_function[function]["fn"] += 1

    if fp_examples:
        print(f"\n--- [{mode_name}] Sample false positives in {sorted(inspect_fp_functions)} ---")
        for emp_id, function, row, predicted, actual, reason in fp_examples:
            print(f"{emp_id} ({function}) | title={row.get('raw_title', '')!r} | dept={row.get('department', '')!r} | pred={predicted} | true={actual} | {reason}")

    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    ambiguous_rate = abstained_ambig / total_ambig * 100 if total_ambig else 0.0
    total_people = len(truth)
    coverage = (tp + fp) / total_people if total_people else 0.0

    def metrics_by_group(groups: dict[str, dict[str, int]]) -> dict:
        return {
            key: {
                "precision": round(v["tp"] / (v["tp"] + v["fp"]), 3) if v["tp"] + v["fp"] else 0.0,
                "recall": round(v["tp"] / (v["tp"] + v["fn"]), 3) if v["tp"] + v["fn"] else 0.0,
                "tp": v["tp"], "fp": v["fp"], "fn": v["fn"],
            }
            for key, v in sorted(groups.items())
        }

    summary = {
        "mode": mode_name,
        "label": MODES[mode_name]["label"],
        "employees": total_people,
        "edges": tp + fp,
        "coverage": round(coverage, 4),
        "tp": tp, "fp": fp, "fn": fn,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "ambig_abstain_pct": round(ambiguous_rate, 1),
        "by_archetype": metrics_by_group(by_arch),
        "by_function": metrics_by_group(by_function),
    }
    return summary, preds_by_id


def main(data_dir: str = "data") -> None:
    base = Path(data_dir)
    companies = {c["company_id"]: c for c in json.loads((base / "companies.json").read_text(encoding="utf-8"))}
    with (base / "employees_noisy.csv").open(encoding="utf-8", newline="") as file:
        noisy = list(csv.DictReader(file))
    with (base / "ground_truth.csv").open(encoding="utf-8", newline="") as file:
        truth = {row["employee_id"]: row for row in csv.DictReader(file)}

    by_company: dict[str, list[dict]] = defaultdict(list)
    for row in noisy:
        by_company[row["company_id"]].append(row)

    all_predictions: dict[str, dict[str, dict]] = {}
    summaries = {}
    for mode_name in MODES:
        summary, predictions = evaluate_mode(mode_name, by_company, truth, companies)
        summaries[mode_name] = summary
        all_predictions[mode_name] = predictions
        print(
            f"\nMode [{mode_name}] {summary['label']}: "
            f"Precision={summary['precision']:.3f} | Recall={summary['recall']:.3f} | "
            f"F1={summary['f1']:.3f} | Coverage={summary['coverage']:.1%} | "
            f"TP={summary['tp']} FP={summary['fp']} FN={summary['fn']}"
        )

    # Export one company per file. The web app can then load only the selected
    # company's employees instead of parsing a huge monolithic JSON at startup.
    employees_by_company: dict[str, list[dict]] = defaultdict(list)
    for row in noisy:
        emp_id = row["employee_id"]
        function, seniority, _, ambiguous, tracks = parse_title_and_seniority(row.get("raw_title", ""), row.get("department", ""))
        try:
            tenure = max(0, int(str(row.get("tenure_months", "0") or 0).strip()))
        except (TypeError, ValueError):
            tenure = 0
        employees_by_company[row["company_id"]].append({
            "employee_id": emp_id,
            "company_id": row["company_id"],
            "full_name": row.get("full_name", ""),
            "raw_title": row.get("raw_title", ""),
            "department": row.get("department", ""),
            "location": row.get("location", ""),
            "tenure_months": tenure,
            "inferred_function": function,
            "inferred_seniority": seniority,
            "inferred_tracks": sorted(tracks),
            "flagged_ambiguous_title": ambiguous,
            "modes": {mode: all_predictions[mode][emp_id] for mode in MODES},
        })

    shard_dir = base / "inferred_org_by_company"
    shard_dir.mkdir(parents=True, exist_ok=True)
    company_files = {}
    for company_id, records in employees_by_company.items():
        filename = f"{company_id}.json"
        (shard_dir / filename).write_text(json.dumps(records, separators=(",", ":")), encoding="utf-8")
        company_files[company_id] = f"inferred_org_by_company/{filename}"

    index_payload = {
        "modes_summary": summaries,
        "company_files": company_files,
        "employee_count": len(noisy),
        "inference_metadata": {
            "engine_version": "2.3-title-and-track-disambiguation",
            "confidence_semantics": "Evidence-strength index; not a calibrated probability.",
            "features": ["function_match", "management_level_gap", "managerial_authority", "function_specific_subteam_match", "title_overrides_stale_department_when_specific", "precise_security_track_extraction", "conflicting_subteam_penalty", "location_weak_signal", "title_ambiguity"],
        },
    }
    index_path = base / "inferred_org_index.json"
    index_path.write_text(json.dumps(index_payload, separators=(",", ":")), encoding="utf-8")
    print(f"\nExported {len(company_files)} company shards to '{shard_dir}' and index '{index_path}'.")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Infer organizational reporting lines.")
    parser.add_argument("--data-dir", default="data", help="Directory containing companies.json, employees_noisy.csv and ground_truth.csv")
    args = parser.parse_args()
    main(args.data_dir)
