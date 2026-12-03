"""End-to-end: source extract -> ETL -> warehouse -> Power BI dataset -> KPI, in one fresh run."""
import os
import shutil

import duckdb
import pytest

from framework import checks
from framework.reporting_layer import ReportingLayer


@pytest.mark.tc("TC-E2E-001")
@pytest.mark.e2e
@pytest.mark.smoke
@pytest.mark.regression
def test_end_to_end_kpis_equal_oracle_from_raw_source(env, oracle, dax_manifest):
    """Headline KPIs computed from the reporting layer equal those derived independently from raw source."""
    assert env["etl_result"] is None or all(r["status"] == "RECONCILED" for r in env["etl_result"]["control"])
    actual = ReportingLayer(env["export"]).query("DAX-001")
    assert checks.compare_rows(oracle.query("DAX-001"), actual, None, dax_manifest["tolerance"]) == []


@pytest.mark.tc("TC-E2E-001")
@pytest.mark.e2e
def test_end_to_end_trace_single_attendance(env, con):
    """Trace one record through every layer: source row -> landing -> fact -> export row."""
    import pandas as pd
    src = pd.read_csv(env["source"] / "eds_attendances.csv", dtype=str)
    rec = src[(src["site_code"] == "WX02") & (src["departure_datetime"] != "")].iloc[0]
    land = con.execute("SELECT count(*) FROM landing.eds_attendances WHERE attendance_id = ?", [rec["attendance_id"]]).fetchone()[0]
    fact = con.execute("""SELECT f.minutes_in_dept, s.site_code FROM dw.fact_ed_attendance f JOIN dw.dim_site s USING (site_key)
                          WHERE attendance_id = ?""", [rec["attendance_id"]]).fetchone()
    exp = pd.read_csv(env["export"] / "fact_ed_attendance.csv", dtype=str)
    exp_row = exp[exp["attendance_id"] == rec["attendance_id"]].iloc[0]
    minutes = int((pd.Timestamp(rec["departure_datetime"]) - pd.Timestamp(rec["arrival_datetime"])).total_seconds() // 60)
    assert land >= 1
    assert fact == (minutes, "WX02")
    assert int(exp_row["minutes_in_dept"]) == minutes and int(exp_row["within_4hr_flag"]) == int(minutes <= 240)


@pytest.mark.tc("TC-ETL-007")
@pytest.mark.e2e
def test_etl_rerun_is_idempotent(env, tmp_path):
    if env["etl_result"] is None:
        pytest.skip("only in fresh-environment mode")
    from wexmoor.etl import run_etl
    db = tmp_path / "rerun.duckdb"
    shutil.copy(env["db"], db)
    import time
    time.sleep(1.1)  # new batch id
    run_etl.run(db_path=db, export_dir=tmp_path / "pbi", source_dir=env["source"])
    c = duckdb.connect(str(db), read_only=True)
    try:
        assert checks.check_no_duplicate_business_keys(c) == []
        assert checks.check_control_reconciled(c) == []
        a, b = c.execute("SELECT batch_id, loaded_rows FROM audit.etl_control WHERE source_table='eds_attendances' ORDER BY batch_id").fetchall()
        assert a[1] == b[1] and a[0] != b[0]
    finally:
        c.close()


@pytest.mark.tc("TC-PERF-001")
def test_etl_runtime_within_sla(env):
    if env["etl_seconds"] is None:
        pytest.skip("only in fresh-environment mode")
    assert env["etl_seconds"] < float(os.environ.get("WEXMOOR_ETL_SLA_SECONDS", "60"))
