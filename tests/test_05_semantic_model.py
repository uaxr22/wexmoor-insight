"""Static tests of the Power BI semantic model (model.bim) - data model, DAX hygiene, RLS, IG."""
import re

import pandas as pd
import pytest

from framework.checks import IDENTIFIER_COLUMNS

pytestmark = pytest.mark.static
VALID_TYPES = {"int64", "string", "dateTime", "double", "decimal", "boolean"}


def _tables(model):
    return {t["name"]: t for t in model["tables"]}


def _measures(model):
    return {m["name"]: (t["name"], m) for t in model["tables"] for m in t.get("measures", [])}


def _expr(m):
    e = m["expression"]
    return "\n".join(e) if isinstance(e, list) else e


@pytest.mark.tc("TC-MOD-001")
@pytest.mark.regression
def test_tables_have_single_import_partition_and_valid_types(model):
    for t in model["tables"]:
        assert len(t["partitions"]) == 1, t["name"]
        p = t["partitions"][0]
        assert p["mode"] == "import" and p["source"]["type"] == "m"
        m = "\n".join(p["source"]["expression"])
        assert f'fnGetTable("{t["name"]}")' in m, f"{t['name']} partition does not load its own table"
        for c in t["columns"]:
            assert c["dataType"] in VALID_TYPES, (t["name"], c["name"])
            assert f'{{"{c["name"]}",' in m, f"{t['name']}.{c['name']} not typed in Power Query"


@pytest.mark.tc("TC-MOD-002")
@pytest.mark.regression
def test_relationships_valid_single_direction_star(model):
    tables = _tables(model)
    active_to_date = {}
    for r in model["relationships"]:
        ft, tt = tables[r["fromTable"]], tables[r["toTable"]]
        assert r["fromColumn"] in {c["name"] for c in ft["columns"]}
        assert r["toColumn"] in {c["name"] for c in tt["columns"]}
        assert r.get("crossFilteringBehavior", "oneDirection") == "oneDirection", "bi-directional relationship"
        assert r["fromTable"].startswith("fact_") and r["toTable"].startswith("dim_"), "facts must filter from dims only"
        if r.get("isActive", True) and r["toTable"] == "dim_date":
            assert r["fromTable"] not in active_to_date, f"{r['fromTable']} has two active date relationships"
            active_to_date[r["fromTable"]] = r["fromColumn"]
    assert active_to_date == {"fact_ed_attendance": "arrival_date_key", "fact_referral": "referral_date_key",
                              "fact_admission": "admission_date_key"}


@pytest.mark.tc("TC-MOD-002", "TC-MOD-005")
@pytest.mark.sit
def test_relationship_one_side_is_unique_in_loaded_data(model, export_dir):
    """Integration: the '1' side of every relationship must be unique in the data the model imports."""
    for r in model["relationships"]:
        dim = pd.read_csv(export_dir / f"{r['toTable']}.csv")
        assert dim[r["toColumn"]].is_unique, f"{r['toTable']}[{r['toColumn']}] not unique - relationship would fail on refresh"
        fact = pd.read_csv(export_dir / f"{r['fromTable']}.csv", usecols=[r["fromColumn"]])
        missing = set(fact[r["fromColumn"]].dropna().astype(int)) - set(dim[r["toColumn"]].astype(int))
        assert not missing, f"{r['fromTable']}[{r['fromColumn']}] has keys not in {r['toTable']}: {sorted(missing)[:5]}"


@pytest.mark.tc("TC-MOD-003")
@pytest.mark.regression
def test_measures_documented_and_formatted(model):
    for name, (table, m) in _measures(model).items():
        assert m.get("formatString"), f"[{name}] has no format string"
        assert m.get("description"), f"[{name}] has no description"
        assert m.get("displayFolder"), f"[{name}] has no display folder"


@pytest.mark.tc("TC-MOD-003")
@pytest.mark.regression
def test_dax_references_resolve(model):
    """Lint: every [Measure] and Table[Column] referenced in DAX exists in the model."""
    tables = _tables(model)
    measures = _measures(model)
    cols = {(t, c["name"]) for t, tb in tables.items() for c in tb["columns"]}
    exprs = [(n, _expr(m)) for n, (_, m) in measures.items()]
    exprs += [(f"RLS {r['name']}/{tp['name']}", tp["filterExpression"]) for r in model["roles"] for tp in r.get("tablePermissions", [])]
    for name, e in exprs:
        for t, c in re.findall(r"\b([A-Za-z_][A-Za-z0-9_]*)\[([^\]]+)\]", e):
            assert (t, c) in cols, f"{name}: unknown column {t}[{c}]"
        for mref in re.findall(r"(?<![A-Za-z0-9_\]])\[([^\]]+)\]", e):
            assert mref in measures, f"{name}: unknown measure [{mref}]"


@pytest.mark.tc("TC-MOD-003")
def test_ratio_measures_use_divide(model):
    for name, (_, m) in _measures(model).items():
        e = _expr(m)
        assert not re.search(r"\]\s*/\s*\[", e), f"[{name}] uses '/' between measures - use DIVIDE()"


@pytest.mark.tc("TC-MOD-004")
@pytest.mark.regression
def test_date_table_marked_and_auto_datetime_off(model):
    d = _tables(model)["dim_date"]
    assert d.get("dataCategory") == "Time"
    key = [c for c in d["columns"] if c.get("isKey")]
    assert len(key) == 1 and key[0]["name"] == "date" and key[0]["dataType"] == "dateTime"
    ann = {a["name"]: a["value"] for a in model.get("annotations", [])}
    assert ann.get("__PBI_TimeIntelligenceEnabled") == "0"


@pytest.mark.tc("TC-MOD-004")
def test_sort_by_columns_valid(model):
    for t in model["tables"]:
        names = {c["name"] for c in t["columns"]}
        for c in t["columns"]:
            if "sortByColumn" in c:
                assert c["sortByColumn"] in names


@pytest.mark.tc("TC-MOD-005")
@pytest.mark.sit
@pytest.mark.regression
def test_model_columns_match_etl_export_contract(model, export_dir):
    """Integration contract between the ETL export and the semantic model."""
    for t in model["tables"]:
        f = export_dir / f"{t['name']}.csv"
        assert f.exists(), f"model table {t['name']} has no export file"
        export_cols = list(pd.read_csv(f, nrows=0).columns)
        model_cols = [c["sourceColumn"] for c in t["columns"]]
        assert sorted(export_cols) == sorted(model_cols), f"{t['name']}: export {export_cols} vs model {model_cols}"


@pytest.mark.tc("TC-MOD-005")
@pytest.mark.sit
def test_export_values_castable_to_model_types(model, export_dir):
    for t in model["tables"]:
        df = pd.read_csv(export_dir / f"{t['name']}.csv", dtype=str, keep_default_na=False)
        for c in t["columns"]:
            s = df[c["sourceColumn"]]
            s = s[s != ""]
            if c["dataType"] == "int64":
                assert s.str.fullmatch(r"-?\d+").all(), f"{t['name']}.{c['name']} not integer"
            if c["dataType"] == "dateTime":
                assert pd.to_datetime(s, format="mixed", errors="coerce").notna().all(), f"{t['name']}.{c['name']} not datetime"


@pytest.mark.tc("TC-SEC-001")
@pytest.mark.regression
def test_rls_roles_defined_correctly(model):
    roles = {r["name"]: r for r in model["roles"]}
    assert set(roles) == {"Site Manager", "Trust-wide"}
    for r in roles.values():
        assert r["modelPermission"] == "read"
    perms = {p["name"]: p["filterExpression"] for p in roles["Site Manager"]["tablePermissions"]}
    assert "USERPRINCIPALNAME" in perms["dim_site"] and "sec_user_site" in perms["dim_site"]
    assert "USERPRINCIPALNAME" in perms["sec_user_site"]
    assert _tables(model)["sec_user_site"].get("isHidden") is True


@pytest.mark.tc("TC-IG-001")
@pytest.mark.smoke
@pytest.mark.regression
def test_no_patient_identifiers_in_model(model):
    for t in model["tables"]:
        bad = {c["name"] for c in t["columns"]} & IDENTIFIER_COLUMNS
        assert not bad, f"{t['name']} exposes identifiers {bad}"
