# 1. Summary note: Wexmoor Insight Portal

**Organisation:** Wexmoor Health NHS Trust. This trust is fictitious and all patient data is synthetic.
**Product:** Wexmoor Insight Portal, release v1.0.0
**Audience:** Head of Data & Analytics, BI Development Lead, Test Lead, Information Asset Owner (IAO)

## Purpose
The Insight Portal is a new suite of Power BI dashboards. It gives operational managers and executives one trusted view of three areas:

- urgent and emergency care
- elective waiting lists (Referral to Treatment, RTT)
- inpatient activity

It also has a **Data Quality & Assurance** page. This page shows every user how complete the latest data load was and which records were rejected.

## What was built
| Layer | Component | Detail |
|---|---|---|
| Sources | PAS and EDS extracts, plus reference data | 7 CSV extracts: patients (with history), ED attendances, referrals, admissions, sites, specialties, report-user access. Known defects are planted on purpose so the tests can prove the data quality (DQ) handling works. |
| ETL | Landing → Staging → Quarantine → Warehouse | SQL in `sql/duckdb`, run by `src/wexmoor/etl/run_etl.py`. Cleanses, types and de-duplicates the data and applies **27 DQ rules** (16 reject, 4 de-duplication, 7 cleanse, default or warn). Rejected rows go to `audit.dq_quarantine` with the raw record kept. |
| Data warehouse | Kimball star schema | `dim_date` (NHS financial year), `dim_site`, `dim_specialty`, `dim_patient` (pseudonymised, **SCD Type 2**), `fact_ed_attendance`, `fact_referral` (accumulating snapshot), `fact_admission`. Unknown members use key -1. A T-SQL version for SQL Server / Azure SQL is in `sql/tsql`. |
| Audit | Control & DQ tables | `audit.etl_control` holds the row-count reconciliation for each batch, using the identity *source = duplicates + rejected + loaded*. `audit.dq_rule_summary` holds the outcome of each rule. |
| Semantic model | Power BI (PBIP, `model.bim`) | 10 tables, 12 relationships (2 of them inactive role-playing dates), **33 DAX measures** in display folders, dynamic **RLS** (*Site Manager*, *Trust-wide*), marked date table, auto date/time off. |
| Report | Power BI report (PBIP) | 5 pages: Executive Overview, ED Performance, RTT Waiting List, Inpatients, Data Quality & Assurance. 55 visuals, with site, financial-year and division slicers. |
| Tests | Python/pytest framework | Independent oracle, reusable check library, a 10-query DAX regression pack, RLS emulation, static model and report analysis, E2E and fault injection. **90 automated tests** mapped to **67 test cases**. |
| CI/CD | GitHub Actions and Azure DevOps | The build, the full test pack, Best Practice Analyzer, and evidence publishing all run on every pull request. Deployment goes DEV → TEST → PROD through *fabric-cicd*, with refresh, DAX tests in the Service, and approval gates. |

## Key measures (business definitions)
- **ED % within 4 hours**: attendances with 240 minutes or less in the department, divided by all attendances. Exactly 240 minutes counts as within. The local target is 78% and can be configured.
- **ED 12-hour waits**: attendances with more than 720 minutes in the department.
- **RTT waiting list**: incomplete pathways open at the end of the selected period, capped at the data-as-at date. **18+ weeks** means 126 days or more. **52+ weeks** means 364 days or more.
- **30-day readmission rate**: discharges followed by an *emergency* admission within 30 days, divided by discharges (by discharge date).
- **Average LOS**: mean midnights between admission and discharge, for spells discharged in the period.

## Headline results (synthetic data as at 31/10/2026)
| KPI | Value |
|---|---|
| ED attendances (Nov 2024 – Oct 2026) | 70,361 |
| ED 4-hour performance | 75.8% (FY 2024/25 72.6% → FY 2026/27 YTD 77.8%) |
| ED 12-hour waits | 335 |
| RTT waiting list | 2,046 (460 at 18+ weeks; 61 at 52+ weeks) |
| Admissions / discharges | 30,516 / 30,375 |
| Average LOS | 3.32 days |
| 30-day readmission rate | 10.9% |
| Load reconciliation | 4 of 4 sources reconciled; 187 rows quarantined; 170 exact duplicates removed |

## Information governance and security
- The warehouse and reporting layer hold no NHS number, date of birth, full postcode or local patient ID. Patients are represented by a salted hash, an age band and a postcode district. Tests TC-IG-001 and BPA rule `WEX_IG_IDENTIFIERS` enforce this.
- Dynamic RLS limits site managers to the sites mapped to their UPN in `sec_user_site`. RTT is trust-level by design because referrals carry no site. This decision needs IAO sign-off (DEF-007).

## Assurance position
All automated tests pass (90/90), and all 5 injected faults were detected. One genuine DAX defect (DEF-003) was found and fixed during testing. The release is recommended for **conditional sign-off**. Before PROD approval, two things must be completed: the Service-stage tests (deployed refresh, DAX pack, RLS impersonation) and the manual UAT, accessibility and performance scripts. See Section 8.
