"""Reusable data validation library (the core of the testing framework).

Every check returns a list of failure messages - an empty list means PASS. Checks are used
by the pytest suite (which asserts the list is empty) AND by the fault-injection suite
(which asserts at least one check fails when a defect is injected). New checks added here
are automatically available to both.
"""
from __future__ import annotations

import math
from pathlib import Path

import pandas as pd

from .oracle import Oracle

FACT_KEYS = {
    "dw.fact_ed_attendance": "attendance_id",
    "dw.fact_referral": "referral_id",
    "dw.fact_admission": "spell_id",
}
FK_MAP = [
    ("dw.fact_ed_attendance", "site_key", "dw.dim_site"), ("dw.fact_ed_attendance", "patient_key", "dw.dim_patient"),
    ("dw.fact_ed_attendance", "arrival_date_key", "dw.dim_date:date_key"),
    ("dw.fact_referral", "specialty_key", "dw.dim_specialty"), ("dw.fact_referral", "patient_key", "dw.dim_patient"),
    ("dw.fact_referral", "referral_date_key", "dw.dim_date:date_key"), ("dw.fact_referral", "clock_stop_date_key", "dw.dim_date:date_key"),
    ("dw.fact_admission", "site_key", "dw.dim_site"), ("dw.fact_admission", "specialty_key", "dw.dim_specialty"),
    ("dw.fact_admission", "patient_key", "dw.dim_patient"), ("dw.fact_admission", "admission_date_key", "dw.dim_date:date_key"),
    ("dw.fact_admission", "discharge_date_key", "dw.dim_date:date_key"),
]
IDENTIFIER_COLUMNS = {"nhs_number", "date_of_birth", "postcode", "local_patient_id", "patient_name"}


def _scalar(con, sql: str):
    return con.execute(sql).fetchone()[0]


def values_equal(a, b, tol: float = 1e-9) -> bool:
    if a is None or (isinstance(a, float) and math.isnan(a)):
        return b is None or (isinstance(b, float) and math.isnan(b))
    if b is None or (isinstance(b, float) and math.isnan(b)):
        return False
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(float(a) - float(b)) <= tol * max(1.0, abs(float(a)))
    return str(a) == str(b)


def compare_rows(expected: list[dict], actual: list[dict], keys: list[str] | None = None, tol: float = 1e-9) -> list[str]:
    fails = []
    if keys:
        expected = sorted(expected, key=lambda r: tuple(str(r[k]) for k in keys))
        actual = sorted(actual, key=lambda r: tuple(str(r[k]) for k in keys))
    if len(expected) != len(actual):
        fails.append(f"row count expected {len(expected)} actual {len(actual)}")
    for i, (e, a) in enumerate(zip(expected, actual)):
        for col, ev in e.items():
            av = a.get(col)
            if not values_equal(ev, av, tol):
                fails.append(f"row {i} {({k: e[k] for k in keys} if keys else '')} [{col}] expected {ev!r} actual {av!r}")
    return fails[:25]


# ------------------------------------------------------------------ source / landing
def check_landing_counts(con, source_dir: Path) -> list[str]:
    fails = []
    for t in ["pas_patients", "eds_attendances", "pas_referrals", "pas_admissions", "ref_sites", "ref_specialties", "ref_user_access"]:
        with open(source_dir / f"{t}.csv", encoding="utf-8") as f:
            file_rows = sum(1 for _ in f) - 1
        land = _scalar(con, f"SELECT count(*) FROM landing.{t}")
        if file_rows != land:
            fails.append(f"{t}: file {file_rows} rows, landing {land}")
    return fails


# ------------------------------------------------------------------ ETL reconciliation
def check_control_reconciled(con) -> list[str]:
    rows = con.execute("""SELECT source_table, source_rows, duplicates_removed, rejected_rows, loaded_rows, status
                          FROM audit.etl_control WHERE batch_id = (SELECT max(batch_id) FROM audit.etl_control)""").fetchall()
    fails = [f"{r[0]}: status {r[5]} ({r[1]} != {r[2]}+{r[3]}+{r[4]})" for r in rows
             if r[5] != "RECONCILED" or r[1] != r[2] + r[3] + r[4]]
    if len(rows) != 4:
        fails.append(f"expected 4 control rows, found {len(rows)}")
    return fails


def check_control_vs_oracle(con, oracle: Oracle) -> list[str]:
    exp = oracle.expected_control()
    rows = con.execute("""SELECT source_table, source_rows, duplicates_removed, rejected_rows, loaded_rows
                          FROM audit.etl_control WHERE batch_id = (SELECT max(batch_id) FROM audit.etl_control)""").fetchall()
    fails = []
    for t, s, d, r, ld in rows:
        act = {"source_rows": s, "duplicates_removed": d, "rejected_rows": r, "loaded_rows": ld}
        for k, v in exp[t].items():
            if act[k] != v:
                fails.append(f"{t}.{k}: expected {v} actual {act[k]}")
    return fails


def check_quarantine_rules(con, oracle: Oracle) -> list[str]:
    exp = oracle.expected_rejections()
    act = dict(con.execute("""SELECT rule_id, count(*) FROM audit.dq_quarantine
                              WHERE batch_id = (SELECT max(batch_id) FROM audit.dq_quarantine) GROUP BY 1""").fetchall())
    return [f"{k}: expected {exp.get(k, 0)} quarantined, actual {act.get(k, 0)}"
            for k in sorted(set(exp) | set(act)) if exp.get(k, 0) != act.get(k, 0)]


def check_quarantine_vs_manifest(con, manifest: dict) -> list[str]:
    q = dict(con.execute("""SELECT rule_id, count(*) FROM audit.dq_quarantine
                            WHERE batch_id = (SELECT max(batch_id) FROM audit.dq_quarantine) GROUP BY 1""").fetchall())
    expect = {
        "PAT-01": manifest["pas_patients"]["invalid_nhs_number_rows"],
        "ED-01": manifest["eds_attendances"]["missing_departure"],
        "ED-02": manifest["eds_attendances"]["departure_before_arrival"],
        "ED-03": manifest["eds_attendances"]["future_arrival"],
        "RTT-01": manifest["pas_referrals"]["clock_stop_before_referral"],
        "RTT-02": manifest["pas_referrals"]["future_referral"],
        "ADM-01": manifest["pas_admissions"]["discharge_before_admission"],
        "ADM-02": manifest["pas_admissions"]["invalid_admission_method"],
    }
    return [f"{k}: planted {v}, quarantined {q.get(k, 0)}" for k, v in expect.items() if q.get(k, 0) != v]


def check_no_duplicate_business_keys(con) -> list[str]:
    fails = []
    for t, k in FACT_KEYS.items():
        n = _scalar(con, f"SELECT count(*) FROM (SELECT {k} FROM {t} GROUP BY {k} HAVING count(*) > 1)")
        if n:
            fails.append(f"{t}: {n} duplicated {k}")
    return fails


# ------------------------------------------------------------------ transformation rules
def check_ed_flags(con) -> list[str]:
    fails = []
    n = _scalar(con, """SELECT count(*) FROM dw.fact_ed_attendance
        WHERE minutes_in_dept <> date_diff('minute', arrival_datetime, departure_datetime)
           OR within_4hr_flag <> CASE WHEN minutes_in_dept <= 240 THEN 1 ELSE 0 END
           OR over_12hr_flag  <> CASE WHEN minutes_in_dept > 720 THEN 1 ELSE 0 END""")
    if n:
        fails.append(f"{n} ED rows with wrong minutes/4hr/12hr derivation")
    b = con.execute("""SELECT minutes_in_dept, min(within_4hr_flag), max(within_4hr_flag), count(*)
                       FROM dw.fact_ed_attendance WHERE minutes_in_dept IN (240, 241) GROUP BY 1 ORDER BY 1""").fetchall()
    bd = {r[0]: r for r in b}
    if 240 not in bd or bd[240][1] != 1:
        fails.append(f"boundary: 240 minutes must be within 4 hours, got {bd.get(240)}")
    if 241 not in bd or bd[241][2] != 0:
        fails.append(f"boundary: 241 minutes must breach, got {bd.get(241)}")
    return fails


def check_ed_vs_oracle(con, oracle: Oracle) -> list[str]:
    o = oracle.ed_valid
    act = con.execute("SELECT count(*), sum(within_4hr_flag), sum(over_12hr_flag), sum(admitted_flag), sum(minutes_in_dept) FROM dw.fact_ed_attendance").fetchone()
    exp = (len(o), int(o["within4"].sum()), int(o["over12"].sum()), int(o["admitted"].sum()), int(o["minutes"].sum()))
    names = ["rows", "within_4hr", "over_12hr", "admitted", "total_minutes"]
    return [f"ED {n}: expected {e} actual {a}" for n, e, a in zip(names, exp, act) if e != a]


def check_rtt_vs_oracle(con, oracle: Oracle) -> list[str]:
    o = oracle.referrals_valid
    act = con.execute("SELECT count(*), sum(is_open), sum(days_waited) FROM dw.fact_referral").fetchone()
    exp = (len(o), int(o["is_open"].sum()), int(o["days_waited"].sum()))
    return [f"RTT {n}: expected {e} actual {a}" for n, e, a in zip(["rows", "open", "days_waited"], exp, act) if e != a]


def check_admissions_vs_oracle(con, oracle: Oracle) -> list[str]:
    o = oracle.admissions_valid
    act = con.execute("""SELECT count(*), sum(CASE WHEN admission_type='Emergency' THEN 1 ELSE 0 END),
                                sum(los_days), sum(readmitted_30d_flag), sum(is_discharged) FROM dw.fact_admission""").fetchone()
    exp = (len(o), int((o["type"] == "Emergency").sum()), int(o["los"].sum()), int(o["readmit"].sum()), int(o["is_discharged"].sum()))
    names = ["rows", "emergency", "total_los", "readmissions_30d", "discharged"]
    return [f"Admissions {n}: expected {e} actual {a}" for n, e, a in zip(names, exp, act) if e != a]


def check_readmission_row_level(con, oracle: Oracle) -> list[str]:
    exp = set(oracle.admissions_valid.loc[oracle.admissions_valid["readmit"] == 1, "spell_id"])
    act = {r[0] for r in con.execute("SELECT spell_id FROM dw.fact_admission WHERE readmitted_30d_flag = 1").fetchall()}
    fails = []
    if act - exp:
        fails.append(f"{len(act - exp)} spells flagged but should not be, e.g. {sorted(act - exp)[:5]}")
    if exp - act:
        fails.append(f"{len(exp - act)} spells not flagged but should be, e.g. {sorted(exp - act)[:5]}")
    return fails


def check_financial_year(con) -> list[str]:
    bad = con.execute("""SELECT date, financial_year, financial_quarter FROM dw.dim_date
        WHERE financial_year <> CASE WHEN month(date) >= 4 THEN CAST(year(date) AS VARCHAR) || '/' || lpad(CAST((year(date)+1) % 100 AS VARCHAR), 2, '0')
                                    ELSE CAST(year(date)-1 AS VARCHAR) || '/' || lpad(CAST(year(date) % 100 AS VARCHAR), 2, '0') END
           OR financial_quarter <> CASE WHEN month(date) BETWEEN 4 AND 6 THEN 'Q1' WHEN month(date) BETWEEN 7 AND 9 THEN 'Q2'
                                        WHEN month(date) BETWEEN 10 AND 12 THEN 'Q3' ELSE 'Q4' END
        LIMIT 5""").fetchall()
    spot = dict(con.execute("SELECT CAST(date AS VARCHAR), financial_year || ' ' || financial_quarter FROM dw.dim_date WHERE date IN ('2025-03-31','2025-04-01','2026-01-15')").fetchall())
    fails = [f"dim_date FY/FQ wrong: {r}" for r in bad]
    want = {"2025-03-31": "2024/25 Q4", "2025-04-01": "2025/26 Q1", "2026-01-15": "2025/26 Q4"}
    fails += [f"{k}: expected {v}, got {spot.get(k)}" for k, v in want.items() if spot.get(k) != v]
    return fails


# ------------------------------------------------------------------ warehouse structure
def check_surrogate_keys(con) -> list[str]:
    fails = []
    for t, k in [("dw.dim_site", "site_key"), ("dw.dim_specialty", "specialty_key"), ("dw.dim_patient", "patient_key"),
                 ("dw.dim_date", "date_key"), ("dw.fact_ed_attendance", "ed_attendance_key"),
                 ("dw.fact_referral", "referral_key"), ("dw.fact_admission", "admission_key")]:
        n, d, nulls = con.execute(f"SELECT count(*), count(DISTINCT {k}), count(*) - count({k}) FROM {t}").fetchone()
        if n != d or nulls:
            fails.append(f"{t}.{k}: {n} rows, {d} distinct, {nulls} null")
    for t, k in [("dw.dim_site", "site_key"), ("dw.dim_specialty", "specialty_key"), ("dw.dim_patient", "patient_key")]:
        if _scalar(con, f"SELECT count(*) FROM {t} WHERE {k} = -1") != 1:
            fails.append(f"{t}: Unknown member (-1) missing")
    return fails


def check_referential_integrity(con) -> list[str]:
    fails = []
    for fact, col, dim in FK_MAP:
        dim_t, _, dim_k = dim.partition(":")
        dim_k = dim_k or col
        n = _scalar(con, f"SELECT count(*) FROM {fact} f LEFT JOIN {dim_t} d ON d.{dim_k} = f.{col} WHERE f.{col} IS NOT NULL AND d.{dim_k} IS NULL")
        if n:
            fails.append(f"{fact}.{col}: {n} orphan rows vs {dim_t}")
    return fails


def check_unknown_members(con, oracle: Oracle) -> list[str]:
    fails = []
    exp_site = int((oracle.ed_valid["site_code_dw"] == "UNK").sum())
    act_site = _scalar(con, "SELECT count(*) FROM dw.fact_ed_attendance WHERE site_key = -1")
    if exp_site != act_site:
        fails.append(f"ED unknown site: expected {exp_site} actual {act_site}")
    exp_spec = int((oracle.referrals_valid["spec"] == "UNK").sum())
    act_spec = _scalar(con, "SELECT count(*) FROM dw.fact_referral WHERE specialty_key = -1")
    if exp_spec != act_spec:
        fails.append(f"RTT unknown specialty: expected {exp_spec} actual {act_spec}")
    valid_pat = set(oracle.patients["local_patient_id"])
    exp_pat = int((~oracle.ed_valid["local_patient_id"].str.strip().isin(valid_pat)).sum())
    act_pat = _scalar(con, "SELECT count(*) FROM dw.fact_ed_attendance WHERE patient_key = -1")
    if exp_pat != act_pat:
        fails.append(f"ED unknown patient: expected {exp_pat} actual {act_pat}")
    # cleansed site codes must resolve to a real site, not Unknown
    dirty = _scalar(con, """SELECT count(*) FROM landing.eds_attendances l JOIN dw.fact_ed_attendance f ON f.attendance_id = trim(l.attendance_id)
                            WHERE l.site_code <> upper(trim(l.site_code)) AND f.site_key = -1""")
    if dirty:
        fails.append(f"{dirty} cleansable site codes defaulted to Unknown")
    return fails


def check_scd2(con) -> list[str]:
    fails = []
    n = _scalar(con, """SELECT count(*) FROM (SELECT local_patient_id FROM dw.dim_patient WHERE patient_key <> -1
                         GROUP BY 1 HAVING sum(is_current) <> 1)""")
    if n:
        fails.append(f"{n} patients without exactly one current row")
    n = _scalar(con, """SELECT count(*) FROM (
            SELECT valid_to, lead(valid_from) OVER (PARTITION BY local_patient_id ORDER BY valid_from) AS nf
            FROM dw.dim_patient WHERE patient_key <> -1) WHERE nf IS NOT NULL AND valid_to + INTERVAL 1 DAY <> nf""")
    if n:
        fails.append(f"{n} SCD2 validity windows overlap or leave a gap")
    n = _scalar(con, "SELECT count(*) FROM dw.dim_patient WHERE valid_to < valid_from")
    if n:
        fails.append(f"{n} SCD2 rows with valid_to < valid_from")
    return fails


def check_fact_scd_alignment(con) -> list[str]:
    fails = []
    for fact, dcol in [("dw.fact_ed_attendance", "CAST(f.arrival_datetime AS DATE)"), ("dw.fact_referral", "f.referral_date"),
                       ("dw.fact_admission", "CAST(f.admission_datetime AS DATE)")]:
        n = _scalar(con, f"""SELECT count(*) FROM {fact} f JOIN dw.dim_patient p ON p.patient_key = f.patient_key
                             WHERE f.patient_key <> -1 AND {dcol} NOT BETWEEN p.valid_from AND p.valid_to""")
        if n:
            fails.append(f"{fact}: {n} rows joined to the wrong patient version")
    return fails


def check_date_dimension(con) -> list[str]:
    fails = []
    n, mn, mx = con.execute("SELECT count(*), min(date), max(date) FROM dw.dim_date").fetchone()
    if n != (mx - mn).days + 1:
        fails.append(f"dim_date not contiguous: {n} rows between {mn} and {mx}")
    for fact, col in [("dw.fact_ed_attendance", "arrival_date_key"), ("dw.fact_referral", "referral_date_key"), ("dw.fact_admission", "admission_date_key")]:
        lo, hi = con.execute(f"SELECT min({col}), max({col}) FROM {fact}").fetchone()
        if lo < int(mn.strftime("%Y%m%d")) or hi > int(mx.strftime("%Y%m%d")):
            fails.append(f"{fact}.{col} range {lo}-{hi} outside dim_date")
    return fails


# ------------------------------------------------------------------ data quality in DW
def check_business_rules(con) -> list[str]:
    q = {
        "ED departure before arrival": "SELECT count(*) FROM dw.fact_ed_attendance WHERE departure_datetime < arrival_datetime",
        "Discharge before admission": "SELECT count(*) FROM dw.fact_admission WHERE discharge_datetime < admission_datetime",
        "Clock stop before referral": "SELECT count(*) FROM dw.fact_referral WHERE clock_stop_date < referral_date",
        "Future ED arrival": "SELECT count(*) FROM dw.fact_ed_attendance WHERE arrival_datetime > TIMESTAMP '2026-10-31 23:59:59'",
        "Future referral": "SELECT count(*) FROM dw.fact_referral WHERE referral_date > DATE '2026-10-31'",
        "Future admission": "SELECT count(*) FROM dw.fact_admission WHERE admission_datetime > TIMESTAMP '2026-10-31 23:59:59'",
        "Negative LOS": "SELECT count(*) FROM dw.fact_admission WHERE los_days < 0",
        "Invalid admission type": "SELECT count(*) FROM dw.fact_admission WHERE admission_type NOT IN ('Elective','Emergency')",
        "Open pathway with clock stop": "SELECT count(*) FROM dw.fact_referral WHERE (is_open = 1) <> (clock_stop_date IS NULL)",
    }
    return [f"{k}: {n} rows" for k, sql in q.items() if (n := _scalar(con, sql))]


def check_mandatory_columns(con) -> list[str]:
    cols = {
        "dw.fact_ed_attendance": ["attendance_id", "patient_key", "site_key", "arrival_date_key", "arrival_datetime", "departure_datetime", "minutes_in_dept"],
        "dw.fact_referral": ["referral_id", "patient_key", "specialty_key", "referral_date_key", "referral_date", "days_waited"],
        "dw.fact_admission": ["spell_id", "patient_key", "site_key", "specialty_key", "admission_date_key", "admission_type"],
    }
    fails = []
    for t, cs in cols.items():
        for c in cs:
            n = _scalar(con, f"SELECT count(*) FROM {t} WHERE {c} IS NULL")
            if n:
                fails.append(f"{t}.{c}: {n} nulls")
    return fails


def check_dq_summary_matches_quarantine(con) -> list[str]:
    rows = con.execute("""SELECT s.rule_id, s.affected_rows, coalesce(q.n, 0) FROM audit.dq_rule_summary s
        LEFT JOIN (SELECT rule_id, count(*) n FROM audit.dq_quarantine WHERE batch_id = (SELECT max(batch_id) FROM audit.dq_quarantine) GROUP BY 1) q
        USING (rule_id) WHERE s.action LIKE 'Reject%'""").fetchall()
    return [f"{r}: summary {a} vs quarantine {q}" for r, a, q in rows if a != q]


# ------------------------------------------------------------------ warehouse -> Power BI export
EXPORT_SOURCES = {
    "dim_date": "dw.dim_date", "dim_site": "dw.dim_site", "dim_specialty": "dw.dim_specialty", "dim_patient": "dw.dim_patient",
    "fact_ed_attendance": "dw.fact_ed_attendance", "fact_referral": "dw.fact_referral", "fact_admission": "dw.fact_admission",
    "sec_user_site": "dw.sec_user_site",
}


def check_export_vs_dw(con, export_dir: Path) -> list[str]:
    fails = []
    for name, dw in EXPORT_SOURCES.items():
        df = pd.read_csv(export_dir / f"{name}.csv")
        n = _scalar(con, f"SELECT count(*) FROM {dw}")
        if len(df) != n:
            fails.append(f"{name}: export {len(df)} rows vs warehouse {n}")
    for name, col in [("fact_ed_attendance", "minutes_in_dept"), ("fact_referral", "days_waited"), ("fact_admission", "los_days")]:
        s_exp = pd.read_csv(export_dir / f"{name}.csv")[col].sum()
        s_dw = _scalar(con, f"SELECT sum({col}) FROM dw.{name}")
        if int(s_exp) != int(s_dw):
            fails.append(f"{name}.{col}: export checksum {s_exp} vs warehouse {s_dw}")
    return fails


def check_no_identifiers_exported(export_dir: Path) -> list[str]:
    fails = []
    for f in sorted(export_dir.glob("*.csv")):
        cols = set(pd.read_csv(f, nrows=0).columns)
        bad = cols & IDENTIFIER_COLUMNS
        if bad:
            fails.append(f"{f.name}: contains identifiers {sorted(bad)}")
        head = f.read_text(encoding="utf-8")[:200000]
        import re
        if re.search(r"\b999\d{7}\b", head):
            fails.append(f"{f.name}: contains a value that looks like an NHS number")
    return fails
