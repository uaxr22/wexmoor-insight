"""Build test evidence (Markdown + HTML) from JUnit results and the test case register.

    python tools/build_evidence_report.py --junit reports/junit.xml [--junit reports/dax-junit.xml] \
        --control powerbi/data/etl_control.csv --out reports

Produces reports/test_evidence.md, reports/test_evidence.html and reports/tc_results.json.
Test case status: PASS if every mapped test passed; FAIL if any failed; NOT RUN if none ran.
"""
from __future__ import annotations

import argparse
import csv
import html
import json
import os
import platform
import subprocess
import xml.etree.ElementTree as ET
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def parse_junit(paths: list[Path]):
    per_tc = defaultdict(list)
    totals = {"tests": 0, "failures": 0, "errors": 0, "skipped": 0, "time": 0.0}
    for p in paths:
        if not p.exists():
            continue
        root = ET.parse(p).getroot()
        for tc in root.iter("testcase"):
            totals["tests"] += 1
            totals["time"] += float(tc.get("time", 0))
            status = "PASS"
            if tc.find("failure") is not None:
                status, totals["failures"] = "FAIL", totals["failures"] + 1
            elif tc.find("error") is not None:
                status, totals["errors"] = "FAIL", totals["errors"] + 1
            elif tc.find("skipped") is not None:
                status, totals["skipped"] = "SKIPPED", totals["skipped"] + 1
            ids = [pr.get("value") for pr in tc.iter("property") if pr.get("name") == "test_case"]
            if not ids and tc.get("classname", "").startswith("dax."):
                ids = [tc.get("classname")[4:]]
            for i in ids:
                per_tc[i].append((f"{tc.get('classname')}::{tc.get('name')}", status))
    return per_tc, totals


def git_sha() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, stderr=subprocess.DEVNULL).decode().strip()
    except Exception:  # noqa: BLE001
        return os.environ.get("GITHUB_SHA", os.environ.get("BUILD_SOURCEVERSION", "local"))[:8]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--junit", action="append", default=[])
    ap.add_argument("--control", default=str(ROOT / "powerbi" / "data" / "etl_control.csv"))
    ap.add_argument("--out", default=str(ROOT / "reports"))
    ap.add_argument("--environment", default=os.environ.get("TEST_ENVIRONMENT", "Local / CI (DuckDB + PBIP static)"))
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    per_tc, totals = parse_junit([Path(p) for p in (args.junit or [str(ROOT / "reports" / "junit.xml")])])
    register = list(csv.DictReader(open(ROOT / "test-management" / "test_cases.csv", encoding="utf-8")))
    results = []
    for r in register:
        runs = per_tc.get(r["test_case_id"], [])
        if not runs:
            status = {"Manual": "MANUAL - see evidence log", "Automated (CD)": "NOT RUN - service stage"}.get(r["automation"], "NOT RUN")
        elif any(s == "FAIL" for _, s in runs):
            status = "FAIL"
        elif all(s == "SKIPPED" for _, s in runs):
            status = "SKIPPED"
        else:
            status = "PASS"
        results.append({**r, "status": status, "executions": len(runs)})
    control = list(csv.DictReader(open(args.control, encoding="utf-8"))) if Path(args.control).exists() else []
    meta = {"generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"), "commit": git_sha(),
            "environment": args.environment, "python": platform.python_version(), **totals}
    (out / "tc_results.json").write_text(json.dumps({"meta": meta, "results": results, "control": control}, indent=2))

    by_status = defaultdict(int)
    for r in results:
        by_status[r["status"]] += 1
    md = ["# Test Evidence - Wexmoor Insight Portal", "",
          f"Generated {meta['generated_utc']} UTC - commit `{meta['commit']}` - environment: {meta['environment']}", "",
          f"**Automated tests:** {totals['tests']} executed, {totals['failures'] + totals['errors']} failed, "
          f"{totals['skipped']} skipped, {totals['time']:.1f}s", "",
          "**Test cases:** " + ", ".join(f"{k}: {v}" for k, v in sorted(by_status.items())), "",
          "## ETL batch reconciliation", "", "| Source | Source rows | Duplicates | Rejected | Loaded | Status |", "|---|---:|---:|---:|---:|---|"]
    md += [f"| {c['source_table']} | {int(c['source_rows']):,} | {int(c['duplicates_removed']):,} | {int(c['rejected_rows']):,} | {int(c['loaded_rows']):,} | {c['status']} |" for c in control]
    md += ["", "## Test case results", "", "| Test case | Area | Title | Automation | Executions | Status |", "|---|---|---|---|---:|---|"]
    md += [f"| {r['test_case_id']} | {r['area']} | {r['title']} | {r['automation']} | {r['executions']} | {r['status']} |" for r in results]
    (out / "test_evidence.md").write_text("\n".join(md) + "\n")

    colour = {"PASS": "#007f3b", "FAIL": "#d5281b", "NOT RUN": "#4c6272", "SKIPPED": "#4c6272"}
    rows = "".join(f"<tr><td>{html.escape(r['test_case_id'])}</td><td>{html.escape(r['area'])}</td><td>{html.escape(r['title'])}</td>"
                   f"<td>{html.escape(r['automation'])}</td><td style='text-align:right'>{r['executions']}</td>"
                   f"<td style='color:{colour.get(r['status'], '#005eb8')};font-weight:600'>{html.escape(r['status'])}</td></tr>" for r in results)
    ctl = "".join(f"<tr><td>{c['source_table']}</td><td>{int(c['source_rows']):,}</td><td>{int(c['duplicates_removed']):,}</td>"
                  f"<td>{int(c['rejected_rows']):,}</td><td>{int(c['loaded_rows']):,}</td><td>{c['status']}</td></tr>" for c in control)
    page = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>Test Evidence - Wexmoor Insight Portal</title>
<style>body{{font-family:Arial,sans-serif;margin:32px;color:#212b32}}h1{{color:#005eb8}}table{{border-collapse:collapse;width:100%;margin:12px 0 28px}}
th,td{{border:1px solid #d8dde0;padding:6px 8px;font-size:13px;text-align:left}}th{{background:#f0f4f5}}.k{{display:inline-block;margin-right:28px}}
.k b{{font-size:26px;display:block}}</style></head><body>
<h1>Test Evidence - Wexmoor Insight Portal</h1><p>Generated {meta['generated_utc']} UTC &middot; commit <code>{meta['commit']}</code> &middot; {html.escape(meta['environment'])}</p>
<div><span class="k"><b>{totals['tests']}</b>automated tests</span><span class="k"><b>{totals['failures'] + totals['errors']}</b>failed</span>
<span class="k"><b>{by_status.get('PASS', 0)}</b>test cases passed</span><span class="k"><b>{len(results)}</b>test cases</span></div>
<h2>ETL batch reconciliation</h2><table><tr><th>Source</th><th>Source rows</th><th>Duplicates</th><th>Rejected</th><th>Loaded</th><th>Status</th></tr>{ctl}</table>
<h2>Test case results</h2><table><tr><th>Test case</th><th>Area</th><th>Title</th><th>Automation</th><th>Executions</th><th>Status</th></tr>{rows}</table>
<p>Wexmoor Health NHS Trust is fictitious. Synthetic data only.</p></body></html>"""
    (out / "test_evidence.html").write_text(page)
    print(f"Evidence written to {out} - " + ", ".join(f"{k}: {v}" for k, v in sorted(by_status.items())))


if __name__ == "__main__":
    main()
