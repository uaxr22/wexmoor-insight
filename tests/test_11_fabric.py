"""Fabric target (/fabric): same model and report as the PBIP, sourced from the lakehouse SQL endpoint."""
import ast
import json
import re

import pytest

from conftest import ROOT

FAB = ROOT / "fabric"
pytestmark = pytest.mark.static


@pytest.mark.tc("TC-SIT-004")
@pytest.mark.regression
def test_fabric_model_matches_pbip_except_source():
    pbip = json.loads((ROOT / "powerbi" / "WexmoorInsight.SemanticModel" / "model.bim").read_text())["model"]
    fab = json.loads((FAB / "WexmoorInsight.SemanticModel" / "model.bim").read_text())["model"]
    for key in ("tables", "relationships", "roles"):
        assert fab[key] == pbip[key], f"fabric model {key} drifted from the PBIP model"
    fn = "\n".join(next(e for e in fab["expressions"] if e["name"] == "fnGetTable")["expression"])
    assert 'Sql.Database(SqlServer, SqlDatabase){[Schema = "dbo", Item = tableName]}[Data]' in fn
    assert "File.Contents" not in fn
    server = next(e for e in fab["expressions"] if e["name"] == "SqlServer")["expression"]
    assert re.search(r'"[a-z2-7]{26}-[a-z2-7]{26}\.datawarehouse\.fabric\.microsoft\.com"', server)


@pytest.mark.tc("TC-SIT-004")
def test_fabric_report_identical_and_items_have_platform_files():
    assert (FAB / "WexmoorInsight.Report" / "report.json").read_text() == \
        (ROOT / "powerbi" / "WexmoorInsight.Report" / "report.json").read_text()
    for item, kind in [("WexmoorInsight.SemanticModel", "SemanticModel"), ("WexmoorInsight.Report", "Report"),
                       ("WexmoorLoad.Notebook", "Notebook")]:
        meta = json.loads((FAB / item / ".platform").read_text())["metadata"]
        assert meta["type"] == kind


@pytest.mark.tc("TC-SIT-004")
def test_fabric_notebook_is_valid_python_and_loads_every_model_table():
    src = (FAB / "WexmoorLoad.Notebook" / "notebook-content.py").read_text()
    code = src.split("# CELL ********************", 1)[1].split("# METADATA ********************", 1)[0]
    ast.parse(code)
    model_tables = {t["name"] for t in json.loads((FAB / "WexmoorInsight.SemanticModel" / "model.bim").read_text())["model"]["tables"]}
    listed = set(ast.literal_eval(re.search(r"TABLES = (\[.*\])", code).group(1)))
    assert listed == model_tables
