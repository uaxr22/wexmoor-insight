"""Run the DAX regression pack against a DEPLOYED Power BI semantic model.

Uses the Power BI REST API 'Execute Queries' endpoint (supports RLS impersonation).
Authentication: service principal via environment variables (set as pipeline secrets):
    PBI_TENANT_ID, PBI_CLIENT_ID, PBI_CLIENT_SECRET, PBI_WORKSPACE_ID, PBI_DATASET_ID

    python tools/run_dax_tests.py --junit reports/dax-junit.xml

Prerequisites: tenant setting "Dataset Execute Queries REST API" enabled; the service principal
is a member of the workspace. RLS impersonation requires the identity to have dataset build/write.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
from framework.checks import compare_rows  # noqa: E402

DAX_DIR = ROOT / "tests" / "dax"


def get_token() -> str:
    tenant = os.environ["PBI_TENANT_ID"]
    data = urllib.parse.urlencode({
        "grant_type": "client_credentials", "client_id": os.environ["PBI_CLIENT_ID"],
        "client_secret": os.environ["PBI_CLIENT_SECRET"], "scope": "https://analysis.windows.net/powerbi/api/.default",
    }).encode()
    req = urllib.request.Request(f"https://login.microsoftonline.com/{tenant}/oauth2/v2.0/token", data=data)
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)["access_token"]


def execute_query(token: str, dax: str, user: str | None) -> list[dict]:
    ws, ds = os.environ["PBI_WORKSPACE_ID"], os.environ["PBI_DATASET_ID"]
    body = {"queries": [{"query": dax}], "serializerSettings": {"includeNulls": True}}
    if user:
        body["impersonatedUserName"] = user
    req = urllib.request.Request(
        f"https://api.powerbi.com/v1.0/myorg/groups/{ws}/datasets/{ds}/executeQueries",
        data=json.dumps(body).encode(), headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=300) as r:
        res = json.load(r)
    rows = res["results"][0]["tables"][0].get("rows", [])
    # keys arrive as "dim_site[site_code]" or "[ED Attendances]" -> normalise to bare names
    norm = lambda k: k.split("[", 1)[1].rstrip("]") if "[" in k else k  # noqa: E731
    return [{norm(k): v for k, v in r.items()} for r in rows]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--junit", default=str(ROOT / "reports" / "dax-junit.xml"))
    ap.add_argument("--smoke", action="store_true", help="production smoke: data present and all loads reconciled (no fixed expectations)")
    args = ap.parse_args()
    manifest = json.loads((DAX_DIR / "dax_tests.json").read_text())
    token = get_token()
    if args.smoke:
        row = execute_query(token, 'EVALUATE ROW("Tables Reconciled", [Tables Reconciled], "ED Attendances", [ED Attendances], "Data As At", [Data As At Date])', None)[0]
        ok = row["Tables Reconciled"] == 4 and (row["ED Attendances"] or 0) > 0
        print(f"{'PASS' if ok else 'FAIL'} production smoke: {row}")
        return 0 if ok else 1
    cases, failures = [], 0
    for t in manifest["tests"]:
        dax = (DAX_DIR / "queries" / t["query"]).read_text()
        expected = json.loads((DAX_DIR / "expected" / f"{t['id']}.json").read_text())["rows"]
        start = time.time()
        try:
            actual = execute_query(token, dax, t.get("user"))
            fails = compare_rows(expected, actual, t["keys"] or None, manifest["tolerance"])
        except Exception as ex:  # noqa: BLE001
            fails = [f"query error: {ex}"]
        dur = time.time() - start
        failures += bool(fails)
        print(f"{'PASS' if not fails else 'FAIL'} {t['id']} ({t['tc']}) {dur:.1f}s")
        for f in fails:
            print(f"    {f}")
        cases.append((t, fails, dur))
    Path(args.junit).parent.mkdir(parents=True, exist_ok=True)
    xml = [f'<testsuite name="dax-regression" tests="{len(cases)}" failures="{failures}">']
    for t, fails, dur in cases:
        xml.append(f'  <testcase classname="dax.{t["tc"]}" name="{t["id"]}" time="{dur:.2f}">')
        if fails:
            xml.append(f'    <failure message="{escape(fails[0])}">{escape(chr(10).join(fails))}</failure>')
        xml.append("  </testcase>")
    xml.append("</testsuite>")
    Path(args.junit).write_text("\n".join(xml))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
