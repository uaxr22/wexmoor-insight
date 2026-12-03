"""Reporting-layer emulator.

Evaluates the DAX regression queries (tests/dax/queries) against the Power BI *export* tables
(powerbi/data/*.csv) - i.e. exactly the rows the semantic model imports - using the star-schema
relationships and filter semantics of the model, including dynamic RLS.

Used where no Power BI engine is available (local runs, PR builds). In the CD pipeline the
same queries run for real against the deployed model via tools/run_dax_tests.py, and both are
compared with the same oracle-derived expected results.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

import pandas as pd

ROLE_FILTER_SITE = "Site Manager"


@dataclass
class ReportingLayer:
    data_dir: Path
    user: str | None = None          # UPN for dynamic RLS emulation; None = Trust-wide role

    def _t(self, name: str) -> pd.DataFrame:
        return pd.read_csv(self.data_dir / f"{name}.csv")

    @cached_property
    def dim_date(self):
        d = self._t("dim_date")
        d["date"] = pd.to_datetime(d["date"])
        return d

    @cached_property
    def dim_site(self):
        s = self._t("dim_site")
        if self.user is not None:  # RLS: dim_site[site_code] IN sec_user_site for USERPRINCIPALNAME()
            sec = self._t("sec_user_site")
            allowed = set(sec.loc[sec["user_email"] == self.user.lower(), "site_code"])
            s = s[s["site_code"].isin(allowed)]
        return s

    @cached_property
    def ed(self):
        f = self._t("fact_ed_attendance")
        f = f.merge(self.dim_site[["site_key", "site_code"]], on="site_key", how="inner")  # RLS propagates 1:* to fact
        return f.merge(self.dim_date[["date_key", "month_key", "financial_year"]], left_on="arrival_date_key", right_on="date_key")

    @cached_property
    def ref(self):
        f = self._t("fact_referral")
        f["referral_date"] = pd.to_datetime(f["referral_date"])
        f["clock_stop_date"] = pd.to_datetime(f["clock_stop_date"])
        return f.merge(self._t("dim_specialty")[["specialty_key", "specialty_code"]], on="specialty_key")

    @cached_property
    def adm(self):
        f = self._t("fact_admission")
        f = f.merge(self.dim_site[["site_key"]], on="site_key", how="inner")
        f = f.merge(self.dim_date[["date_key", "financial_year"]], left_on="admission_date_key", right_on="date_key")
        dd = self.dim_date[["date_key", "financial_year"]].rename(columns={"date_key": "discharge_date_key", "financial_year": "dis_fy"})
        return f.merge(dd, on="discharge_date_key", how="left")

    @cached_property
    def data_as_at(self) -> pd.Timestamp:
        return pd.to_datetime(self._t("etl_control")["extract_date"]).max()

    # ---------------------------------------------------------------- measures (DAX semantics)
    def rtt_waiting(self, dates: pd.Series, min_days: int = 0, ref: pd.DataFrame | None = None):
        if dates.min() > self.data_as_at:
            return None
        as_at = min(dates.max(), self.data_as_at)
        r = self.ref if ref is None else ref
        m = (r["referral_date"] <= as_at - pd.Timedelta(days=min_days)) & (r["clock_stop_date"].isna() | (r["clock_stop_date"] > as_at))
        return int(m.sum())

    def query(self, qid: str) -> list[dict]:
        e, r, a, d = self.ed, self.ref, self.adm, self.dim_date
        if qid == "DAX-001":
            dis = a[a["is_discharged"] == 1]
            return [{
                "ED Attendances": len(e), "ED % Within 4 Hours": e["within_4hr_flag"].mean(),
                "ED 12 Hour Waits": int(e["over_12hr_flag"].sum()),
                "RTT Waiting List": self.rtt_waiting(d["date"]), "RTT Waiting 18+ Weeks": self.rtt_waiting(d["date"], 126),
                "RTT 52+ Week Waiters": self.rtt_waiting(d["date"], 364),
                "RTT Clock Stops": int((r["is_open"] == 0).sum()),
                "Admissions": len(a), "Discharges": len(dis), "Average LOS (Days)": dis["los_days"].mean(),
                "30-Day Readmission Rate": dis["readmitted_30d_flag"].sum() / len(dis) if len(dis) else None,
            }]
        if qid in ("DAX-002", "DAX-007", "DAX-010"):
            g = e.groupby("site_code").agg(n=("within_4hr_flag", "size"), w=("within_4hr_flag", "mean")).reset_index()
            return [{"site_code": s, "ED Attendances": int(n), "ED % Within 4 Hours": w} for s, n, w in g.itertuples(index=False)]
        if qid == "DAX-003":
            f = e[e["financial_year"] == "2025/26"].groupby("month_key").agg(n=("within_4hr_flag", "size"), w=("within_4hr_flag", "mean")).reset_index()
            return [{"month_key": int(m), "ED Attendances": int(n), "ED % Within 4 Hours": w} for m, n, w in f.itertuples(index=False)]
        if qid == "DAX-004":
            rows = []
            for mk, grp in d.groupby("month_key"):
                v = self.rtt_waiting(grp["date"])
                if v is not None:
                    rows.append({"month_key": int(mk), "RTT Waiting List": v})
            return rows
        if qid == "DAX-005":
            rows = []
            for code in sorted(self._t("dim_specialty")["specialty_code"]):
                sub = r[r["specialty_code"] == code]
                rows.append({"specialty_code": code, "RTT Waiting List": self.rtt_waiting(d["date"], ref=sub),
                             "RTT 52+ Week Waiters": self.rtt_waiting(d["date"], 364, ref=sub)})
            return rows
        if qid == "DAX-006":
            g = a.groupby(["financial_year", "admission_type"]).size().reset_index(name="n")
            return [{"financial_year": fy, "admission_type": t, "Admissions": int(n)} for fy, t, n in g.itertuples(index=False)]
        if qid == "DAX-008":
            dis = a[a["is_discharged"] == 1]
            g = dis.groupby("dis_fy").agg(n=("readmitted_30d_flag", "size"), rr=("readmitted_30d_flag", "mean"), los=("los_days", "mean")).reset_index()
            return [{"financial_year": fy, "Discharges": int(n), "30-Day Readmission Rate": rr, "Average LOS (Days)": los}
                    for fy, n, rr, los in g.itertuples(index=False)]
        if qid == "DAX-009":
            cnt = e.groupby("month_key").size()
            months = sorted(d.loc[d["financial_year"] == "2025/26", "month_key"].unique())
            return [{"month_key": int(mk), "ED Attendances": int(cnt[mk]),
                     "ED Attendances PY": int(cnt[mk - 100]) if (mk - 100) in cnt.index else None}
                    for mk in months if mk in cnt.index]
        raise KeyError(qid)
