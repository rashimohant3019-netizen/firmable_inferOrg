import csv
import json
import random
from pathlib import Path

SEED = 42

FIRST_NAMES = [
    "Aarav", "Ananya", "Rohan", "Priya", "Vikram", "Meera", "Karthik", "Neha",
    "Arjun", "Divya", "Siddharth", "Pooja", "Rahul", "Kavya", "Aditya", "Nandini",
    "Liam", "Maya", "Noah", "Chloe", "Ethan", "Zoe", "Lucas", "Hannah",
]
LAST_NAMES = [
    "Sharma", "Iyer", "Nair", "Rao", "Patel", "Menon", "Reddy", "Kulkarni",
    "Verma", "Das", "Kapoor", "Joshi", "Bennett", "Carter", "Hayes", "Brooks",
]
LOCATIONS_BY_ARCHETYPE = {
    "startup": ["Bengaluru", "Remote - India", "Mumbai", "Hyderabad"],
    "growth": ["Bengaluru", "Chennai", "Pune", "Gurugram", "Singapore"],
    "enterprise": ["Bengaluru", "Chennai", "Mumbai", "London", "New York", "Singapore"],
}
INDUSTRIES = [
    "B2B SaaS", "FinTech", "HealthTech", "Cloud Infrastructure",
    "E-Commerce & Logistics", "Enterprise AI",
]

# (canonical_function, senior_title, mgr_title, ic_title, sub_tracks)
FUNCTIONS: list[tuple[str, str, str, str, list[str]]] = [
    (
        "Engineering",
        "VP of Engineering",
        "Engineering Manager",
        "Software Engineer",
        ["Platform", "Product", "Core Systems"],
    ),
    (
        "Data & AI",
        "Head of Data & AI",
        "Data Engineering Manager",
        "Data Engineer",
        ["Data Platform", "Analytics & BI", "Applied AI"],
    ),
    (
        "Security",
        "Head of Security",
        "Security Manager",
        "Security Engineer",
        ["Cloud Security", "SecOps & IAM", "AppSec"],
    ),
    (
        "Sales & RevOps",
        "VP of Sales",
        "Sales Manager",
        "Account Executive",
        ["Enterprise", "Mid-Market", "APAC & EMEA"],
    ),
    (
        "Marketing",
        "VP of Marketing",
        "Marketing Manager",
        "Growth Marketer",
        ["Demand Gen", "Product Marketing", "Brand & Lifecycle"],
    ),
    (
        "Product",
        "VP of Product",
        "Product Manager",
        "Product Analyst",
        ["Core Product", "Growth & Onboarding", "Integrations"],
    ),
    (
        "Finance & Ops",
        "VP of Finance & Ops",
        "Operations Manager",
        "Operations Analyst",
        ["Revenue Ops", "Strategic Finance", "Business Ops"],
    ),
]

ABBREVIATIONS = [
    ("Vice President of Engineering", "VP Eng"),
    ("VP of Engineering", "VP Eng"),
    ("Head of Data & AI", "Head, Data/AI"),
    ("Head of Security", "Head of SecOps"),
    ("VP of Sales", "Sales VP"),
    ("VP of Marketing", "VP Mktg"),
    ("VP of Product", "VP Prod"),
    ("VP of Finance & Ops", "VP Fin/Ops"),
    ("Engineering Manager", "Eng Mgr"),
    ("Data Engineering Manager", "Data Eng Mgr"),
    ("Security Manager", "SecOps Mgr"),
    ("Sales Manager", "Sales Mgr"),
    ("Marketing Manager", "Mktg Mgr"),
    ("Product Manager", "Prod Mgr"),
    ("Operations Manager", "Ops Mgr"),
    ("Senior ", "Sr. "),
    ("Software Engineer", "SWE"),
    ("Data Engineer", "DE"),
    ("Security Engineer", "Sec Eng"),
    ("Account Executive", "AE"),
    ("Product Analyst", "Prod Analyst"),
]


def choose_archetype(rng: random.Random) -> tuple[str, int]:
    roll = rng.random()
    if roll < 0.35:
        return "startup", rng.randint(100, 150)
    if roll < 0.72:
        return "growth", rng.randint(151, 280)
    return "enterprise", rng.randint(281, 420)


def format_senior_title(base_title: str, rng: random.Random) -> str:
    if base_title.startswith("VP of ") and rng.random() < 0.25:
        fn_part = base_title.replace("VP of ", "")
        return f"Director of {fn_part}"
    return base_title


def corrupt_title(title: str, rng: random.Random) -> str:
    out = title
    for full, abbr in ABBREVIATIONS:
        if full in out and rng.random() < 0.55:
            out = out.replace(full, abbr, 1)
    if rng.random() < 0.2:
        out = out.replace(" & ", " / ")
    if rng.random() < 0.15:
        out = out.upper() if rng.random() < 0.5 else out.lower()
    if rng.random() < 0.12:
        out = f"  {out}  "
    if rng.random() < 0.06:
        out = out.replace(" of ", " ").replace(" - ", " | ")
    if rng.random() < 0.035:
        out = out.replace("Manager", "Mgr").replace("Director", "Dir")
    return out.strip()


def generate_company(company_idx: int, rng: random.Random) -> tuple[dict, list[dict]]:
    company_id = f"CMP_{company_idx:04d}"
    archetype, target_size = choose_archetype(rng)
    industry = rng.choice(INDUSTRIES)
    locations = LOCATIONS_BY_ARCHETYPE[archetype]

    nodes: list[dict] = []
    counter = 1

    def add_node(
        name: str,
        true_title: str,
        true_function: str,
        true_seniority: int,
        manager_id: str | None,
        tenure_months: int,
        location: str | None = None,
        track: str = "",
        is_ambiguous: bool = False,
        ambiguity_reason: str = "",
    ) -> str:
        nonlocal counter
        emp_id = f"{company_id}_E{counter:04d}"
        counter += 1
        nodes.append({
            "employee_id": emp_id,
            "company_id": company_id,
            "full_name": name,
            "true_title": true_title,
            "true_function": true_function,
            "true_seniority": true_seniority,
            "true_manager_id": manager_id,
            "location": location or rng.choice(locations),
            "tenure_months": tenure_months,
            "track": track,
            "is_ambiguous": is_ambiguous,
            "ambiguity_reason": ambiguity_reason,
        })
        return emp_id

    used_names: set[str] = set()

    def next_name() -> str:
        for _ in range(50):
            candidate = f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)}"
            if candidate not in used_names:
                used_names.add(candidate)
                return candidate
        return f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)} {counter}"

    # 1. Root CEO (seniority = 5)
    ceo_id = add_node(
        name=next_name(),
        true_title="Chief Executive Officer",
        true_function="Executive",
        true_seniority=5,
        manager_id=None,
        tenure_months=rng.randint(36, 96),
    )

    # 2. Function leaders (seniority = 4)
    leaders: dict[str, str] = {}
    for fn_name, lead_title, _, _, _ in FUNCTIONS:
        if archetype == "startup" and fn_name == "Security" and rng.random() < 0.65:
            continue
        if archetype == "startup" and fn_name == "Data & AI" and rng.random() < 0.45:
            continue
        role_title = format_senior_title(lead_title, rng)
        leaders[fn_name] = add_node(
            name=next_name(),
            true_title=role_title,
            true_function=fn_name,
            true_seniority=4,
            manager_id=ceo_id,
            tenure_months=rng.randint(18, 72),
        )

    # Plant an ambiguous Chief of Staff / Strategic Ops lead occasionally
    if rng.random() < 0.35:
        add_node(
            name=next_name(),
            true_title="Chief of Staff",
            true_function="Finance & Ops",
            true_seniority=3,
            manager_id=ceo_id,
            tenure_months=rng.randint(6, 36),
            is_ambiguous=True,
            ambiguity_reason="Chief of Staff lacks clear functional reporting cue from title alone",
        )

    # 3. Managers / Directors (seniority = 2 or 3)
    # Tracked managers store (emp_id, track, location)
    managers_by_fn: dict[str, list[tuple[str, str, str]]] = {fn[0]: [] for fn in FUNCTIONS}

    for fn_name, _, mgr_title, _, sub_tracks in FUNCTIONS:
        fn_leader_id = leaders.get(fn_name)
        fallback_leader_id = leaders.get("Engineering") or leaders.get("Finance & Ops") or ceo_id
        parent_id = fn_leader_id or fallback_leader_id

        num_mgrs = 1 if archetype == "startup" else (2 if archetype == "growth" else 3)
        if fn_name in ("Finance & Ops", "Security"):
            num_mgrs = 1 if archetype != "enterprise" else 2

        # Give ~60% of multi-manager groups explicit sub-team specializations
        use_tracks = num_mgrs >= 2 and rng.random() < 0.60
        assigned_tracks = sub_tracks[:num_mgrs] if use_tracks else [""] * num_mgrs

        # In enterprise multi-manager teams, optionally promote the first manager to Director
        dir_id: str | None = None
        if archetype == "enterprise" and num_mgrs >= 2 and rng.random() < 0.50:
            dir_track = assigned_tracks[0] if use_tracks else ""
            dir_title = f"Director of {fn_name} - {dir_track}" if dir_track else f"Director of {fn_name}"
            dir_loc = rng.choice(locations)
            dir_id = add_node(
                name=next_name(),
                true_title=dir_title,
                true_function=fn_name,
                true_seniority=3,
                manager_id=parent_id,
                tenure_months=rng.randint(14, 54),
                location=dir_loc,
                track=dir_track,
            )

        for idx in range(num_mgrs):
            track = assigned_tracks[idx]
            mgr_loc = rng.choice(locations)
            title = f"{mgr_title} - {track}" if track else mgr_title

            # Keep ~40% of unspecialized multi-manager pairs as explicit ambiguity traps
            ambiguous = False
            reason = ""
            if not use_tracks and num_mgrs >= 2 and idx < 2 and rng.random() < 0.55:
                ambiguous = True
                reason = "Peer managers in same function lack sub-team specialization in title"

            # If a Director exists in this function, managers report to the Director (or VP if separate track)
            mgr_parent_id = dir_id if (dir_id and (not track or track == assigned_tracks[0])) else parent_id

            mgr_id = add_node(
                name=next_name(),
                true_title=title,
                true_function=fn_name,
                true_seniority=2,
                manager_id=mgr_parent_id,
                tenure_months=rng.randint(8, 48),
                location=mgr_loc,
                track=track,
                is_ambiguous=ambiguous,
                ambiguity_reason=reason,
            )
            managers_by_fn[fn_name].append((mgr_id, track, mgr_loc))

    # 4. Fill remaining headcount with ICs / Senior ICs (seniority = 1)
    all_mgrs = [m for mlist in managers_by_fn.values() for m in mlist]
    fn_weights = [0.30, 0.14, 0.08, 0.18, 0.10, 0.10, 0.10]
    fn_names = [fn[0] for fn in FUNCTIONS]
    ic_titles = {fn[0]: fn[3] for fn in FUNCTIONS}
    fn_tracks = {fn[0]: fn[4] for fn in FUNCTIONS}

    while len(nodes) < target_size:
        fn_name = rng.choices(fn_names, weights=fn_weights, k=1)[0]
        fn_mgrs = managers_by_fn[fn_name]

        tracked_mgrs = [m for m in fn_mgrs if m[1]]
        if tracked_mgrs:
            chosen_mgr_id, chosen_track, chosen_loc = rng.choice(tracked_mgrs)
            # Bias IC location toward their manager's location so regional/team signals align
            ic_loc = chosen_loc if rng.random() < 0.70 else rng.choice(locations)
            base_ic = ic_titles[fn_name]
            prefix = "Senior " if rng.random() < 0.35 else ""
            title = f"{prefix}{base_ic} ({chosen_track})"
            ambig = False
            reason = ""
        else:
            if fn_mgrs:
                chosen_mgr_id, _, _ = rng.choice(fn_mgrs)
            else:
                chosen_mgr_id = leaders.get(fn_name) or ceo_id
            ic_loc = rng.choice(locations)
            base_ic = ic_titles[fn_name]
            prefix = "Senior " if rng.random() < 0.35 else ""
            title = f"{prefix}{base_ic}"
            ambig = len(fn_mgrs) >= 2
            reason = "Multiple unspecialized managers in function" if ambig else ""

        add_node(
            name=next_name(),
            true_title=title,
            true_function=fn_name,
            true_seniority=1,
            manager_id=chosen_mgr_id,
            tenure_months=rng.randint(1, 42),
            location=ic_loc,
            track=fn_tracks[fn_name][0] if tracked_mgrs else "",
            is_ambiguous=ambig,
            ambiguity_reason=reason,
        )

    company_meta = {
        "company_id": company_id,
        "name": f"{company_id} {industry.split()[0]} Labs",
        "industry": industry,
        "archetype": archetype,
        "employee_count": len(nodes),
    }
    return company_meta, nodes


def main(num_companies: int = 500, out_dir: str = "data", seed: int = SEED) -> None:
    """Generate a reproducible synthetic dataset for the supplied seed."""
    rng = random.Random(seed)
    out_path = Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    companies: list[dict] = []
    noisy_rows: list[dict] = []
    truth_rows: list[dict] = []

    for i in range(1, num_companies + 1):
        meta, nodes = generate_company(i, rng)
        quality = {
            "employees": len(nodes),
            "title_changed": 0,
            "department_missing": 0,
            "department_misclassified": 0,
            "location_missing": 0,
            "tenure_missing": 0,
        }

        for n in nodes:
            truth_rows.append(n)
            raw_title = (
                n["true_title"]
                if n["true_title"] == "Chief Executive Officer"
                else corrupt_title(n["true_title"], rng)
            )
            dept = "" if rng.random() < 0.20 else n["true_function"]
            if raw_title != n["true_title"]:
                quality["title_changed"] += 1
            if not dept:
                quality["department_missing"] += 1
            # A small, labeled-by-ground-truth share of directory records has
            # stale/misclassified departments, missing locations or tenure.
            if dept and rng.random() < 0.035:
                dept = rng.choice([fn[0] for fn in FUNCTIONS if fn[0] != n["true_function"]])
                quality["department_misclassified"] += 1
            location = "" if rng.random() < 0.07 else n["location"]
            tenure = "" if rng.random() < 0.06 else n["tenure_months"]
            if not location:
                quality["location_missing"] += 1
            if tenure == "":
                quality["tenure_missing"] += 1
            noisy_rows.append({
                "employee_id": n["employee_id"],
                "company_id": n["company_id"],
                "full_name": n["full_name"],
                "raw_title": raw_title,
                "department": dept,
                "location": location,
                "tenure_months": tenure,
            })

        # Expose the synthetic input's known corruption profile for the app.
        # This is generator-side metadata, never an inference feature.
        quality["title_changed_pct"] = round(100 * quality["title_changed"] / len(nodes), 1)
        quality["department_missing_pct"] = round(100 * quality["department_missing"] / len(nodes), 1)
        quality["department_misclassified_pct"] = round(100 * quality["department_misclassified"] / len(nodes), 1)
        quality["location_missing_pct"] = round(100 * quality["location_missing"] / len(nodes), 1)
        quality["tenure_missing_pct"] = round(100 * quality["tenure_missing"] / len(nodes), 1)
        meta["data_quality"] = quality
        companies.append(meta)

    assert len(companies) >= 500, "The take-home dataset must contain at least 500 companies."
    assert all(int(c["employee_count"]) >= 100 for c in companies), "Every company must have at least 100 employees."
    assert len({r["employee_id"] for r in noisy_rows}) == len(noisy_rows), "Employee IDs must be unique."

    with (out_path / "companies.json").open("w", encoding="utf-8") as f:
        json.dump(companies, f, indent=2)

    noisy_fields = [
        "employee_id", "company_id", "full_name", "raw_title",
        "department", "location", "tenure_months",
    ]
    with (out_path / "employees_noisy.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=noisy_fields)
        writer.writeheader()
        writer.writerows(noisy_rows)

    truth_fields = [
        "employee_id", "company_id", "true_manager_id", "true_function",
        "true_seniority", "is_ambiguous", "ambiguity_reason",
    ]
    with (out_path / "ground_truth.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=truth_fields)
        writer.writeheader()
        writer.writerows([{k: r[k] for k in truth_fields} for r in truth_rows])

    print(f"Generated {len(companies)} companies and {len(noisy_rows)} employee records in '{out_dir}/' (seed={seed}).")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Generate synthetic org-chart data.")
    parser.add_argument("--num-companies", type=int, default=500)
    parser.add_argument("--out-dir", default="data")
    parser.add_argument("--seed", type=int, default=SEED)
    args = parser.parse_args()
    main(args.num_companies, args.out_dir, args.seed)