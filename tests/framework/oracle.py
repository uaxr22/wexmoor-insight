"""Independent test oracle.

Re-implements the documented business rules (docs/business-rules.md) directly from the RAW
source extracts using pandas - deliberately sharing NO code with the SQL ETL. Expected results
for reconciliation, KPI and DAX regression tests are derived from here, so a defect in the ETL,
the warehouse, the export or a DAX measure shows up as a difference.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

import pandas as pd

EXTRACT_DATE = pd.Timestamp("2026-10-31")
EXTRACT_CUTOFF = pd.Timestamp("2026-10-31 23:59:59")
ELECTIVE = {"11", "12", "13"}
EMERGENCY = {"21", "22", "23", "24", "25", "28"}
FIN_YEARS = ["2022/23", "2023/24", "2024/25", "2025/26", "2026/27"]


def nhs_valid(n: str) -> bool:
    if not isinstance(n, str) or len(n) != 10 or not n.isdigit():
        return False
    total = sum(int(d) * w for d, w in zip(n[:9], range(10, 1, -1)))
    chk = 11 - total % 11
    if chk == 10:
        return False
    return (0 if chk == 11 else chk) == int(n[9])


def fin_year(d: pd.Timestamp) -> str:
    y = d.year if d.month >= 4 else d.year - 1
    return f"{y}/{(y + 1) % 100:02d}"


def _read(path: Path) -> pd.DataFrame:
    return pd.read_csv(path, dtype=str, keep_default_na=False)


@dataclass
class Oracle:
    source_dir: Path

    # ------------------------------------------------------------------ cleansed entities
    @cached_property
    def manifest(self) -> dict:
        return json.loads((self.source_dir / "_defect_manifest.json").read_text())

    @cached_property
    def sites(self) -> set[str]:
        return set(_read(self.source_dir / "ref_sites.csv")["site_code"].str.strip().str.upper())

    @cached_property
    def specialties(self) -> set[str]:
        return set(_read(self.source_dir / "ref_specialties.csv")["specialty_code"].str.strip())

    @cached_property
    def patients(self) -> pd.DataFrame:
        p = _read(self.source_dir / "pas_patients.csv").drop_duplicates()
        p = p[p["nhs_number"].map(nhs_valid)].copy()
        p["last_updated"] = pd.to_datetime(p["last_updated"])
        return p.sort_values(["local_patient_id", "last_updated"])

    @cached_property
    def patient_versions(self) -> pd.DataFrame:
        p = self.patients.copy()
        p["vfrom"] = p.groupby("local_patient_id")["last_updated"].transform(lambda s: s.dt.normalize())
        first = p.groupby("local_patient_id").cumcount() == 0
        p.loc[first, "vfrom"] = pd.Timestamp("1900-01-01")
        p["vto"] = p.groupby("local_patient_id")["vfrom"].shift(-1) - pd.Timedelta(days=1)
        p["vto"] = p["vto"].fillna(pd.Timestamp("2262-01-01"))
        return p

    @cached_property
    def ed(self) -> pd.DataFrame:
        e = _read(self.source_dir / "eds_attendances.csv").drop_duplicates().copy()
        e["arr"] = pd.to_datetime(e["arrival_datetime"], errors="coerce")
        e["dep"] = pd.to_datetime(e["departure_datetime"].replace("", None), errors="coerce")
        e["site"] = e["site_code"].str.strip().str.upper()
        dup = e["attendance_id"].duplicated(keep=False)
        e["reject"] = None
        e.loc[dup, "reject"] = "ED-05"
        e.loc[e["arr"] > EXTRACT_CUTOFF, "reject"] = "ED-03"
        e.loc[e["dep"] < e["arr"], "reject"] = "ED-02"
        e.loc[e["dep"].isna(), "reject"] = "ED-01"
        e.loc[e["arr"].isna(), "reject"] = "ED-04"
        return e

    @cached_property
    def ed_valid(self) -> pd.DataFrame:
        e = self.ed[self.ed["reject"].isna()].copy()
        e["minutes"] = ((e["dep"] - e["arr"]).dt.total_seconds() // 60).astype(int)
        e["within4"] = (e["minutes"] <= 240).astype(int)
        e["over12"] = (e["minutes"] > 720).astype(int)
        e["admitted"] = (e["disposal_code"].str.strip().str.upper() == "ADM").astype(int)
        e["site_code_dw"] = e["site"].where(e["site"].isin(self.sites), "UNK")
        e["month_key"] = e["arr"].dt.year * 100 + e["arr"].dt.month
        e["fy"] = e["arr"].map(fin_year)
        return e

    @cached_property
    def referrals(self) -> pd.DataFrame:
        r = _read(self.source_dir / "pas_referrals.csv").drop_duplicates().copy()
        r["rdate"] = pd.to_datetime(r["referral_received_date"], errors="coerce")
        r["sdate"] = pd.to_datetime(r["clock_stop_date"].replace("", None), errors="coerce")
        dup = r["referral_id"].duplicated(keep=False)
        r["reject"] = None
        r.loc[dup, "reject"] = "RTT-04"
        r.loc[r["sdate"] < r["rdate"], "reject"] = "RTT-01"
        r.loc[r["rdate"] > EXTRACT_DATE, "reject"] = "RTT-02"
        r.loc[r["rdate"].isna(), "reject"] = "RTT-03"
        return r

    @cached_property
    def referrals_valid(self) -> pd.DataFrame:
        r = self.referrals[self.referrals["reject"].isna()].copy()
        r["spec"] = r["specialty_code"].str.strip().where(r["specialty_code"].str.strip().isin(self.specialties), "UNK")
        r["is_open"] = r["sdate"].isna().astype(int)
        r["days_waited"] = (r["sdate"].fillna(EXTRACT_DATE) - r["rdate"]).dt.days
        return r

    @cached_property
    def admissions(self) -> pd.DataFrame:
        a = _read(self.source_dir / "pas_admissions.csv").drop_duplicates().copy()
        a["adm"] = pd.to_datetime(a["admission_datetime"], errors="coerce")
        a["dis"] = pd.to_datetime(a["discharge_datetime"].replace("", None), errors="coerce")
        m = a["admission_method_code"].str.strip()
        dup = a["spell_id"].duplicated(keep=False)
        a["reject"] = None
        a.loc[dup, "reject"] = "ADM-05"
        a.loc[a["adm"] > EXTRACT_CUTOFF, "reject"] = "ADM-03"
        a.loc[~m.isin(ELECTIVE | EMERGENCY), "reject"] = "ADM-02"
        a.loc[a["dis"] < a["adm"], "reject"] = "ADM-01"
        a.loc[a["adm"].isna(), "reject"] = "ADM-04"
        return a

    @cached_property
    def admissions_valid(self) -> pd.DataFrame:
        a = self.admissions[self.admissions["reject"].isna()].copy()
        a["type"] = a["admission_method_code"].str.strip().map(lambda c: "Elective" if c in ELECTIVE else "Emergency")
        a["los"] = (a["dis"].dt.normalize() - a["adm"].dt.normalize()).dt.days
        a["site_code_dw"] = a["site_code"].str.strip().str.upper().where(a["site_code"].str.strip().str.upper().isin(self.sites), "UNK")
        # 30-day emergency readmission (independent implementation via self-merge)
        idx = a[a["dis"].notna()][["spell_id", "local_patient_id", "dis"]]
        em = a[a["type"] == "Emergency"][["spell_id", "local_patient_id", "adm"]].rename(columns={"spell_id": "r_spell"})
        j = idx.merge(em, on="local_patient_id")
        j = j[(j["r_spell"] != j["spell_id"]) & (j["adm"] > j["dis"]) &
              (j["adm"].dt.normalize() <= j["dis"].dt.normalize() + pd.Timedelta(days=30))]
        a["readmit"] = a["spell_id"].isin(set(j["spell_id"])).astype(int)
        a["is_discharged"] = a["dis"].notna().astype(int)
        a["adm_fy"] = a["adm"].map(fin_year)
        a["dis_fy"] = a["dis"].map(lambda d: fin_year(d) if pd.notna(d) else None)
        return a

    # ------------------------------------------------------------------ expected counts
    def expected_control(self) -> dict[str, dict[str, int]]:
        out = {}
        for name, raw, keep in [
            ("pas_patients", "pas_patients.csv", lambda: len(self.patients)),
            ("eds_attendances", "eds_attendances.csv", lambda: len(self.ed_valid)),
            ("pas_referrals", "pas_referrals.csv", lambda: len(self.referrals_valid)),
            ("pas_admissions", "pas_admissions.csv", lambda: len(self.admissions_valid)),
        ]:
            df = _read(self.source_dir / raw)
            loaded = keep()
            dups = len(df) - len(df.drop_duplicates())
            out[name] = {"source_rows": len(df), "duplicates_removed": dups,
                         "rejected_rows": len(df) - dups - loaded, "loaded_rows": loaded}
        return out

    def expected_rejections(self) -> dict[str, int]:
        c: dict[str, int] = {}
        for df in (self.ed, self.referrals, self.admissions):
            for k, v in df["reject"].value_counts().items():
                c[k] = int(v)
        p = _read(self.source_dir / "pas_patients.csv").drop_duplicates()
        c["PAT-01"] = int((~p["nhs_number"].map(nhs_valid)).sum())
        return c

    # ------------------------------------------------------------------ KPI / DAX query expectations
    def waiting_list(self, as_at: pd.Timestamp, min_days: int = 0, df: pd.DataFrame | None = None) -> int:
        r = self.referrals_valid if df is None else df
        open_ = (r["rdate"] <= as_at) & (r["sdate"].isna() | (r["sdate"] > as_at))
        return int((open_ & (r["rdate"] <= as_at - pd.Timedelta(days=min_days))).sum())

    def query(self, qid: str) -> list[dict]:
        e, r, a = self.ed_valid, self.referrals_valid, self.admissions_valid
        if qid == "DAX-001":
            dis = a[a["is_discharged"] == 1]
            return [{
                "ED Attendances": len(e), "ED % Within 4 Hours": e["within4"].mean(), "ED 12 Hour Waits": int(e["over12"].sum()),
                "RTT Waiting List": self.waiting_list(EXTRACT_DATE), "RTT Waiting 18+ Weeks": self.waiting_list(EXTRACT_DATE, 126),
                "RTT 52+ Week Waiters": self.waiting_list(EXTRACT_DATE, 364), "RTT Clock Stops": int((r["is_open"] == 0).sum()),
                "Admissions": len(a), "Discharges": len(dis), "Average LOS (Days)": dis["los"].mean(),
                "30-Day Readmission Rate": dis["readmit"].sum() / len(dis),
            }]
        if qid in ("DAX-002", "DAX-007", "DAX-010"):
            g = e.groupby("site_code_dw").agg(n=("within4", "size"), w=("within4", "mean")).reset_index()
            rows = [{"site_code": s, "ED Attendances": int(n), "ED % Within 4 Hours": w} for s, n, w in g.itertuples(index=False)]
            if qid == "DAX-007":
                rows = [x for x in rows if x["site_code"] == "WX02"]
            if qid == "DAX-010":
                rows = []
            return sorted(rows, key=lambda x: x["site_code"])
        if qid == "DAX-003":
            f = e[e["fy"] == "2025/26"].groupby("month_key").agg(n=("within4", "size"), w=("within4", "mean")).reset_index()
            return [{"month_key": int(m), "ED Attendances": int(n), "ED % Within 4 Hours": w} for m, n, w in f.itertuples(index=False)]
        if qid == "DAX-004":
            rows = []
            m = pd.Timestamp("2023-01-01")
            while m <= EXTRACT_DATE:
                month_end = m + pd.offsets.MonthEnd(0)
                as_at = min(month_end, EXTRACT_DATE)
                rows.append({"month_key": m.year * 100 + m.month, "RTT Waiting List": self.waiting_list(as_at)})
                m = m + pd.offsets.MonthBegin(1)
            return rows
        if qid == "DAX-005":
            specs = sorted(self.specialties | {"UNK"})
            rows = []
            for s in specs:
                sub = r[r["spec"] == s]
                rows.append({"specialty_code": s, "RTT Waiting List": self.waiting_list(EXTRACT_DATE, df=sub),
                             "RTT 52+ Week Waiters": self.waiting_list(EXTRACT_DATE, 364, df=sub)})
            return rows
        if qid == "DAX-006":
            g = a.groupby(["adm_fy", "type"]).size().reset_index(name="n")
            return [{"financial_year": fy, "admission_type": t, "Admissions": int(n)} for fy, t, n in g.itertuples(index=False)]
        if qid == "DAX-008":
            dis = a[a["is_discharged"] == 1]
            g = dis.groupby("dis_fy").agg(n=("readmit", "size"), rr=("readmit", "mean"), los=("los", "mean")).reset_index()
            return [{"financial_year": fy, "Discharges": int(n), "30-Day Readmission Rate": rr, "Average LOS (Days)": los}
                    for fy, n, rr, los in g.itertuples(index=False)]
        if qid == "DAX-009":
            cnt = e.groupby("month_key").size()
            rows = []
            for mk in sorted(e.loc[e["fy"] == "2025/26", "month_key"].unique()):
                py = cnt.get(mk - 100)
                rows.append({"month_key": int(mk), "ED Attendances": int(cnt[mk]), "ED Attendances PY": None if py is None else int(py)})
            return rows
        raise KeyError(qid)
