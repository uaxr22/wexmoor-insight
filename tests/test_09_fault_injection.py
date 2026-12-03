"""'Test the tests': inject known defects into the pipeline and prove the suite detects each one.

A regression pack that cannot fail is not assurance. Each fault mimics a realistic defect.
"""
import duckdb
import pytest

from framework import checks

FAULTS = {
    "ed_4hr_boundary": "ED breach logic uses < 240 instead of <= 240 (boundary defect)",
    "readmit_window": "Readmission window 31 days instead of 30",
    "scd_overlap": "SCD2 valid_to equals next valid_from (overlapping history -> duplicated facts)",
    "dedupe_missing": "Exact-duplicate removal dropped from ED staging",
    "export_drop_rows": "Power BI export silently truncated",
}


def run_all_checks(c, export_dir, oracle):
    results = {
        "control_reconciled": checks.check_control_reconciled(c),
        "control_vs_oracle": checks.check_control_vs_oracle(c, oracle),
        "ed_flags": checks.check_ed_flags(c),
        "ed_vs_oracle": checks.check_ed_vs_oracle(c, oracle),
        "readmission": checks.check_readmission_row_level(c, oracle),
        "scd2": checks.check_scd2(c),
        "duplicates": checks.check_no_duplicate_business_keys(c),
        "export_vs_dw": checks.check_export_vs_dw(c, export_dir),
    }
    return {k: v for k, v in results.items() if v}


@pytest.mark.tc("TC-E2E-002")
@pytest.mark.faults
@pytest.mark.parametrize("fault", sorted(FAULTS))
def test_injected_fault_is_detected(fault, env, oracle, tmp_path, monkeypatch):
    from wexmoor.etl import run_etl
    monkeypatch.setenv("WEXMOOR_FAULT", fault)
    run_etl.run(db_path=tmp_path / "f.duckdb", export_dir=tmp_path / "pbi", source_dir=env["source"])
    c = duckdb.connect(str(tmp_path / "f.duckdb"), read_only=True)
    try:
        failed = run_all_checks(c, tmp_path / "pbi", oracle)
    finally:
        c.close()
    assert failed, f"fault '{fault}' ({FAULTS[fault]}) was NOT detected by any check"
    print(f"{fault}: detected by {sorted(failed)}")


@pytest.mark.tc("TC-E2E-002")
@pytest.mark.faults
def test_clean_run_raises_no_false_positives(con, export_dir, oracle):
    assert run_all_checks(con, export_dir, oracle) == {}
