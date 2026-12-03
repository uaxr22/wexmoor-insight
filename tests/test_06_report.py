"""Static tests of the Power BI report (report.json) and its integration with the model."""
import json

import pytest

pytestmark = pytest.mark.static
EXPECTED_PAGES = ["Executive Overview", "ED Performance", "RTT Waiting List", "Inpatients", "Data Quality & Assurance"]


def _visuals(report):
    for s in report["sections"]:
        for vc in s["visualContainers"]:
            yield s, vc, json.loads(vc["config"])


@pytest.mark.tc("TC-RPT-001")
@pytest.mark.sit
@pytest.mark.smoke
@pytest.mark.regression
def test_every_visual_field_exists_in_model(report, model):
    fields = {(t["name"], c["name"]) for t in model["tables"] for c in t["columns"]}
    fields |= {(t["name"], m["name"]) for t in model["tables"] for m in t.get("measures", [])}
    for s, vc, cfg in _visuals(report):
        q = cfg["singleVisual"].get("prototypeQuery")
        if not q:
            continue
        alias = {f["Name"]: f["Entity"] for f in q["From"]}
        for sel in q["Select"]:
            kind = "Measure" if "Measure" in sel else "Column"
            ref = sel[kind]
            key = (alias[ref["Expression"]["SourceRef"]["Source"]], ref["Property"])
            assert key in fields, f"page '{s['displayName']}' visual {cfg['name']} references missing {kind} {key}"
        refs = {sel["Name"] for sel in q["Select"]}
        for role, items in cfg["singleVisual"]["projections"].items():
            for it in items:
                assert it["queryRef"] in refs, f"projection {role} -> {it['queryRef']} not in query"


@pytest.mark.tc("TC-RPT-002")
@pytest.mark.regression
def test_pages_present_in_agreed_order(report):
    pages = [s["displayName"] for s in sorted(report["sections"], key=lambda s: s["ordinal"])]
    assert pages == EXPECTED_PAGES


@pytest.mark.tc("TC-RPT-003")
@pytest.mark.regression
def test_visuals_titled_within_canvas_and_not_overlapping(report):
    for s in report["sections"]:
        boxes = []
        for vc in s["visualContainers"]:
            cfg = json.loads(vc["config"])
            sv = cfg["singleVisual"]
            if sv["visualType"] != "textbox":
                assert sv.get("vcObjects", {}).get("title"), f"{s['displayName']}: {sv['visualType']} has no title"
            assert vc["x"] >= 0 and vc["y"] >= 0 and vc["x"] + vc["width"] <= s["width"] and vc["y"] + vc["height"] <= s["height"], \
                f"{s['displayName']}: visual outside canvas"
            boxes.append((vc["x"], vc["y"], vc["x"] + vc["width"], vc["y"] + vc["height"], sv["visualType"]))
        for i, a in enumerate(boxes):
            for b in boxes[i + 1:]:
                overlap = a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]
                assert not overlap, f"{s['displayName']}: {a[4]} overlaps {b[4]}"


@pytest.mark.tc("TC-RPT-003")
def test_activity_pages_have_slicers(report):
    for s in report["sections"]:
        if s["displayName"] == "Data Quality & Assurance":
            continue
        types = [json.loads(vc["config"])["singleVisual"]["visualType"] for vc in s["visualContainers"]]
        assert types.count("slicer") >= 2, s["displayName"]


@pytest.mark.tc("TC-RPT-001")
def test_pbip_wiring(report):
    from conftest import ROOT
    pbir = json.loads((ROOT / "powerbi" / "WexmoorInsight.Report" / "definition.pbir").read_text())
    assert pbir["datasetReference"]["byPath"]["path"] == "../WexmoorInsight.SemanticModel"
    pbip = json.loads((ROOT / "powerbi" / "WexmoorInsight.pbip").read_text())
    assert pbip["artifacts"][0]["report"]["path"] == "WexmoorInsight.Report"
