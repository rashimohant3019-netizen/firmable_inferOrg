import csv
import json
import os
import re
from collections import defaultdict
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"


def load_dataset() -> tuple[list[dict], dict, dict[str, str]]:
    """Load only small metadata at startup; company employees are loaded on demand."""
    companies_path = DATA_DIR / "companies.json"
    index_path = DATA_DIR / "inferred_org_index.json"
    if not companies_path.exists() or not index_path.exists():
        raise RuntimeError(
            "Missing sharded inference files. Run `python infer_org.py --data-dir data` "
            "to create inferred_org_index.json and inferred_org_by_company/."
        )
    companies = json.loads(companies_path.read_text(encoding="utf-8"))
    index = json.loads(index_path.read_text(encoding="utf-8"))
    return companies, index.get("modes_summary", {}), index.get("company_files", {})


COMPANIES, MODES_SUMMARY, COMPANY_FILES = load_dataset()
COMPANIES_BY_ID = {c["company_id"]: c for c in COMPANIES}


@lru_cache(maxsize=2)
def load_company_employees(company_id: str) -> tuple[dict, ...]:
    """Load/cache at most two company shards to cap worker memory."""
    relative = COMPANY_FILES.get(company_id)
    if not relative:
        return tuple()
    shard_path = (DATA_DIR / relative).resolve()
    # Prevent a malformed index from escaping the configured data directory.
    if DATA_DIR.resolve() not in shard_path.parents:
        raise RuntimeError("Invalid company shard path in inference index")
    with shard_path.open(encoding="utf-8") as f:
        records = json.load(f)
    return tuple(records)

HTML_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Org Chart Inference Explorer</title>
  <style>
    :root {
      --bg: #f8fafc;
      --surface: #ffffff;
      --surface-subtle: #f1f5f9;
      --border: #e2e8f0;
      --text: #0f172a;
      --muted: #475569;
      --accent: #1d4ed8;
      --accent-soft: #eff6ff;
      --ok-bg: #ecfdf5;
      --ok-text: #065f46;
      --warn-bg: #fffbeb;
      --warn-text: #92400e;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: Inter, system-ui, -apple-system, sans-serif;
      background: var(--bg);
      color: var(--text);
    }
    header {
      background: var(--surface);
      border-bottom: 1px solid var(--border);
      padding: 14px 24px;
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
    }
    .brand h1 { margin: 0; font-size: 18px; font-weight: 650; }
    .brand p { margin: 2px 0 0; font-size: 12px; color: var(--muted); }
    .controls { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; }
    select, input {
      background: var(--surface);
      border: 1px solid var(--border);
      color: var(--text);
      border-radius: 8px;
      padding: 7px 10px;
      font-size: 13px;
    }
    .mode-group {
      display: inline-flex;
      border: 1px solid var(--border);
      border-radius: 8px;
      overflow: hidden;
      background: var(--surface-subtle);
    }
    .mode-btn {
      border: none;
      background: transparent;
      padding: 7px 12px;
      font-size: 12.5px;
      font-weight: 600;
      color: var(--muted);
      cursor: pointer;
    }
    .mode-btn.active {
      background: var(--accent);
      color: #ffffff;
    }
    .action-btn {
      border: 1px solid var(--border);
      background: var(--surface);
      color: var(--text);
      border-radius: 8px;
      padding: 7px 12px;
      font-size: 12.5px;
      font-weight: 600;
      cursor: pointer;
    }
    .action-btn:hover {
      border-color: var(--accent);
      background: var(--accent-soft);
      color: var(--accent);
    }
    .metrics-bar {
      padding: 10px 24px;
      background: var(--surface-subtle);
      border-bottom: 1px solid var(--border);
      font-size: 12.5px;
      color: var(--muted);
      display: flex;
      flex-wrap: wrap;
      gap: 16px;
    }
    .workspace-banner {
      max-width: 1440px;
      margin: 18px auto 0;
      padding: 12px 18px;
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 12px;
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
    }
    .banner-company {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 8px;
    }
    .banner-title {
      font-size: 15px;
      font-weight: 700;
    }
    .banner-sub {
      font-size: 12.5px;
      color: var(--muted);
    }
    .layout {
      display: grid;
      grid-template-columns: 1.5fr 1fr;
      gap: 20px;
      padding: 16px 24px 24px;
      max-width: 1440px;
      margin: 0 auto;
    }
    @media (max-width: 960px) {
      .workspace-banner { margin: 16px 16px 0; }
      .layout { grid-template-columns: 1fr; padding: 14px 16px 20px; }
    }
    .card {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 16px;
    }
    .card h2 {
      margin: 0 0 12px;
      font-size: 15px;
      font-weight: 650;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
    }
    .h2-meta {
      font-size: 12px;
      font-weight: 500;
      color: var(--muted);
    }
    .node-row {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      padding: 8px 10px;
      border: 1px solid var(--border);
      border-radius: 8px;
      margin-top: 6px;
      background: var(--surface);
      cursor: pointer;
    }
    .node-row:hover { border-color: var(--accent); background: var(--accent-soft); }
    .node-main { min-width: 0; }
    .node-name { font-size: 13px; font-weight: 600; }
    .node-title { font-size: 12px; color: var(--muted); }
    .badges { display: flex; flex-wrap: wrap; gap: 5px; align-items: center; }
    .badge {
      font-size: 11px;
      padding: 2px 7px;
      border-radius: 999px;
      background: var(--surface-subtle);
      color: var(--text);
      border: 1px solid var(--border);
      white-space: nowrap;
    }
    .badge.ok { background: var(--ok-bg); color: var(--ok-text); border-color: #a7f3d0; }
    .badge.warn { background: var(--warn-bg); color: var(--warn-text); border-color: #fde68a; }
    .badge.scope { background: var(--accent-soft); color: var(--accent); border-color: #bfdbfe; font-weight: 600; }
    .children {
      margin-left: 18px;
      padding-left: 10px;
      border-left: 1px dashed #cbd5e1;
    }
    .inspector-box {
      position: sticky;
      top: 16px;
    }
    .kv {
      display: grid;
      grid-template-columns: 120px 1fr;
      gap: 6px 10px;
      font-size: 12.5px;
      margin-bottom: 16px;
    }
    .kv .k { color: var(--muted); }
    .unresolved-list {
      max-height: 360px;
      overflow-y: auto;
      display: flex;
      flex-direction: column;
      gap: 8px;
    }
    .reason-text { font-size: 11.5px; color: var(--muted); margin-top: 3px; }

    :root { --bg:#f5f7fb; --surface:#fff; --surface-subtle:#f1f5f9; --border:#dce3ed; --text:#172033; --muted:#64748b; --accent:#2457d6; --accent-soft:#edf3ff; --ok-bg:#e9f9f1; --ok-text:#08744b; --warn-bg:#fff7e6; --warn-text:#9a5b00; --shadow:0 8px 24px rgba(15,23,42,.045); }
    body { background:var(--bg); }
    header { position:sticky; top:0; z-index:20; padding:16px clamp(16px,3vw,36px); box-shadow:0 2px 10px rgba(15,23,42,.035); }
    .brand h1 {font-size:21px; letter-spacing:-.45px;} .brand p {font-size:12.5px;}
    .controls {gap:8px;} #companySelect {min-width:280px;} #deptFilter {min-width:145px;} #searchInput {min-width:210px;}
    select,input {min-height:38px; border-radius:10px;} button {transition:all .15s ease;}
    .metrics-bar {padding:14px clamp(16px,3vw,36px); background:transparent; border:0; display:grid; grid-template-columns:repeat(5,minmax(0,1fr)); gap:10px;}
    .metric-card {background:var(--surface); border:1px solid var(--border); border-radius:12px; padding:12px 14px; box-shadow:var(--shadow); min-width:0;}
    .metric-label {font-size:11px; color:var(--muted); font-weight:600; text-transform:uppercase; letter-spacing:.045em;}
    .metric-value {font-size:22px; line-height:1.25; font-weight:750; margin-top:5px; letter-spacing:-.5px;}
    .metric-note {font-size:11px; color:var(--muted); margin-top:3px;}
    .workspace-banner {margin-top:2px; box-shadow:var(--shadow);}
    .layout {grid-template-columns:minmax(0,1.55fr) minmax(340px,1fr); gap:16px; padding-top:16px; align-items:start;}
    .card {box-shadow:var(--shadow); border-radius:14px; padding:18px;}
    .card h2 {font-size:15px; margin-bottom:14px;}
    .node-row {padding:10px 12px; border-radius:10px; margin-top:7px; min-height:58px;}
    .node-row.selected {border-color:var(--accent); background:var(--accent-soft); box-shadow:0 0 0 2px rgba(36,87,214,.08);}
    .node-name {font-size:13px;} .node-title {margin-top:2px;}
    .node-main {flex:1;} .badges {justify-content:flex-end;}
    .children {margin-left:20px; padding-left:12px; border-left:1px solid #cbd5e1;}
    .node-head {display:flex; align-items:center; gap:7px; min-width:0;}
    .tree-toggle {border:1px solid var(--border); background:#fff; border-radius:6px; width:22px; height:22px; flex:0 0 22px; cursor:pointer; color:var(--muted); padding:0; line-height:1;}
    .tree-toggle:hover {border-color:var(--accent); color:var(--accent);}
    .inspector-box {position:sticky; top:94px; display:flex; flex-direction:column; gap:14px; min-width:0;}
    .inspector-box .card {margin:0!important;}
    .kv {grid-template-columns:110px minmax(0,1fr); font-size:12px; line-height:1.45;}
    .unresolved-list {max-height:460px; gap:7px; padding-right:3px;}
    .unresolved-toolbar {display:flex; flex-wrap:wrap; gap:7px; margin-bottom:10px;}
    .unresolved-toolbar input,.unresolved-toolbar select {min-width:0; flex:1; width:100%;}
    .unresolved-item {border:1px solid var(--border); border-radius:10px; padding:10px 11px; cursor:pointer; background:#fff;}
    .unresolved-item:hover,.unresolved-item.selected {border-color:var(--accent); background:var(--accent-soft);}
    .reason-text {line-height:1.45; overflow-wrap:anywhere;}
    .coverage-note {margin:0 24px 4px; padding:10px 13px; border:1px solid #f3d28b; border-radius:10px; background:#fff9eb; color:#80520b; font-size:12px;}
    .empty-state {padding:22px 14px; text-align:center; color:var(--muted); font-size:12.5px; border:1px dashed var(--border); border-radius:10px;}
    .section-subtitle {font-size:11px;color:var(--muted);font-weight:500;}
    .signal-list {display:flex;flex-direction:column;gap:8px;}
    .signal-item {border:1px solid var(--border);border-radius:9px;padding:9px 10px;background:#fff;font-size:12px;line-height:1.45;}
    .signal-item strong {display:block;margin-bottom:2px;}
    .candidate-list {display:flex;flex-direction:column;gap:8px;margin-top:8px;}
    .candidate-card {border:1px solid var(--border);border-radius:9px;padding:9px 10px;background:#fff;}
    .candidate-head {display:flex;justify-content:space-between;gap:8px;align-items:center;font-size:12px;font-weight:650;}
    .score-track {height:6px;background:#e8edf5;border-radius:99px;overflow:hidden;margin:7px 0;}
    .score-fill {height:100%;background:var(--accent);border-radius:99px;}
    .candidate-reasons {font-size:11px;color:var(--muted);line-height:1.45;}
    .mini-btn {border:1px solid var(--border);background:#fff;border-radius:8px;padding:7px 9px;font-size:11px;font-weight:650;cursor:pointer;}
    .mini-btn:hover {border-color:var(--accent);color:var(--accent);}
    .quality-grid {display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:7px;}
    .quality-cell {background:var(--surface-subtle);border-radius:8px;padding:8px;}
    .quality-cell strong {display:block;font-size:16px;}
    .quality-cell span {font-size:10.5px;color:var(--muted);}
    @media(max-width:1100px){.metrics-bar{grid-template-columns:repeat(3,minmax(0,1fr));}.layout{grid-template-columns:minmax(0,1.2fr) minmax(310px,1fr);}}
    @media(max-width:820px){header{position:static}.layout{grid-template-columns:1fr}.inspector-box{position:static}.metrics-bar{grid-template-columns:repeat(2,minmax(0,1fr));}.controls{width:100%}.controls>*{flex:1 1 145px}#companySelect{min-width:100%}.workspace-banner{margin-left:12px;margin-right:12px}}
    @media(max-width:480px){.metrics-bar{grid-template-columns:repeat(2,minmax(0,1fr));padding:10px 12px}.metric-value{font-size:19px}.layout{padding:12px}.card{padding:13px}.node-row{align-items:flex-start;flex-direction:column}.badges{justify-content:flex-start}.children{margin-left:10px;padding-left:8px}.kv{grid-template-columns:1fr;gap:2px}.kv .k{font-weight:650;margin-top:6px}}

  </style>
</head>
<body>
  <header>
    <div class="brand">
      <h1>Org Chart Inference Explorer</h1>
      <p>Precision-first reporting line inference with explicit abstention on ambiguous edges</p>
    </div>
    <div class="controls">
      <select id="companySelect" aria-label="Select Company"></select>
      <select id="deptFilter" aria-label="Filter by Function">
        <option value="all">All Functions</option>
        <option value="Executive">Executive</option>
        <option value="Engineering">Engineering</option>
        <option value="Data & AI">Data & AI</option>
        <option value="Security">Security</option>
        <option value="Sales & RevOps">Sales & RevOps</option>
        <option value="Marketing">Marketing</option>
        <option value="Product">Product</option>
        <option value="Finance & Ops">Finance & Ops</option>
        <option value="Unknown">Unknown</option>
      </select>
      <input id="searchInput" type="text" placeholder="Filter people in company..." aria-label="Search within selected company" />
      <div class="mode-group">
        <button id="btnStrict" class="mode-btn active" onclick="setMode('strict')">High-Precision</button>
        <button id="btnBest" class="mode-btn" onclick="setMode('best_effort')">Best-Effort</button>
      </div>
      <button id="btnExportCsv" class="action-btn" onclick="exportFilteredCsv()">Export CSV</button>
    </div>
  </header>

  <div class="metrics-bar" id="metricsBar"><div class="metric-card">Loading dataset metrics...</div></div>
  <div id="coverageNotice"></div>

  <div class="workspace-banner" id="workspaceBanner">
    <div class="banner-company">
      <span class="badge scope">Active Account</span>
      <span class="banner-title" id="bannerCompanyName">Loading company...</span>
      <span class="banner-sub" id="bannerCompanyMeta"></span>
    </div>
    <div class="badges" id="bannerFilterSummary"></div>
  </div>

  <div class="layout">
    <div class="card">
      <h2>
        <span>Inferred Reporting Hierarchy</span>
        <span class="h2-meta" id="treeCompanyTag"></span>
      </h2>
      <div id="treeContainer">Loading...</div>
    </div>

    <div class="inspector-box">
      <div class="card" style="margin-bottom: 16px;">
        <h2>
          <span>Selected Employee</span>
          <span class="h2-meta" id="inspectorCompanyTag"></span>
        </h2>
        <div id="inspectorBody" class="reason-text">Click any person in the tree or unresolved list to inspect confidence and rationale.</div>
      </div>

      <div class="card">
        <h2><span>Decision Audit</span><span class="h2-meta">Top candidate evidence</span></h2>
        <div id="decisionAudit" class="reason-text">Select an employee to compare eligible manager candidates.</div>
      </div>

      <div class="card">
        <h2><span>Org-design Signals</span><span class="h2-meta">Heuristics · review prompts</span></h2>
        <div id="orgSignals" class="signal-list">Loading signals...</div>
      </div>

      <div class="card">
        <h2><span>Input Data Quality</span><span class="h2-meta">Synthetic generator profile</span></h2>
        <div id="dataQuality" class="reason-text">Loading data-quality profile...</div>
      </div>

      <div class="card">
        <h2>
          <span>Unresolved / Abstained (<span id="unresolvedCount">0</span>)</span>
          <span class="h2-meta" id="unresolvedCompanyTag"></span>
        </h2>
        <div class="unresolved-toolbar">
          <button class="mini-btn" onclick="exportReviewQueue()">Export human-review queue</button>
          <input id="unresolvedSearch" type="text" placeholder="Search unresolved employees..." aria-label="Search unresolved employees" />
          <select id="reasonFilter" aria-label="Filter abstention reason"><option value="all">All reasons</option><option value="low_confidence">Low confidence</option><option value="peer_manager_tie">Peer manager tie</option><option value="no_candidate">No eligible candidate</option><option value="other">Other</option></select>
        </div>
        <div id="unresolvedContainer" class="unresolved-list"></div>
      </div>
    </div>
  </div>

  <script>
    let currentMode = "strict";
    let currentData = null;

    function personaTag(node) {
      if (node.inferred_seniority >= 4) return "Economic Buyer";
      if (node.inferred_function === "Data & AI" && node.inferred_seniority >= 2) return "Data Lead";
      if (node.inferred_function === "Security" && node.inferred_seniority >= 2) return "Security Lead";
      if (node.inferred_seniority === 2) return "Manager / Champion";
      return null;
    }

    function countTreeNodes(nodes) {
      let total = 0;
      for (const n of nodes || []) {
        total += 1 + countTreeNodes(n.reports || []);
      }
      return total;
    }

    function resetInspector(companyId) {
      document.getElementById("inspectorCompanyTag").textContent = companyId || "";
      document.getElementById("inspectorBody").innerHTML =
        "Click any person in the tree or unresolved list to inspect confidence and rationale.";
    }

    function csvEscape(val) {
      const s = String(val ?? "");
      const needsQuotes = s.includes(",") || s.includes('"') || s.includes("\\n") || s.includes("\\r");
      return needsQuotes ? `"${s.replace(/"/g, '""')}"` : s;
    }

    function exportFilteredCsv() {
      if (!currentData || !currentData.employees_by_id) return;
      const dept = document.getElementById("deptFilter").value.trim().toLowerCase();
      const search = document.getElementById("searchInput").value.trim().toLowerCase();
      const comp = currentData.company;
      const allEmps = Object.values(currentData.employees_by_id);

      const filtered = allEmps.filter(n => {
        if (dept && dept !== "all" && (n.inferred_function || "").toLowerCase() !== dept) return false;
        if (search) {
          const hay = `${escapeHtml(n.full_name)} ${escapeHtml(n.raw_title)} ${escapeHtml(n.inferred_function)}`.toLowerCase();
          if (!hay.includes(search)) return false;
        }
        return true;
      });

      const headers = [
        "company_id", "company_name", "mode", "employee_id", "full_name",
        "raw_title", "inferred_function", "inferred_seniority", "persona",
        "status", "pred_manager_id", "pred_manager_name", "confidence", "reason"
      ];

      const rows = filtered.map(n => {
        const mgr = n.pred_manager_id ? currentData.employees_by_id[n.pred_manager_id] : null;
        return [
          comp.company_id,
          comp.name,
          currentMode,
          n.employee_id,
          n.full_name,
          n.raw_title,
          n.inferred_function,
          n.inferred_seniority,
          personaTag(n) || "",
          n.status,
          n.pred_manager_id || "",
          mgr ? mgr.full_name : "",
          n.confidence ?? "",
          n.reason || ""
        ].map(csvEscape).join(",");
      });

      const csvContent = [headers.join(","), ...rows].join("\\n");
      const blob = new Blob([csvContent], { type: "text/csv;charset=utf-8;" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${comp.company_id}_${currentMode}_org_leads.csv`;
      a.click();
      URL.revokeObjectURL(url);
    }

    function setMode(mode) {
      currentMode = mode;
      document.getElementById("btnStrict").classList.toggle("active", mode === "strict");
      document.getElementById("btnBest").classList.toggle("active", mode === "best_effort");
      loadOrg();
    }

    async function loadCompanies() {
      const res = await fetch("/api/companies");
      const companies = await res.json();
      const sel = document.getElementById("companySelect");
      sel.innerHTML = companies.map(c =>
        `<option value="${escapeHtml(c.company_id)}">${escapeHtml(c.company_id)} — ${escapeHtml(c.name)} (${escapeHtml(c.archetype)}, ${Number(c.employee_count || 0)})</option>`
      ).join("");
      sel.addEventListener("change", loadOrg);
      document.getElementById("deptFilter").addEventListener("change", loadOrg);
      document.getElementById("searchInput").addEventListener("input", loadOrg);
      document.getElementById("unresolvedSearch").addEventListener("input", renderUnresolved);
      document.getElementById("reasonFilter").addEventListener("change", renderUnresolved);
      await loadOrg();
    }

    function escapeHtml(value) {
      return String(value ?? "").replace(/[&<>"']/g, ch => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;", "'":"&#39;"}[ch]));
    }

    function renderNode(node) {
      const tag = personaTag(node);
      const confPct = Math.round((node.confidence || 0) * 100);
      const badgeClass = node.status === "root" || confPct >= 80 ? "ok" : "badge";
      const reports = node.reports || [];
      const collapsed = window.collapsedNodes?.has(node.employee_id);
      const reportsHtml = (!collapsed ? reports.map(renderNode).join("") : "");
      const selected = window.selectedEmployeeId === node.employee_id ? "selected" : "";
      const id = escapeHtml(node.employee_id);
      return `
        <div>
          <div class="node-row ${selected}" data-employee-id="${id}" role="button" tabindex="0" aria-label="Inspect ${escapeHtml(node.full_name)}">
            <div class="node-main"><div class="node-head">
              ${reports.length ? `<button class="tree-toggle" data-toggle-id="${id}" aria-label="${collapsed ? "Expand" : "Collapse"} reports">${collapsed ? "+" : "−"}</button>` : "<span style='width:22px;flex:0 0 22px'></span>"}
              <div><div class="node-name">${escapeHtml(node.full_name)}</div><div class="node-title">${escapeHtml(node.raw_title)}</div></div>
            </div></div>
            <div class="badges"><span class="badge">${escapeHtml(node.inferred_function)}</span>${tag ? `<span class="badge">${escapeHtml(tag)}</span>` : ""}<span class="badge ${badgeClass}">${node.status === "root" ? "CEO Root" : confPct + "% conf"}</span></div>
          </div>
          ${reportsHtml ? `<div class="children">${reportsHtml}</div>` : ""}
        </div>`;
    }

    function inspectEmployee(empId) {
      if (!currentData || !currentData.employees_by_id[empId]) return;
      const n = currentData.employees_by_id[empId];
      window.selectedEmployeeId = empId;
      document.querySelectorAll("[data-employee-id]").forEach(el => el.classList.toggle("selected", el.dataset.employeeId === empId));
      document.querySelectorAll(".unresolved-item").forEach(el => el.classList.toggle("selected", el.dataset.employeeId === empId));
      const mgr = n.pred_manager_id ? currentData.employees_by_id[n.pred_manager_id] : null;
      const candNames = (n.candidate_ids || []).map(cid => {
        const c = currentData.employees_by_id[cid];
        return c ? `${c.full_name} (${c.raw_title})` : cid;
      });

      const details = n.candidate_details || [];
      document.getElementById("decisionAudit").innerHTML = details.length ? `
        <div class="section-subtitle">Scores are evidence indices, not probabilities. Only eligible candidates are shown.</div>
        <div class="candidate-list">${details.map((d, idx) => {
          const c = currentData.employees_by_id[d.employee_id];
          const score = Math.max(0, Math.min(1, Number(d.score || 0)));
          return `<div class="candidate-card">
            <div class="candidate-head"><span>${idx + 1}. ${escapeHtml(c ? c.full_name : d.employee_id)}</span><span>${Math.round(score * 100)} / 100</span></div>
            <div class="node-title">${escapeHtml(c ? c.raw_title : "Candidate")}</div>
            <div class="score-track"><div class="score-fill" style="width:${Math.round(score * 100)}%"></div></div>
            <div class="candidate-reasons">${escapeHtml(String(d.reasons || "").replaceAll("+", " · "))}</div>
          </div>`;
        }).join("")}</div>` : `<div class="empty-state">No eligible manager candidates were retained for this employee.</div>`;

      document.getElementById("inspectorCompanyTag").textContent = currentData.company.company_id;
      document.getElementById("inspectorBody").innerHTML = `
        <div class="kv">
          <div class="k">Company</div><div><strong>${escapeHtml(currentData.company.name)}</strong> (${escapeHtml(currentData.company.company_id)})</div>
          <div class="k">Name</div><div><strong>${escapeHtml(n.full_name)}</strong> (${escapeHtml(n.employee_id)})</div>
          <div class="k">Raw Title</div><div>${escapeHtml(n.raw_title)}</div>
          <div class="k">Function / Tier</div><div>${escapeHtml(n.inferred_function)} · Seniority ${n.inferred_seniority}</div>
          <div class="k">Location / Tenure</div><div>${escapeHtml(n.location)} · ${n.tenure_months} mos</div>
          <div class="k">Status</div><div><span class="badge ${n.status === 'abstained' ? 'warn' : 'ok'}">${n.status}</span></div>
          <div class="k">Inferred Manager</div><div>${mgr ? `${escapeHtml(mgr.full_name)} — ${escapeHtml(mgr.raw_title)}` : "None (Abstained / Root)"}</div>
          <div class="k">Confidence</div><div>${Math.round((n.confidence || 0) * 100)}%</div>
          <div class="k">Rationale</div><div>${escapeHtml(n.reason)}</div>
          <div class="k">Top Candidates</div><div>${candNames.length ? candNames.map(escapeHtml).join("<br/>") : "—"}</div>
          <div class="k">Score margin</div><div>${n.score_margin == null ? "—" : Number(n.score_margin).toFixed(3)}</div>
        </div>
        <button class="mini-btn" onclick="copyDecisionSummary('${escapeHtml(n.employee_id)}')">Copy decision summary</button>
        <div class="section-subtitle" style="margin-top:7px">Confidence is an evidence-strength index, not a calibrated probability.</div>
      `;
    }

    async function copyDecisionSummary(empId) {
      const n = currentData?.employees_by_id?.[empId];
      if (!n) return;
      const manager = n.pred_manager_id ? currentData.employees_by_id[n.pred_manager_id] : null;
      const candidates = (n.candidate_details || []).map((d, i) => {
        const c = currentData.employees_by_id[d.employee_id];
        return `${i + 1}. ${c?.full_name || d.employee_id}: ${Number(d.score).toFixed(3)} — ${d.reasons}`;
      }).join("\\n");
      const summary = [
        `Company: ${currentData.company.name} (${currentData.company.company_id})`,
        `Employee: ${n.full_name} — ${n.raw_title}`,
        `Mode: ${currentMode}`, `Status: ${n.status}`,
        `Predicted manager: ${manager ? manager.full_name : "None"}`,
        `Evidence index: ${n.confidence}`, `Reason: ${n.reason}`,
        `Candidate audit:\\n${candidates || "No eligible candidates"}`
      ].join("\\n");
      try { await navigator.clipboard.writeText(summary); }
      catch (err) { window.prompt("Copy decision summary", summary); }
    }


    function reasonGroup(reason) {
      const r = String(reason || "").toLowerCase();
      if (r.includes("low_confidence")) return "low_confidence";
      if (r.includes("peer_manager_tie") || r.includes("tie")) return "peer_manager_tie";
      if (r.includes("no_candidate") || r.includes("no_eligible") || r.includes("no_manager")) return "no_candidate";
      return "other";
    }

    function renderUnresolved() {
      if (!currentData) return;
      const query = (document.getElementById("unresolvedSearch")?.value || "").trim().toLowerCase();
      const reason = document.getElementById("reasonFilter")?.value || "all";
      const items = (currentData.unresolved || []).filter(u => {
        const hay = `${u.full_name} ${u.raw_title} ${u.inferred_function} ${u.reason}`.toLowerCase();
        return (!query || hay.includes(query)) && (reason === "all" || reasonGroup(u.reason) === reason);
      });
      document.getElementById("unresolvedContainer").innerHTML = items.length ? items.map(u => `
        <div class="unresolved-item ${window.selectedEmployeeId === u.employee_id ? "selected" : ""}" data-employee-id="${escapeHtml(u.employee_id)}" role="button" tabindex="0">
          <div class="node-name">${escapeHtml(u.full_name)} <span class="badge warn">abstained</span></div>
          <div class="node-title">${escapeHtml(u.raw_title)} · ${escapeHtml(u.inferred_function)}</div>
          <div class="reason-text">${escapeHtml(u.reason)}</div>
        </div>`).join("") : `<div class="empty-state">No employees match these unresolved filters.</div>`;
      document.getElementById("unresolvedContainer").querySelectorAll("[data-employee-id]").forEach(el => {
        el.addEventListener("click", () => inspectEmployee(el.dataset.employeeId));
        el.addEventListener("keydown", ev => { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); inspectEmployee(el.dataset.employeeId); } });
      });
    }

    function renderOrgSignals() {
      if (!currentData) return;
      const employees = Object.values(currentData.employees_by_id || {});
      const directReports = new Map();
      const functionStats = new Map();
      for (const e of employees) {
        if (e.pred_manager_id) directReports.set(e.pred_manager_id, (directReports.get(e.pred_manager_id) || 0) + 1);
        const fn = e.inferred_function || "Unknown";
        const stat = functionStats.get(fn) || { total: 0, unresolved: 0 };
        stat.total += 1; if (e.status === "abstained") stat.unresolved += 1;
        functionStats.set(fn, stat);
      }
      const leaders = employees.filter(e => Number(e.inferred_seniority) >= 2);
      const overloaded = leaders.map(e => ({ ...e, reports: directReports.get(e.employee_id) || 0 }))
        .filter(e => e.reports >= 12).sort((a,b) => b.reports-a.reports).slice(0,3);
      const highReview = [...functionStats.entries()].map(([fn,s]) => ({fn,...s,rate:s.total?s.unresolved/s.total:0}))
        .filter(x => x.total >= 8 && x.rate >= 0.20).sort((a,b)=>b.rate-a.rate).slice(0,3);
      const zeroReportLeaders = leaders.filter(e => !directReports.get(e.employee_id)).length;
      const signals = [];
      if (overloaded.length) overloaded.forEach(e => signals.push(`<div class="signal-item"><strong>Potential span-of-control review</strong>${escapeHtml(e.full_name)} has ${e.reports} inferred direct reports. This is a configurable heuristic, not proof of an issue.</div>`));
      if (highReview.length) highReview.forEach(x => signals.push(`<div class="signal-item"><strong>Human review opportunity · ${escapeHtml(x.fn)}</strong>${x.unresolved} of ${x.total} employees are unresolved (${Math.round(x.rate*100)}%). Review missing or ambiguous title and team signals.</div>`));
      if (zeroReportLeaders) signals.push(`<div class="signal-item"><strong>Leadership roles without inferred reports</strong>${zeroReportLeaders} manager/director-level profiles have no accepted direct reports in this view. Could reflect incomplete data or an individual-contributor title.</div>`);
      if (!signals.length) signals.push(`<div class="signal-item"><strong>No prominent review signals</strong>No span or unresolved-rate heuristics crossed the current thresholds.</div>`);
      document.getElementById("orgSignals").innerHTML = signals.join("");

      const q = currentData.company.data_quality;
      document.getElementById("dataQuality").innerHTML = q ? `
        <div class="section-subtitle" style="margin-bottom:8px">Known synthetic input perturbations. These counts describe generated source data, not inferred errors.</div>
        <div class="quality-grid">
          <div class="quality-cell"><strong>${q.title_changed_pct}%</strong><span>Titles changed</span></div>
          <div class="quality-cell"><strong>${q.department_missing_pct}%</strong><span>Department missing</span></div>
          <div class="quality-cell"><strong>${q.department_misclassified_pct}%</strong><span>Department misclassified</span></div>
          <div class="quality-cell"><strong>${q.location_missing_pct}%</strong><span>Location missing</span></div>
          <div class="quality-cell"><strong>${q.tenure_missing_pct}%</strong><span>Tenure missing</span></div>
        </div>` : `<div class="empty-state">Regenerate the dataset with the updated generator to display its quality profile.</div>`;
    }

    function exportReviewQueue() {
      if (!currentData) return;
      const headers = ["company_id","employee_id","full_name","raw_title","function","reason","top_score","score_margin","candidate_ids"];
      const rows = (currentData.unresolved || []).map(e => [currentData.company.company_id,e.employee_id,e.full_name,e.raw_title,e.inferred_function,e.reason,e.top_score,e.score_margin,(e.candidate_ids||[]).join("|")].map(csvEscape).join(","));
      const blob = new Blob([[headers.join(","),...rows].join("\\n")],{type:"text/csv;charset=utf-8;"});
      const url = URL.createObjectURL(blob); const a = document.createElement("a");
      a.href=url; a.download=`${currentData.company.company_id}_${currentMode}_human_review_queue.csv`; a.click(); URL.revokeObjectURL(url);
    }

    async function loadOrg() {
      const cid = document.getElementById("companySelect").value;
      const dept = document.getElementById("deptFilter").value;
      const search = document.getElementById("searchInput").value.trim();
      if (!cid) return;

      const url = `/api/companies/${encodeURIComponent(cid)}/org?mode=${encodeURIComponent(currentMode)}&department=${encodeURIComponent(dept)}&search=${encodeURIComponent(search)}`;
      const res = await fetch(url);
      currentData = await res.json();
      renderOrgSignals();

      const ms = currentData.mode_summary || {};
      const comp = currentData.company;
      const treeCount = countTreeNodes(currentData.trees);
      const unres = currentData.unresolved || [];

      resetInspector(comp.company_id);

      const loadedCount = Object.keys(currentData.employees_by_id || {}).length;
      const predictedCount = Object.values(currentData.employees_by_id || {}).filter(e => e.status === "predicted").length;
      const rootCount = Object.values(currentData.employees_by_id || {}).filter(e => e.status === "root").length;
      const abstainedCount = Object.values(currentData.employees_by_id || {}).filter(e => e.status === "abstained").length;
      const notLoaded = Math.max(0, Number(comp.employee_count || 0) - loadedCount);
      document.getElementById("metricsBar").innerHTML = `
        <div class="metric-card"><div class="metric-label">Employees in company</div><div class="metric-value">${Number(comp.employee_count || 0).toLocaleString()}</div><div class="metric-note">Company metadata count</div></div>
        <div class="metric-card"><div class="metric-label">Loaded records</div><div class="metric-value">${loadedCount.toLocaleString()}</div><div class="metric-note">${rootCount} root · ${predictedCount} assigned</div></div>
        <div class="metric-card"><div class="metric-label">In hierarchy</div><div class="metric-value">${treeCount.toLocaleString()}</div><div class="metric-note">Includes root employee(s)</div></div>
        <div class="metric-card"><div class="metric-label">Abstained</div><div class="metric-value">${abstainedCount.toLocaleString()}</div><div class="metric-note">No reporting edge accepted</div></div>
        <div class="metric-card"><div class="metric-label">Benchmark P / R</div><div class="metric-value">${ms.precision ?? "—"} / ${ms.recall ?? "—"}</div><div class="metric-note">Precision / recall · ${ms.ambig_abstain_pct ?? "—"}% ambiguous abstention</div></div>
      `;
      document.getElementById("coverageNotice").innerHTML = notLoaded > 0
        ? `<div class="coverage-note"><strong>Data coverage warning:</strong> company metadata lists ${Number(comp.employee_count).toLocaleString()} employees, but the inference dataset contains ${loadedCount.toLocaleString()} records (${notLoaded.toLocaleString()} fewer). These records cannot be classified by the current view. Check the generator output and inference input files.</div>`
        : loadedCount > Number(comp.employee_count || 0)
          ? `<div class="coverage-note"><strong>Data validation warning:</strong> ${loadedCount} inference records exceed the company metadata count of ${comp.employee_count}. Verify the input files.</div>` : "";

      document.getElementById("bannerCompanyName").textContent = `${comp.name} (${comp.company_id})`;
      document.getElementById("bannerCompanyMeta").textContent = `· ${comp.industry} · ${comp.archetype} · ${comp.employee_count} employees`;

      const filterBits = [
        `<span class="badge">Function: ${dept === "all" ? "All" : escapeHtml(dept)}</span>`,
        search ? `<span class="badge">Search: "${search}"</span>` : "",
        `<span class="badge ok">${treeCount} in hierarchy</span>`,
        `<span class="badge warn">${unres.length} abstained</span>`,
      ].filter(Boolean).join("");
      document.getElementById("bannerFilterSummary").innerHTML = filterBits;

      document.getElementById("treeCompanyTag").textContent = `${comp.company_id} · ${treeCount} nodes`;
      document.getElementById("unresolvedCompanyTag").textContent = comp.company_id;

      const treeEl = document.getElementById("treeContainer");
      window.collapsedNodes = window.collapsedNodes || new Set();
      treeEl.innerHTML = currentData.trees.length
        ? currentData.trees.map(renderNode).join("")
        : `<div class="empty-state">No matching hierarchy nodes for this filter.</div>`;
      function bindTreeEvents() {
        treeEl.querySelectorAll("[data-employee-id]").forEach(el => {
          el.addEventListener("click", () => inspectEmployee(el.dataset.employeeId));
          el.addEventListener("keydown", ev => { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); inspectEmployee(el.dataset.employeeId); } });
        });
        treeEl.querySelectorAll("[data-toggle-id]").forEach(btn => btn.addEventListener("click", ev => {
          ev.stopPropagation(); const id = btn.dataset.toggleId;
          window.collapsedNodes.has(id) ? window.collapsedNodes.delete(id) : window.collapsedNodes.add(id);
          treeEl.innerHTML = currentData.trees.map(renderNode).join("");
          bindTreeEvents();
        }));
      }
      bindTreeEvents();

      document.getElementById("unresolvedCount").textContent = unres.length;
      renderUnresolved();
      if (!window.selectedEmployeeId || !currentData.employees_by_id[window.selectedEmployeeId]) {
        const root = Object.values(currentData.employees_by_id).find(e => e.status === "root");
        if (root) inspectEmployee(root.employee_id); else resetInspector(comp.company_id);
      } else inspectEmployee(window.selectedEmployeeId);
    }

    loadCompanies();
  </script>
</body>
</html>
"""


def build_org_payload(company_id: str, mode: str, department: str, search: str) -> dict:
    if mode not in ("strict", "best_effort"):
        mode = "strict"

    dept_clean = department.strip().lower()
    search_clean = search.strip().lower()

    raw_emps = load_company_employees(company_id)
    by_id: dict[str, dict] = {}
    children_map: dict[str, list[str]] = defaultdict(list)

    for e in raw_emps:
        m_info = e["modes"][mode]
        mgr_id = m_info.get("pred_manager_id") or ""
        node = {
            "employee_id": e["employee_id"],
            "company_id": e["company_id"],
            "full_name": e["full_name"],
            "raw_title": e["raw_title"],
            "department": e["department"],
            "location": e["location"],
            "tenure_months": e["tenure_months"],
            "inferred_function": e["inferred_function"],
            "inferred_seniority": e["inferred_seniority"],
            "flagged_ambiguous_title": e["flagged_ambiguous_title"],
            "pred_manager_id": mgr_id,
            "confidence": m_info.get("confidence", 0.0),
            "status": m_info.get("status", "abstained"),
            "reason": m_info.get("reason", ""),
            "candidate_ids": m_info.get("candidate_ids", []),
            "candidate_details": m_info.get("candidate_details", []),
            "top_score": m_info.get("top_score", 0.0),
            "score_margin": m_info.get("score_margin", 0.0),
        }
        by_id[node["employee_id"]] = node
        if mgr_id:
            children_map[mgr_id].append(node["employee_id"])

    def matches_filter(n: dict) -> bool:
        if dept_clean and dept_clean != "all" and n["inferred_function"].lower() != dept_clean:
            return False
        if search_clean:
            hay = f"{n['full_name']} {n['raw_title']} {n['inferred_function']}".lower()
            if search_clean not in hay:
                return False
        return True

    def build_tree(emp_id: str) -> dict | None:
        node = dict(by_id[emp_id])
        kids = []
        for cid in sorted(children_map.get(emp_id, [])):
            sub = build_tree(cid)
            if sub is not None:
                kids.append(sub)
        if matches_filter(node) or kids:
            node["reports"] = kids
            return node
        return None

    roots = [r for r in sorted(by_id.keys()) if by_id[r]["status"] == "root"]
    trees = [t for rid in roots if (t := build_tree(rid)) is not None]

    unresolved = [
        n for n in sorted(by_id.values(), key=lambda x: x["employee_id"])
        if n["status"] == "abstained" and matches_filter(n)
    ]

    return {
        "company": COMPANIES_BY_ID[company_id],
        "mode": mode,
        "mode_summary": MODES_SUMMARY.get(mode, {}),
        "trees": trees,
        "unresolved": unresolved,
        "employees_by_id": by_id,
    }


class OrgHandler(BaseHTTPRequestHandler):
    def _send_json(self, payload: object, status_code: int = 200) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_html(self, html: str, status_code: int = 200) -> None:
        body = html.encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)

        if path == "/":
            self._send_html(HTML_PAGE)
            return

        if path == "/api/meta":
            self._send_json({"company_count": len(COMPANIES), "modes_summary": MODES_SUMMARY})
            return

        if path == "/api/companies":
            q = (qs.get("q", [""])[0] or "").strip().lower()
            arch = (qs.get("archetype", ["all"])[0] or "all").strip().lower()
            out = [
                c for c in COMPANIES
                if (arch == "all" or c["archetype"].lower() == arch)
                and (not q or q in c["company_id"].lower() or q in c["name"].lower() or q in c["industry"].lower())
            ]
            self._send_json(out)
            return

        m = re.fullmatch(r"/api/companies/([^/]+)/org", path)
        if m:
            company_id = m.group(1)
            if company_id not in COMPANIES_BY_ID:
                self._send_json({"detail": "Company not found"}, status_code=404)
                return
            mode = (qs.get("mode", ["strict"])[0] or "strict").strip()
            dept = (qs.get("department", ["all"])[0] or "all").strip()
            search = (qs.get("search", [""])[0] or "").strip()
            self._send_json(build_org_payload(company_id, mode, dept, search))
            return

        self._send_json({"detail": "Not found"}, status_code=404)

    def log_message(self, format: str, *args) -> None:
        return


def main() -> None:
    host = os.environ.get("HOST", "0.0.0.0")
    port = int(os.environ.get("PORT", "8000"))
    server = ThreadingHTTPServer((host, port), OrgHandler)
    print(f"Serving Org Chart Inference Explorer at http://{host}:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down server.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()