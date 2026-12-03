"""Reporting layer: DAX regression pack evaluated on the data the model imports, vs the oracle.

The same expected files are used by tools/run_dax_tests.py against the deployed model in CD.
"""
import json

import pytest

from conftest import ROOT, expected_rows
from framework import checks
from framework.reporting_layer import ReportingLayer


def _dax_cases():
    m = json.loads((ROOT / "tests" / "dax" / "dax_tests.json").read_text())
    # Locally, RLS queries are an emulation (TC-SEC-002); the Service run of DAX-007 is TC-SEC-003.
    local_tc = lambda t: "TC-SEC-002" if t["tc"] == "TC-SEC-003" else t["tc"]  # noqa: E731
    return [pytest.param(t, id=t["id"], marks=[pytest.mark.tc(local_tc(t)), pytest.mark.regression, pytest.mark.sit])
            for t in m["tests"]]


@pytest.mark.parametrize("case", _dax_cases())
def test_dax_query_matches_expected(case, export_dir, dax_manifest):
    layer = ReportingLayer(export_dir, user=case.get("user"))
    actual = layer.query(case["id"])
    fails = checks.compare_rows(expected_rows(case["id"]), actual, case["keys"] or None, dax_manifest["tolerance"])
    assert fails == []


@pytest.mark.parametrize("case", _dax_cases())
def test_expected_results_still_match_oracle(case, oracle, dax_manifest):
    """Guards the expected files: they must equal what the oracle derives from the current source data."""
    fails = checks.compare_rows(expected_rows(case["id"]), oracle.query(case["id"]), case["keys"] or None, dax_manifest["tolerance"])
    assert fails == [], "expected results are stale - re-run tools/generate_dax_expectations.py and review the diff"


@pytest.mark.tc("TC-SEC-002")
@pytest.mark.regression
@pytest.mark.parametrize("user,mapped,ed_sites", [
    ("wexmoor.gm@wexmoor.nhs.example", {"WX01"}, {"WX01"}),
    ("ashby.gm@wexmoor.nhs.example", {"WX02"}, {"WX02"}),
    ("northfield.gm@wexmoor.nhs.example", {"WX03"}, set()),                     # WX03 has no ED
    ("TRUST.EXEC@wexmoor.nhs.example", {"WX01", "WX02", "WX03"}, {"WX01", "WX02"}),  # UPN case-insensitive
])
def test_rls_site_manager_sees_only_mapped_sites(export_dir, user, mapped, ed_sites):
    layer = ReportingLayer(export_dir, user=user)
    assert {r["site_code"] for r in layer.query("DAX-002")} == ed_sites
    adm_sites = set(layer.adm.merge(layer.dim_site[["site_key", "site_code"]], on="site_key")["site_code"])
    assert adm_sites == mapped


@pytest.mark.tc("TC-SEC-004")
@pytest.mark.regression
def test_rls_unmapped_user_sees_nothing(export_dir):
    layer = ReportingLayer(export_dir, user="someone.else@wexmoor.nhs.example")
    assert layer.query("DAX-002") == []
    assert len(layer.adm) == 0


@pytest.mark.tc("TC-IG-001")
@pytest.mark.smoke
@pytest.mark.regression
def test_no_identifiers_in_power_bi_exports(export_dir):
    assert checks.check_no_identifiers_exported(export_dir) == []


@pytest.mark.tc("TC-SIT-001")
@pytest.mark.sit
@pytest.mark.regression
def test_warehouse_to_power_bi_export_reconciles(con, export_dir):
    assert checks.check_export_vs_dw(con, export_dir) == []


@pytest.mark.tc("TC-KPI-009")
@pytest.mark.regression
def test_kpi_baseline_unchanged(reporting):
    """Regression snapshot: approved release KPI values. Any change needs a reviewed baseline update."""
    baseline = json.loads((ROOT / "tests" / "baselines" / "kpi_baseline.json").read_text())
    actual = reporting.query("DAX-001")[0]
    diffs = {k: (v, actual[k]) for k, v in baseline["kpis"].items() if not checks.values_equal(v, actual[k], 1e-9)}
    assert not diffs, f"KPI drift vs approved baseline {baseline['approved_release']}: {diffs}"
