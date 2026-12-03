"""Build the Wexmoor Insight Power BI Project (PBIP) from a single declarative spec.

Outputs
  powerbi/WexmoorInsight.pbip
  powerbi/WexmoorInsight.SemanticModel/  (definition.pbism, model.bim, .platform)
  powerbi/WexmoorInsight.Report/         (definition.pbir, report.json, .platform)

The semantic model is the "contract" tested by tests/test_model_static.py and the DAX
regression pack (tests/dax). Generating it from code keeps model, report and tests aligned
and makes every change reviewable in a pull request.

Run:  python powerbi/build_pbip.py
"""
from __future__ import annotations

import json
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
NAME = "WexmoorInsight"
NS = uuid.UUID("6f1c1d1e-0000-4000-8000-00000000wexm".replace("wexm", "0001"))

# ----------------------------------------------------------------------------- columns
# (name, dataType, M type, extra props)
I, S, D, DT, N = "int64", "string", "date", "datetime", "double"
M_TYPES = {I: "Int64.Type", S: "type text", D: "type date", DT: "type datetime", N: "type number"}
BIM_TYPES = {I: "int64", S: "string", D: "dateTime", DT: "dateTime", N: "double"}

TABLES: dict[str, dict] = {
    "dim_date": {
        "description": "Calendar and NHS financial year (April-March). Marked as the model date table.",
        "dataCategory": "Time",
        "columns": [
            ("date_key", I, {"isHidden": True}), ("date", D, {"isKey": True, "formatString": "dd/mm/yyyy"}),
            ("calendar_year", I, {}), ("month_num", I, {"isHidden": True}),
            ("month_name", S, {"sortByColumn": "month_num"}), ("month_year", S, {"sortByColumn": "month_key"}),
            ("month_key", I, {"isHidden": True}), ("month_start", D, {"formatString": "mmm yyyy"}),
            ("financial_year", S, {}), ("financial_quarter", S, {}), ("day_name", S, {}), ("is_weekend", I, {"isHidden": True}),
        ],
    },
    "dim_site": {
        "description": "Trust hospital sites. site_key -1 = Unknown. Secured by RLS role 'Site Manager'.",
        "columns": [("site_key", I, {"isHidden": True}), ("site_code", S, {}), ("site_name", S, {}),
                    ("locality", S, {}), ("has_ed", I, {"isHidden": True})],
    },
    "dim_specialty": {
        "description": "Treatment function (specialty) and clinical division. specialty_key -1 = Unknown.",
        "columns": [("specialty_key", I, {"isHidden": True}), ("specialty_code", S, {}),
                    ("specialty_name", S, {}), ("division", S, {})],
    },
    "dim_patient": {
        "description": "Pseudonymised patient dimension (SCD Type 2). Holds no direct identifiers.",
        "columns": [("patient_key", I, {"isHidden": True}), ("patient_pseudo_id", S, {}), ("sex", S, {}),
                    ("age_band", S, {}), ("gp_practice_code", S, {}), ("postcode_district", S, {}),
                    ("valid_from", D, {"isHidden": True}), ("valid_to", D, {"isHidden": True}),
                    ("is_current", I, {"isHidden": True}), ("version_no", I, {"isHidden": True})],
    },
    "fact_ed_attendance": {
        "description": "One row per Emergency Department attendance (grain: attendance).",
        "columns": [("ed_attendance_key", I, {"isHidden": True}), ("attendance_id", S, {}),
                    ("patient_key", I, {"isHidden": True}), ("site_key", I, {"isHidden": True}),
                    ("arrival_date_key", I, {"isHidden": True}),
                    ("arrival_datetime", DT, {"formatString": "dd/mm/yyyy hh:nn"}),
                    ("departure_datetime", DT, {"formatString": "dd/mm/yyyy hh:nn"}),
                    ("minutes_in_dept", I, {}), ("within_4hr_flag", I, {"isHidden": True}),
                    ("over_12hr_flag", I, {"isHidden": True}), ("admitted_flag", I, {"isHidden": True}),
                    ("arrival_mode", S, {}), ("acuity", I, {}), ("disposal_code", S, {})],
    },
    "fact_referral": {
        "description": "One row per RTT referral pathway (accumulating snapshot). Trust-level: not site secured.",
        "columns": [("referral_key", I, {"isHidden": True}), ("referral_id", S, {}),
                    ("patient_key", I, {"isHidden": True}), ("specialty_key", I, {"isHidden": True}),
                    ("referral_date_key", I, {"isHidden": True}), ("clock_stop_date_key", I, {"isHidden": True}),
                    ("referral_date", D, {"formatString": "dd/mm/yyyy"}), ("clock_stop_date", D, {"formatString": "dd/mm/yyyy"}),
                    ("priority", S, {}), ("is_open", I, {"isHidden": True}), ("days_waited", I, {})],
    },
    "fact_admission": {
        "description": "One row per inpatient spell (grain: hospital provider spell).",
        "columns": [("admission_key", I, {"isHidden": True}), ("spell_id", S, {}),
                    ("patient_key", I, {"isHidden": True}), ("site_key", I, {"isHidden": True}),
                    ("specialty_key", I, {"isHidden": True}), ("admission_date_key", I, {"isHidden": True}),
                    ("discharge_date_key", I, {"isHidden": True}),
                    ("admission_datetime", DT, {"formatString": "dd/mm/yyyy hh:nn"}),
                    ("discharge_datetime", DT, {"formatString": "dd/mm/yyyy hh:nn"}),
                    ("admission_method_code", S, {}), ("admission_type", S, {}),
                    ("is_discharged", I, {"isHidden": True}), ("los_days", I, {}),
                    ("readmitted_30d_flag", I, {"isHidden": True})],
    },
    "etl_control": {
        "description": "ETL batch control: row-count reconciliation per source (assurance page).",
        "columns": [("batch_id", S, {}), ("run_utc", DT, {"formatString": "dd/mm/yyyy hh:nn"}),
                    ("extract_date", D, {"formatString": "dd/mm/yyyy"}), ("source_table", S, {}),
                    ("target_table", S, {}), ("source_rows", I, {"formatString": "#,0"}),
                    ("duplicates_removed", I, {"formatString": "#,0"}), ("rejected_rows", I, {"formatString": "#,0"}),
                    ("loaded_rows", I, {"formatString": "#,0"}), ("status", S, {})],
    },
    "dq_rule_summary": {
        "description": "Data quality rule outcomes for the latest batch.",
        "columns": [("batch_id", S, {"isHidden": True}), ("rule_id", S, {}), ("source_table", S, {}),
                    ("rule_description", S, {}), ("action", S, {}), ("affected_rows", I, {"formatString": "#,0"})],
    },
    "sec_user_site": {
        "description": "RLS mapping of user principal name to permitted site codes. Hidden.",
        "isHidden": True,
        "columns": [("user_email", S, {}), ("site_code", S, {})],
    },
}

# ----------------------------------------------------------------------------- measures
# (home table, name, DAX, format, display folder, description)
MEASURES = [
    # Emergency Department
    ("fact_ed_attendance", "ED Attendances", "COUNTROWS ( fact_ed_attendance )", "#,0", "ED", "Count of valid ED attendances by arrival date."),
    ("fact_ed_attendance", "ED Within 4 Hours", "CALCULATE ( [ED Attendances], fact_ed_attendance[within_4hr_flag] = 1 )", "#,0", "ED", "Attendances with total time in department <= 240 minutes."),
    ("fact_ed_attendance", "ED % Within 4 Hours", "DIVIDE ( [ED Within 4 Hours], [ED Attendances] )", "0.0%", "ED", "4-hour performance: within 4 hours / all attendances."),
    ("fact_ed_attendance", "ED 4hr Local Target", "IF ( NOT ISBLANK ( [ED Attendances] ), 0.78 )", "0.0%", "ED", "Local trust target for 4-hour performance (configurable). DEF-009 fix: blank where there is no activity."),
    ("fact_ed_attendance", "ED 4hr Variance to Target",
     "VAR _perf = [ED % Within 4 Hours]\nRETURN IF ( NOT ISBLANK ( _perf ), _perf - [ED 4hr Local Target] )", "+0.0%;-0.0%;0.0%", "ED", "Percentage-point variance from local target."),
    ("fact_ed_attendance", "ED 12 Hour Waits",
     "VAR _n = CALCULATE ( [ED Attendances], fact_ed_attendance[over_12hr_flag] = 1 )\nRETURN IF ( NOT ISBLANK ( [ED Attendances] ), _n + 0 )", "#,0", "ED", "Attendances with more than 720 minutes in department."),
    ("fact_ed_attendance", "ED Avg Minutes In Dept", "AVERAGE ( fact_ed_attendance[minutes_in_dept] )", "#,0.0", "ED", "Mean total time in department (minutes)."),
    ("fact_ed_attendance", "ED Median Minutes In Dept", "MEDIAN ( fact_ed_attendance[minutes_in_dept] )", "#,0", "ED", "Median total time in department (minutes)."),
    ("fact_ed_attendance", "ED Admission Conversion %",
     "DIVIDE ( CALCULATE ( [ED Attendances], fact_ed_attendance[admitted_flag] = 1 ), [ED Attendances] )", "0.0%", "ED", "Share of ED attendances admitted."),
    ("fact_ed_attendance", "ED Attendances PY", "CALCULATE ( [ED Attendances], SAMEPERIODLASTYEAR ( dim_date[date] ) )", "#,0", "ED", "ED attendances in the same period last year."),
    ("fact_ed_attendance", "ED Attendances YoY %", "DIVIDE ( [ED Attendances] - [ED Attendances PY], [ED Attendances PY] )", "+0.0%;-0.0%;0.0%", "ED", "Year-on-year change in ED attendances."),
    # RTT
    ("fact_referral", "RTT Referrals Received", "COUNTROWS ( fact_referral )", "#,0", "RTT", "Referrals received in period (by referral date)."),
    ("fact_referral", "RTT Waiting List",
     "VAR _asAt = MIN ( MAX ( dim_date[date] ), [Data As At Date] )\n"
     "RETURN\n    IF (\n        MIN ( dim_date[date] ) <= [Data As At Date],\n"
     "        CALCULATE (\n            COUNTROWS ( fact_referral ),\n            REMOVEFILTERS ( dim_date ),\n"
     "            fact_referral[referral_date] <= _asAt,\n"
     "            ISBLANK ( fact_referral[clock_stop_date] ) || fact_referral[clock_stop_date] > _asAt\n        ) + 0\n    )",
     "#,0", "RTT", "Incomplete pathways open at the end of the selected period (capped at the data-as-at date)."),
    ("fact_referral", "RTT Waiting 18+ Weeks",
     "VAR _asAt = MIN ( MAX ( dim_date[date] ), [Data As At Date] )\n"
     "RETURN\n    IF (\n        MIN ( dim_date[date] ) <= [Data As At Date],\n"
     "        CALCULATE (\n            COUNTROWS ( fact_referral ),\n            REMOVEFILTERS ( dim_date ),\n"
     "            fact_referral[referral_date] <= _asAt - 126,\n"
     "            ISBLANK ( fact_referral[clock_stop_date] ) || fact_referral[clock_stop_date] > _asAt\n        ) + 0\n    )",
     "#,0", "RTT", "Incomplete pathways waiting 126 days (18 weeks) or more."),
    ("fact_referral", "RTT % Within 18 Weeks", "DIVIDE ( [RTT Waiting List] - [RTT Waiting 18+ Weeks], [RTT Waiting List] )", "0.0%", "RTT", "Share of incomplete pathways waiting under 18 weeks."),
    ("fact_referral", "RTT 52+ Week Waiters",
     "VAR _asAt = MIN ( MAX ( dim_date[date] ), [Data As At Date] )\n"
     "RETURN\n    IF (\n        MIN ( dim_date[date] ) <= [Data As At Date],\n"
     "        CALCULATE (\n            COUNTROWS ( fact_referral ),\n            REMOVEFILTERS ( dim_date ),\n"
     "            fact_referral[referral_date] <= _asAt - 364,\n"
     "            ISBLANK ( fact_referral[clock_stop_date] ) || fact_referral[clock_stop_date] > _asAt\n        ) + 0\n    )",
     "#,0", "RTT", "Incomplete pathways waiting 364 days (52 weeks) or more."),
    ("fact_referral", "RTT Clock Stops",
     "CALCULATE (\n    COUNTROWS ( fact_referral ),\n    USERELATIONSHIP ( fact_referral[clock_stop_date_key], dim_date[date_key] ),\n    fact_referral[is_open] = 0\n)",
     "#,0", "RTT", "Completed pathways by clock-stop date. (DEF-003 fix: excludes open pathways when no date filter applies.)"),
    ("fact_referral", "RTT Median Weeks Waited (Completed)",
     "DIVIDE (\n    CALCULATE (\n        MEDIAN ( fact_referral[days_waited] ),\n"
     "        USERELATIONSHIP ( fact_referral[clock_stop_date_key], dim_date[date_key] ),\n"
     "        fact_referral[is_open] = 0\n    ),\n    7\n)", "#,0.0", "RTT", "Median weeks waited for pathways completed in period."),
    # Inpatients
    ("fact_admission", "Admissions", "COUNTROWS ( fact_admission )", "#,0", "Inpatients", "Spells by admission date."),
    ("fact_admission", "Emergency Admissions", "CALCULATE ( [Admissions], fact_admission[admission_type] = \"Emergency\" )", "#,0", "Inpatients", "Emergency spells (method 21-28)."),
    ("fact_admission", "Elective Admissions", "CALCULATE ( [Admissions], fact_admission[admission_type] = \"Elective\" )", "#,0", "Inpatients", "Elective spells (method 11-13)."),
    ("fact_admission", "Discharges",
     "CALCULATE (\n    COUNTROWS ( fact_admission ),\n    USERELATIONSHIP ( fact_admission[discharge_date_key], dim_date[date_key] ),\n    fact_admission[is_discharged] = 1\n)",
     "#,0", "Inpatients", "Spells by discharge date. (DEF-003 fix: excludes undischarged spells when no date filter applies.)"),
    ("fact_admission", "Average LOS (Days)",
     "CALCULATE ( AVERAGE ( fact_admission[los_days] ), USERELATIONSHIP ( fact_admission[discharge_date_key], dim_date[date_key] ) )",
     "#,0.00", "Inpatients", "Mean length of stay of spells discharged in period (midnights)."),
    ("fact_admission", "30-Day Readmission Rate",
     "DIVIDE (\n    CALCULATE ( SUM ( fact_admission[readmitted_30d_flag] ), USERELATIONSHIP ( fact_admission[discharge_date_key], dim_date[date_key] ) ),\n    [Discharges]\n)",
     "0.0%", "Inpatients", "Discharges followed by an emergency readmission within 30 days / discharges."),
    # Assurance
    ("etl_control", "Data As At Date", "MAX ( etl_control[extract_date] )", "dd/mm/yyyy", "Assurance", "Extract (data-as-at) date of the loaded batch."),
    ("etl_control", "Last Refresh (UTC)", "MAX ( etl_control[run_utc] )", "dd/mm/yyyy hh:nn", "Assurance", "Time the ETL batch completed."),
    ("etl_control", "Source Rows", "SUM ( etl_control[source_rows] )", "#,0", "Assurance", "Rows received from source systems."),
    ("etl_control", "Loaded Rows", "SUM ( etl_control[loaded_rows] )", "#,0", "Assurance", "Rows loaded to the warehouse."),
    ("etl_control", "Rejected Rows", "SUM ( etl_control[rejected_rows] )", "#,0", "Assurance", "Rows quarantined by DQ reject rules."),
    ("etl_control", "Duplicates Removed", "SUM ( etl_control[duplicates_removed] )", "#,0", "Assurance", "Exact duplicate rows removed."),
    ("etl_control", "Load Completeness %", "DIVIDE ( [Loaded Rows], [Source Rows] - [Duplicates Removed] )", "0.00%", "Assurance", "Loaded / (source - duplicates)."),
    ("etl_control", "Tables Reconciled",
     "CALCULATE ( COUNTROWS ( etl_control ), etl_control[status] = \"RECONCILED\" ) + 0", "0", "Assurance", "Source tables whose counts reconcile."),
    ("dq_rule_summary", "DQ Affected Rows", "SUM ( dq_rule_summary[affected_rows] )", "#,0", "Assurance", "Rows affected by DQ rules."),
]

RELATIONSHIPS = [
    # (from table, from col, to table, to col, active)
    ("fact_ed_attendance", "arrival_date_key", "dim_date", "date_key", True),
    ("fact_ed_attendance", "site_key", "dim_site", "site_key", True),
    ("fact_ed_attendance", "patient_key", "dim_patient", "patient_key", True),
    ("fact_referral", "referral_date_key", "dim_date", "date_key", True),
    ("fact_referral", "clock_stop_date_key", "dim_date", "date_key", False),
    ("fact_referral", "specialty_key", "dim_specialty", "specialty_key", True),
    ("fact_referral", "patient_key", "dim_patient", "patient_key", True),
    ("fact_admission", "admission_date_key", "dim_date", "date_key", True),
    ("fact_admission", "discharge_date_key", "dim_date", "date_key", False),
    ("fact_admission", "site_key", "dim_site", "site_key", True),
    ("fact_admission", "specialty_key", "dim_specialty", "specialty_key", True),
    ("fact_admission", "patient_key", "dim_patient", "patient_key", True),
]

ROLES = [
    {
        "name": "Site Manager",
        "description": "Dynamic RLS: sees only sites mapped to their UPN in sec_user_site. RTT is trust-level by design.",
        "modelPermission": "read",
        "tablePermissions": [
            {"name": "dim_site", "filterExpression":
                "dim_site[site_code] IN CALCULATETABLE ( VALUES ( sec_user_site[site_code] ), sec_user_site[user_email] = LOWER ( USERPRINCIPALNAME () ) )"},
            {"name": "sec_user_site", "filterExpression": "sec_user_site[user_email] = LOWER ( USERPRINCIPALNAME () )"},
        ],
    },
    {"name": "Trust-wide", "description": "Executive / BI team: all sites.", "modelPermission": "read"},
]

FN_GET_TABLE = [
    "(tableName as text) as table =>",
    "let",
    "    Source = Table.PromoteHeaders(Csv.Document(File.Contents(DataFolder & tableName & \".csv\"), [Delimiter = \",\", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]), [PromoteAllScalars = true])",
    "in",
    "    Source",
]


def _id(*parts: str) -> str:
    return str(uuid.uuid5(NS, "/".join(parts)))


def build_model() -> dict:
    tables = []
    for tname, t in TABLES.items():
        cols = []
        for cname, ctype, extra in t["columns"]:
            col = {"name": cname, "dataType": BIM_TYPES[ctype], "sourceColumn": cname, "lineageTag": _id(tname, cname),
                   "summarizeBy": "none"}
            if ctype in (D, DT) and "formatString" not in extra:
                col["formatString"] = "General Date"
            col.update(extra)
            cols.append(col)
        type_list = ", ".join(f'{{"{c}", {M_TYPES[ty]}}}' for c, ty, _ in t["columns"])
        m = [
            "let",
            f'    Source = fnGetTable("{tname}"),',
            f'    Typed = Table.TransformColumnTypes(Source, {{{type_list}}}, "en-GB")',
            "in",
            "    Typed",
        ]
        table = {"name": tname, "lineageTag": _id(tname), "description": t["description"], "columns": cols,
                 "partitions": [{"name": tname, "mode": "import", "source": {"type": "m", "expression": m}}]}
        if t.get("dataCategory"):
            table["dataCategory"] = t["dataCategory"]
        if t.get("isHidden"):
            table["isHidden"] = True
        ms = [{"name": n, "expression": e.split("\n") if "\n" in e else e, "formatString": f, "displayFolder": fo,
               "description": de, "lineageTag": _id(tname, "m", n)}
              for (home, n, e, f, fo, de) in MEASURES if home == tname]
        if ms:
            table["measures"] = ms
        tables.append(table)

    rels = []
    for ft, fc, tt, tc, active in RELATIONSHIPS:
        r = {"name": _id("rel", ft, fc, tt, tc), "fromTable": ft, "fromColumn": fc, "toTable": tt, "toColumn": tc}
        if not active:
            r["isActive"] = False
        rels.append(r)

    expressions = [
        {"name": "DataFolder", "kind": "m", "lineageTag": _id("expr", "DataFolder"),
         "description": "Folder containing the warehouse CSV exports (powerbi/data). Must end with a backslash.",
         "expression": "\"C:\\WexmoorInsight\\powerbi\\data\\\" meta [IsParameterQuery = true, Type = \"Text\", IsParameterQueryRequired = true]"},
        {"name": "SqlServer", "kind": "m", "lineageTag": _id("expr", "SqlServer"),
         "description": "Azure SQL server used in TEST/PROD deployments (see deploy/parameter.yml).",
         "expression": "\"wexmoor-dw-dev.database.windows.net\" meta [IsParameterQuery = true, Type = \"Text\", IsParameterQueryRequired = true]"},
        {"name": "SqlDatabase", "kind": "m", "lineageTag": _id("expr", "SqlDatabase"),
         "expression": "\"wexmoor_dw\" meta [IsParameterQuery = true, Type = \"Text\", IsParameterQueryRequired = true]"},
        {"name": "fnGetTable", "kind": "m", "lineageTag": _id("expr", "fnGetTable"),
         "description": "Returns a warehouse table. CSV in dev; swapped to Sql.Database by CI/CD for service environments.",
         "expression": FN_GET_TABLE},
    ]
    return {
        "name": NAME,
        "compatibilityLevel": 1567,
        "model": {
            "culture": "en-GB",
            "sourceQueryCulture": "en-GB",
            "defaultPowerBIDataSourceVersion": "powerBI_V3",
            "dataAccessOptions": {"legacyRedirects": True, "returnErrorValuesAsNull": True},
            "tables": tables,
            "relationships": rels,
            "roles": ROLES,
            "expressions": expressions,
            "annotations": [
                {"name": "__PBI_TimeIntelligenceEnabled", "value": "0"},
                {"name": "PBIDesktopVersion", "value": "2.140"},
            ],
        },
    }


# ----------------------------------------------------------------------------- report
class Page:
    def __init__(self, name: str, display: str, ordinal: int):
        self.name, self.display, self.ordinal = name, display, ordinal
        self.visuals: list[dict] = []
        self.z = 0

    def add(self, cfg_single: dict, x, y, w, h):
        self.z += 1000
        vname = _id(self.name, str(self.z))[:20].replace("-", "")
        cfg = {"name": vname, "layouts": [{"id": 0, "position": {"x": x, "y": y, "z": self.z, "width": w, "height": h}}],
               "singleVisual": cfg_single}
        self.visuals.append({"x": x, "y": y, "z": self.z, "width": w, "height": h,
                             "config": json.dumps(cfg, separators=(",", ":")), "filters": "[]"})


def _lit(v: str) -> dict:
    return {"expr": {"Literal": {"Value": v}}}


def _query(fields: list[tuple[str, str, str]], order_by: tuple[str, str] | None = None):
    """fields: list of (kind 'M'|'C', table, name). Returns (prototypeQuery, queryRefs)."""
    aliases: dict[str, str] = {}
    for _, t, _n in fields + ([("C", *order_by)] if order_by else []):
        if t not in aliases:
            aliases[t] = f"t{len(aliases)}"
    frm = [{"Name": a, "Entity": t, "Type": 0} for t, a in aliases.items()]
    sel, refs = [], []
    for kind, t, n in fields:
        key = "Measure" if kind == "M" else "Column"
        ref = f"{t}.{n}"
        sel.append({key: {"Expression": {"SourceRef": {"Source": aliases[t]}}, "Property": n}, "Name": ref})
        refs.append(ref)
    q = {"Version": 2, "From": frm, "Select": sel}
    if order_by:
        q["OrderBy"] = [{"Direction": 1, "Expression": {"Column": {"Expression": {"SourceRef": {"Source": aliases[order_by[0]]}},
                                                                    "Property": order_by[1]}}}]
    return q, refs


def _title(text: str) -> dict:
    return {"title": [{"properties": {"show": _lit("true"), "text": _lit(f"'{text}'")}}]}


def card(page: Page, table: str, measure: str, title: str, x, y, w=200, h=110):
    q, refs = _query([("M", table, measure)])
    page.add({"visualType": "card", "projections": {"Values": [{"queryRef": refs[0]}]}, "prototypeQuery": q,
              "vcObjects": _title(title)}, x, y, w, h)


def chart(page: Page, vtype: str, cat: tuple[str, str], values: list[tuple[str, str]], title: str, x, y, w, h,
          order_by: tuple[str, str] | None = None):
    q, refs = _query([("C", *cat)] + [("M", t, m) for t, m in values], order_by)
    proj = {"Category": [{"queryRef": refs[0], "active": True}], "Y": [{"queryRef": r} for r in refs[1:]]}
    page.add({"visualType": vtype, "projections": proj, "prototypeQuery": q, "drillFilterOtherVisuals": True,
              "vcObjects": _title(title)}, x, y, w, h)


def table_visual(page: Page, fields: list[tuple[str, str, str]], title: str, x, y, w, h):
    q, refs = _query(fields)
    page.add({"visualType": "tableEx", "projections": {"Values": [{"queryRef": r} for r in refs]}, "prototypeQuery": q,
              "vcObjects": _title(title)}, x, y, w, h)


def slicer(page: Page, table: str, column: str, title: str, x, y, w=220, h=70):
    q, refs = _query([("C", table, column)])
    page.add({"visualType": "slicer", "projections": {"Values": [{"queryRef": refs[0], "active": True}]}, "prototypeQuery": q,
              "objects": {"data": [{"properties": {"mode": _lit("'Dropdown'")}}]}, "vcObjects": _title(title)}, x, y, w, h)


def textbox(page: Page, text: str, x, y, w, h, size="20pt"):
    page.add({"visualType": "textbox", "drillFilterOtherVisuals": True,
              "objects": {"general": [{"properties": {"paragraphs": [
                  {"textRuns": [{"value": text, "textStyle": {"fontSize": size, "fontWeight": "bold"}}]}]}}]}}, x, y, w, h)


def build_report() -> dict:
    pages = []
    ED, RTT, ADM, CTL, DQ = "fact_ed_attendance", "fact_referral", "fact_admission", "etl_control", "dq_rule_summary"

    p = Page("ReportSection01overview", "Executive Overview", 0)
    textbox(p, "Wexmoor Insight Portal - Executive Overview", 20, 10, 760, 50)
    card(p, CTL, "Data As At Date", "Data as at", 1060, 10, 200, 60)
    slicer(p, "dim_site", "site_name", "Site", 20, 70)
    slicer(p, "dim_date", "financial_year", "Financial year", 250, 70)
    for i, (t, m, ttl) in enumerate([(ED, "ED Attendances", "ED attendances"), (ED, "ED % Within 4 Hours", "ED 4-hour performance"),
                                     (RTT, "RTT Waiting List", "RTT waiting list"), (RTT, "RTT 52+ Week Waiters", "52+ week waiters"),
                                     (ADM, "Admissions", "Admissions"), (ADM, "30-Day Readmission Rate", "30-day readmissions")]):
        card(p, t, m, ttl, 20 + i * 207, 155, 200, 110)
    chart(p, "lineChart", ("dim_date", "month_start"), [(ED, "ED % Within 4 Hours"), (ED, "ED 4hr Local Target")],
          "ED 4-hour performance vs local target", 20, 280, 615, 420, order_by=("dim_date", "month_start"))
    chart(p, "lineChart", ("dim_date", "month_start"), [(RTT, "RTT Waiting List")],
          "RTT waiting list (end of month)", 645, 280, 615, 420, order_by=("dim_date", "month_start"))
    pages.append(p)

    p = Page("ReportSection02ed", "ED Performance", 1)
    textbox(p, "Emergency Department Performance", 20, 10, 760, 50)
    slicer(p, "dim_site", "site_name", "Site", 820, 5)
    slicer(p, "dim_date", "financial_year", "Financial year", 1050, 5)
    for i, (m, ttl) in enumerate([("ED Attendances", "Attendances"), ("ED % Within 4 Hours", "% within 4 hours"),
                                  ("ED 4hr Variance to Target", "Variance to target"), ("ED 12 Hour Waits", "12-hour waits"),
                                  ("ED Median Minutes In Dept", "Median minutes in dept"), ("ED Attendances YoY %", "Attendances YoY")]):
        card(p, ED, m, ttl, 20 + i * 207, 85, 200, 100)
    chart(p, "clusteredColumnChart", ("dim_date", "month_year"), [(ED, "ED Attendances")], "Attendances by month",
          20, 200, 615, 250, order_by=("dim_date", "month_key"))
    chart(p, "lineChart", ("dim_date", "month_start"), [(ED, "ED % Within 4 Hours"), (ED, "ED 4hr Local Target")],
          "4-hour performance by month", 645, 200, 615, 250, order_by=("dim_date", "month_start"))
    table_visual(p, [("C", "dim_site", "site_name"), ("M", ED, "ED Attendances"), ("M", ED, "ED % Within 4 Hours"),
                     ("M", ED, "ED 12 Hour Waits"), ("M", ED, "ED Median Minutes In Dept"), ("M", ED, "ED Admission Conversion %")],
                 "Performance by site", 20, 465, 1240, 240)
    pages.append(p)

    p = Page("ReportSection03rtt", "RTT Waiting List", 2)
    textbox(p, "Referral to Treatment (RTT) Waiting List", 20, 10, 760, 50)
    slicer(p, "dim_specialty", "division", "Division", 820, 5)
    slicer(p, "dim_date", "financial_year", "Financial year", 1050, 5)
    for i, (m, ttl) in enumerate([("RTT Waiting List", "Waiting list"), ("RTT % Within 18 Weeks", "% within 18 weeks"),
                                  ("RTT Waiting 18+ Weeks", "Waiting 18+ weeks"), ("RTT 52+ Week Waiters", "52+ week waiters"),
                                  ("RTT Clock Stops", "Clock stops"), ("RTT Median Weeks Waited (Completed)", "Median weeks (completed)")]):
        card(p, RTT, m, ttl, 20 + i * 207, 85, 200, 100)
    chart(p, "lineChart", ("dim_date", "month_start"), [(RTT, "RTT Waiting List"), (RTT, "RTT Waiting 18+ Weeks")],
          "Waiting list trend", 20, 200, 615, 505, order_by=("dim_date", "month_start"))
    chart(p, "clusteredBarChart", ("dim_specialty", "specialty_name"), [(RTT, "RTT Waiting List")],
          "Waiting list by specialty", 645, 200, 615, 505)
    pages.append(p)

    p = Page("ReportSection04ip", "Inpatients", 3)
    textbox(p, "Inpatient Activity", 20, 10, 760, 50)
    slicer(p, "dim_site", "site_name", "Site", 820, 5)
    slicer(p, "dim_date", "financial_year", "Financial year", 1050, 5)
    for i, (m, ttl) in enumerate([("Admissions", "Admissions"), ("Emergency Admissions", "Emergency"),
                                  ("Elective Admissions", "Elective"), ("Discharges", "Discharges"),
                                  ("Average LOS (Days)", "Average LOS (days)"), ("30-Day Readmission Rate", "30-day readmissions")]):
        card(p, ADM, m, ttl, 20 + i * 207, 85, 200, 100)
    chart(p, "clusteredColumnChart", ("dim_date", "month_year"), [(ADM, "Emergency Admissions"), (ADM, "Elective Admissions")],
          "Admissions by month and type", 20, 200, 1240, 250, order_by=("dim_date", "month_key"))
    table_visual(p, [("C", "dim_specialty", "specialty_name"), ("M", ADM, "Admissions"), ("M", ADM, "Average LOS (Days)"),
                     ("M", ADM, "30-Day Readmission Rate")], "By specialty", 20, 465, 1240, 240)
    pages.append(p)

    p = Page("ReportSection05dq", "Data Quality & Assurance", 4)
    textbox(p, "Data Quality & Assurance", 20, 10, 760, 50)
    for i, (m, ttl) in enumerate([("Last Refresh (UTC)", "Last refresh (UTC)"), ("Data As At Date", "Data as at"),
                                  ("Tables Reconciled", "Tables reconciled (of 4)"), ("Load Completeness %", "Load completeness"),
                                  ("Rejected Rows", "Rows quarantined"), ("Duplicates Removed", "Duplicates removed")]):
        card(p, CTL, m, ttl, 20 + i * 207, 70, 200, 100)
    table_visual(p, [("C", CTL, "source_table"), ("C", CTL, "target_table"), ("C", CTL, "source_rows"),
                     ("C", CTL, "duplicates_removed"), ("C", CTL, "rejected_rows"), ("C", CTL, "loaded_rows"), ("C", CTL, "status")],
                 "ETL row-count reconciliation", 20, 185, 1240, 200)
    table_visual(p, [("C", DQ, "rule_id"), ("C", DQ, "source_table"), ("C", DQ, "rule_description"), ("C", DQ, "action"),
                     ("M", DQ, "DQ Affected Rows")], "Data quality rule outcomes", 20, 395, 1240, 310)
    pages.append(p)

    sections = [{"name": pg.name, "displayName": pg.display, "displayOption": 1, "width": 1280, "height": 720,
                 "ordinal": pg.ordinal, "config": "{}", "filters": "[]", "visualContainers": pg.visuals} for pg in pages]
    cfg = {"version": "5.59", "themeCollection": {}, "activeSectionIndex": 0, "defaultDrillFilterOtherVisuals": True,
           "settings": {"useStylableVisualContainerHeader": True, "exportDataMode": 1}}
    return {"config": json.dumps(cfg), "layoutOptimization": 0, "resourcePackages": [], "sections": sections, "filters": "[]"}


def platform(item_type: str) -> dict:
    return {"$schema": "https://developer.microsoft.com/json-schemas/fabric/gitIntegration/platformProperties/2.0.0/schema.json",
            "metadata": {"type": item_type, "displayName": NAME},
            "config": {"version": "2.0", "logicalId": _id("platform", item_type)}}


def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


# ----------------------------------------------------------------------------- Microsoft Fabric target
# A second copy of the project in /fabric, read by Fabric Git integration. Identical model and report,
# but tables are read from the Fabric lakehouse SQL analytics endpoint, plus a notebook that loads it.
FABRIC = {
    "workspace_id": "6c0b6bd3-c3d5-42be-861c-534601f2d8c6",
    "lakehouse_id": "73b2b53e-c5a9-4701-a3da-d59f1f57d0bf",
    "lakehouse": "wexmoor_lh",
    "sql_endpoint": "5fejgjq3jd3etp2wyf54zhgihm-2nvqw3gvyo7efbq4kndad4wyyy.datawarehouse.fabric.microsoft.com",
    "data_url": "https://raw.githubusercontent.com/uaxr22/wexmoor-insight/main/powerbi/data/",
}
SQL_SOURCE_LINE = '    Source = Sql.Database(SqlServer, SqlDatabase){[Schema = "dbo", Item = tableName]}[Data]'


def build_fabric_model() -> dict:
    model = build_model()
    for e in model["model"]["expressions"]:
        if e["name"] == "fnGetTable":
            e["expression"] = [SQL_SOURCE_LINE if ln.strip().startswith("Source =") else ln for ln in e["expression"]]
            e["description"] = "Returns a warehouse table from the Fabric lakehouse SQL analytics endpoint."
        elif e["name"] == "SqlServer":
            e["expression"] = f'"{FABRIC["sql_endpoint"]}" meta [IsParameterQuery = true, Type = "Text", IsParameterQueryRequired = true]'
            e["description"] = "Fabric lakehouse SQL analytics endpoint."
        elif e["name"] == "SqlDatabase":
            e["expression"] = f'"{FABRIC["lakehouse"]}" meta [IsParameterQuery = true, Type = "Text", IsParameterQueryRequired = true]'
    return model


def notebook_source() -> str:
    tables = list(TABLES)
    cell = f'''# Loads the Wexmoor warehouse export (powerbi/data/*.csv in the GitHub repo) into lakehouse tables dbo.<name>.
# Columns are stored as text exactly as exported; the semantic model types them (same as the CSV path).
import pandas as pd
from pyspark.sql.types import StructType, StructField, StringType

BASE = "{FABRIC["data_url"]}"
ROOT = "abfss://{FABRIC["workspace_id"]}@onelake.dfs.fabric.microsoft.com/{FABRIC["lakehouse_id"]}/Tables/dbo"
TABLES = {tables!r}

results = []
for t in TABLES:
    pdf = pd.read_csv(BASE + t + ".csv", dtype=str, keep_default_na=False)
    pdf = pdf.astype(object).where(pdf != "", None)
    schema = StructType([StructField(c, StringType(), True) for c in pdf.columns])
    sdf = spark.createDataFrame(pdf.values.tolist(), schema)
    sdf.write.format("delta").mode("overwrite").option("overwriteSchema", "true").save(f"{{ROOT}}/{{t}}")
    results.append((t, len(pdf)))
    print(f"{{t}}: {{len(pdf):,}} rows")

# Reconciliation: rows written must equal rows in the export (TC-SIT-001 in Fabric)
for t, n in results:
    m = spark.read.format("delta").load(f"{{ROOT}}/{{t}}").count()
    assert m == n, f"{{t}}: wrote {{m}} rows, export has {{n}}"
print("All", len(results), "tables loaded and reconciled")'''
    meta_kernel = ["# META {", '# META   "kernel_info": {', '# META     "name": "synapse_pyspark"', "# META   },",
                   '# META   "dependencies": {}', "# META }"]
    meta_cell = ["# META {", '# META   "language": "python",', '# META   "language_group": "synapse_pyspark"', "# META }"]
    parts = ["# Fabric notebook source", "", "# METADATA ********************", "", *meta_kernel, "",
             "# MARKDOWN ********************", "", "# # Wexmoor Insight - load lakehouse",
             "# Run this once (and after each new export) before refreshing the WexmoorInsight semantic model.", "",
             "# CELL ********************", "", cell, "", "# METADATA ********************", "", *meta_cell, ""]
    return "\n".join(parts)


def write_project(base: Path, model: dict, logical_suffix: str = "") -> None:
    sm, rp = base / f"{NAME}.SemanticModel", base / f"{NAME}.Report"
    write_json(sm / "definition.pbism", {"version": "1.0", "settings": {}})
    write_json(sm / "model.bim", model)
    write_json(rp / "definition.pbir", {"version": "4.0", "datasetReference": {"byPath": {"path": f"../{NAME}.SemanticModel"}}})
    write_json(rp / "report.json", build_report())
    for folder, kind in [(sm, "SemanticModel"), (rp, "Report")]:
        pl = platform(kind)
        pl["config"]["logicalId"] = _id("platform", kind + logical_suffix)
        write_json(folder / ".platform", pl)


def main() -> None:
    write_json(HERE / f"{NAME}.pbip", {"version": "1.0", "artifacts": [{"report": {"path": f"{NAME}.Report"}}],
                                       "settings": {"enableAutoRecovery": True}})
    write_project(HERE, build_model())
    (HERE / ".gitignore").write_text("**/.pbi/localSettings.json\n**/.pbi/cache.abf\n")
    print(f"PBIP written to {HERE}")

    fab = HERE.parent / "fabric"
    write_project(fab, build_fabric_model(), "-fabric")
    nb = fab / "WexmoorLoad.Notebook"
    nb.mkdir(parents=True, exist_ok=True)
    (nb / "notebook-content.py").write_text(notebook_source(), encoding="utf-8")
    write_json(nb / ".platform", {"$schema": platform("Notebook")["$schema"],
                                  "metadata": {"type": "Notebook", "displayName": "WexmoorLoad"},
                                  "config": {"version": "2.0", "logicalId": _id("platform", "Notebook-fabric")}})
    print(f"Fabric items written to {fab}")


if __name__ == "__main__":
    main()
