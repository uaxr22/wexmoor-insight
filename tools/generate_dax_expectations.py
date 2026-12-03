"""Generate expected results for the DAX regression pack from the independent oracle.

    python tools/generate_dax_expectations.py [--source data/source]

Writes tests/dax/expected/<DAX-id>.json. Re-run (and review the diff in the PR!) only when
the source test data or an agreed business rule changes.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
from framework.oracle import Oracle  # noqa: E402


def clean(v):
    if v is None:
        return None
    if isinstance(v, float) and math.isnan(v):
        return None
    if hasattr(v, "item"):
        v = v.item()
    return v


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", default=str(ROOT / "data" / "source"))
    args = ap.parse_args()
    oracle = Oracle(Path(args.source))
    manifest = json.loads((ROOT / "tests" / "dax" / "dax_tests.json").read_text())
    out_dir = ROOT / "tests" / "dax" / "expected"
    out_dir.mkdir(parents=True, exist_ok=True)
    for t in manifest["tests"]:
        rows = [{k: clean(v) for k, v in r.items()} for r in oracle.query(t["id"])]
        (out_dir / f"{t['id']}.json").write_text(json.dumps({"id": t["id"], "rows": rows}, indent=2) + "\n")
        print(f"{t['id']}: {len(rows)} expected rows")


if __name__ == "__main__":
    main()
