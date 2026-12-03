"""ETL orchestrator: landing -> staging (+quarantine) -> dw star schema -> audit -> Power BI export.

Usage:
    python -m wexmoor.etl.run_etl                 # normal run
    WEXMOOR_FAULT=ed_4hr_boundary python -m ...   # fault-injected run (proves tests catch defects)

Supported faults: ed_4hr_boundary | readmit_window | scd_overlap | dedupe_missing | export_drop_rows
"""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

import duckdb

from wexmoor import config as C

SQL_FILES = ["10_landing.sql", "20_staging.sql", "30_dw.sql", "40_audit.sql"]

EXPORTS = {
    # table -> select (IG: no NHS number, DOB, full postcode or local patient id leave the warehouse)
    "dim_date": "SELECT * FROM dw.dim_date",
    "dim_site": "SELECT * FROM dw.dim_site",
    "dim_specialty": "SELECT * FROM dw.dim_specialty",
    "dim_patient": "SELECT * EXCLUDE (local_patient_id) FROM dw.dim_patient",
    "fact_ed_attendance": "SELECT * FROM dw.fact_ed_attendance",
    "fact_referral": "SELECT * FROM dw.fact_referral",
    "fact_admission": "SELECT * FROM dw.fact_admission",
    "etl_control": "SELECT * FROM audit.etl_control WHERE batch_id = '{{BATCH_ID}}'",
    "dq_rule_summary": "SELECT * FROM audit.dq_rule_summary",
    "sec_user_site": "SELECT * FROM dw.sec_user_site",
}


def current_fault() -> str:
    return os.environ.get("WEXMOOR_FAULT", "").strip().lower()


def template_params(batch_id: str, run_utc: str) -> dict[str, str]:
    fault = current_fault()
    return {
        "SOURCE_DIR": C.SOURCE_DIR.as_posix(),
        "BATCH_ID": batch_id,
        "RUN_UTC": run_utc,
        "EXTRACT_DATE": C.EXTRACT_DATE.isoformat(),
        "EXTRACT_CUTOFF": C.EXTRACT_CUTOFF.strftime("%Y-%m-%d %H:%M:%S"),
        "ED_4HR": str(C.ED_4HR_THRESHOLD_MINUTES),
        "ED_12HR": str(C.ED_12HR_THRESHOLD_MINUTES),
        "ED_4HR_OP": "<" if fault == "ed_4hr_boundary" else "<=",
        "READMIT_DAYS": str(C.READMISSION_WINDOW_DAYS + (1 if fault == "readmit_window" else 0)),
        "SCD_GAP_DAYS": "0" if fault == "scd_overlap" else "1",
        "ED_DISTINCT": "" if fault == "dedupe_missing" else "DISTINCT",
        "ELECTIVE_LIST": ", ".join(f"'{m}'" for m in sorted(C.ELECTIVE_METHODS)),
        "EMERGENCY_LIST": ", ".join(f"'{m}'" for m in sorted(C.EMERGENCY_METHODS)),
    }


def render(sql: str, params: dict[str, str]) -> str:
    for k, v in params.items():
        sql = sql.replace("{{" + k + "}}", v)
    if "{{" in sql:
        raise ValueError(f"Unrendered placeholder in SQL: {sql[sql.index('{{'):sql.index('{{') + 40]}")
    return sql


def run(db_path: Path | None = None, export_dir: Path | None = None, source_dir: Path | None = None) -> dict:
    db_path = Path(db_path or C.WAREHOUSE_DB)
    export_dir = Path(export_dir or C.POWERBI_DATA_DIR)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    export_dir.mkdir(parents=True, exist_ok=True)

    now = datetime.now(timezone.utc).replace(microsecond=0)
    batch_id = "B" + now.strftime("%Y%m%d%H%M%S")
    params = template_params(batch_id, now.strftime("%Y-%m-%d %H:%M:%S"))
    if source_dir:
        params["SOURCE_DIR"] = Path(source_dir).as_posix()

    con = duckdb.connect(str(db_path))
    try:
        for f in SQL_FILES:
            con.execute(render((C.SQL_DIR / f).read_text(), params))

        for name, sql in EXPORTS.items():
            q = render(sql, params)
            if current_fault() == "export_drop_rows" and name == "fact_ed_attendance":
                q += " WHERE ed_attendance_key % 500 <> 0"  # simulates a truncated export
            out = (export_dir / f"{name}.csv").as_posix()
            con.execute(f"COPY ({q}) TO '{out}' (HEADER, DELIMITER ',', DATEFORMAT '%Y-%m-%d', TIMESTAMPFORMAT '%Y-%m-%d %H:%M:%S')")

        control = con.execute(
            "SELECT source_table, source_rows, duplicates_removed, rejected_rows, loaded_rows, status "
            "FROM audit.etl_control WHERE batch_id = ? ORDER BY source_table", [batch_id]).fetchall()
    finally:
        con.close()

    result = {
        "batch_id": batch_id,
        "fault": current_fault() or None,
        "control": [dict(zip(["source_table", "source_rows", "duplicates_removed", "rejected_rows", "loaded_rows", "status"], r)) for r in control],
    }
    (export_dir / "_batch.json").write_text(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    res = run()
    print(json.dumps(res, indent=2))
    if any(r["status"] != "RECONCILED" for r in res["control"]):
        print("ETL CONTROL: MISMATCH detected", file=sys.stderr)
        sys.exit(2)
