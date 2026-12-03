"""Shared fixtures.

By default the session builds a FRESH environment (end-to-end): generate source extracts ->
run ETL -> export Power BI tables into a temp folder, then every test runs against that.
Set WEXMOOR_USE_EXISTING=1 to test the already-built data/ and powerbi/data/ folders instead
(e.g. to assure a real environment after a scheduled load).
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

import duckdb
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))

from framework.oracle import Oracle  # noqa: E402
from framework.reporting_layer import ReportingLayer  # noqa: E402

MODEL_BIM = ROOT / "powerbi" / "WexmoorInsight.SemanticModel" / "model.bim"
REPORT_JSON = ROOT / "powerbi" / "WexmoorInsight.Report" / "report.json"


def pytest_configure(config):
    for m in ["tc(id): maps the test to a test case in test-management/test_cases.csv",
              "smoke: quick health checks", "regression: part of the regression pack", "sit: system integration test",
              "e2e: end-to-end", "static: static analysis of PBIP artefacts", "faults: fault-injection (tests the tests)"]:
        config.addinivalue_line("markers", m)


@pytest.fixture(autouse=True)
def _record_tc(request, record_property):
    for m in request.node.iter_markers("tc"):
        for tc in m.args:
            record_property("test_case", tc)


@pytest.fixture(scope="session")
def env(tmp_path_factory):
    if os.environ.get("WEXMOOR_USE_EXISTING") == "1":
        return {"source": ROOT / "data" / "source", "db": ROOT / "data" / "warehouse" / "wexmoor_dw.duckdb",
                "export": ROOT / "powerbi" / "data", "etl_seconds": None, "etl_result": None}
    from wexmoor import generate_source
    from wexmoor.etl import run_etl
    base = tmp_path_factory.mktemp("e2e")
    src, db, exp = base / "source", base / "wexmoor_dw.duckdb", base / "pbi"
    os.environ.pop("WEXMOOR_FAULT", None)
    generate_source.generate(src)
    t0 = time.time()
    res = run_etl.run(db_path=db, export_dir=exp, source_dir=src)
    return {"source": src, "db": db, "export": exp, "etl_seconds": time.time() - t0, "etl_result": res}


@pytest.fixture(scope="session")
def con(env):
    c = duckdb.connect(str(env["db"]), read_only=True)
    yield c
    c.close()


@pytest.fixture(scope="session")
def oracle(env):
    return Oracle(Path(env["source"]))


@pytest.fixture(scope="session")
def manifest(env):
    return json.loads((Path(env["source"]) / "_defect_manifest.json").read_text())


@pytest.fixture(scope="session")
def export_dir(env):
    return Path(env["export"])


@pytest.fixture(scope="session")
def reporting(export_dir):
    return ReportingLayer(export_dir)


@pytest.fixture(scope="session")
def model():
    return json.loads(MODEL_BIM.read_text(encoding="utf-8"))["model"]


@pytest.fixture(scope="session")
def report():
    return json.loads(REPORT_JSON.read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def dax_manifest():
    return json.loads((ROOT / "tests" / "dax" / "dax_tests.json").read_text())


def expected_rows(qid: str) -> list[dict]:
    return json.loads((ROOT / "tests" / "dax" / "expected" / f"{qid}.json").read_text())["rows"]
