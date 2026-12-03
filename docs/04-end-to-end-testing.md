# 4. End-to-end (E2E) test specification

E2E tests run the whole product as a user would experience it: a new extract arrives, it is loaded, and the dashboards show correct figures to the right people.

## 4.1 E2E flow under test
```
PAS / EDS extracts ─► Landing ─► Staging + DQ rules ─► Quarantine
                                      │
                                      ▼
                     Star schema (dims, SCD2, facts) ─► audit.etl_control
                                      │
                                      ▼
            Power BI export / Azure SQL ─► Semantic model (DAX, RLS) ─► Report pages ─► User
```

## 4.2 E2E test cases
| ID | Title | Type | Steps | Expected result | Status |
|---|---|---|---|---|---|
| TC-E2E-001 | Fresh pipeline from raw source to KPIs | Automated | Build new temp environment: generate extracts → ETL → export → evaluate 11 headline KPIs; trace attendance from source row to export row | KPIs = oracle derived from raw files (ratios to 1e-9); traced record has same minutes, site, 4-hour flag at every layer | **Pass** |
| TC-E2E-002 | Fault injection | Automated | Re-run ETL 5 times, each with one injected defect; run the check library | Every fault detected; clean run raises no false positives | **Pass** (5/5 detected) |
| TC-E2E-003 | Post-deployment E2E in the Service | Automated (CD) | Deploy → refresh → DAX pack (10 queries incl. RLS) | Refresh Completed; 10/10 pass | Pending TEST deployment |
| TC-E2E-004 | Business walkthrough | Manual (MS-06) | Operational manager answers scripted questions on the portal | Correct answers; user confident | Pending UAT |

## 4.3 Fault-injection results (proves the regression pack can fail)
| Fault injected | Realistic defect it mimics | Detected by |
|---|---|---|
| `ed_4hr_boundary` | `<` used instead of `<=` 240 | ed_flags, ed_vs_oracle |
| `readmit_window` | 31-day window instead of 30 | readmission (row level) |
| `scd_overlap` | SCD2 validity windows overlap, so facts are duplicated | scd2, duplicates, control_reconciled, control_vs_oracle, ed_vs_oracle |
| `dedupe_missing` | Duplicate removal dropped from staging | control_reconciled, control_vs_oracle, ed_vs_oracle |
| `export_drop_rows` | Truncated export to Power BI | export_vs_dw |

## 4.4 Business E2E scenarios (UAT walkthrough, MS-06)
1. *"What was Ashby Vale's 4-hour performance in Q2 2025/26, and did it meet the local target?"*: ED page, site = Ashby Vale, FY 2025/26, read monthly line vs target.
2. *"How many patients have waited 52+ weeks for Trauma & Orthopaedics?"*: RTT page, specialty bar plus 52+ card, with the division slicer.
3. *"Is our emergency readmission rate improving?"*: Inpatients page, readmission card by FY. The user is told that the latest 30 days are incomplete (DEF-006).
4. *"Can I trust today's figures?"*: DQ page shows data as at 31/10/2026, 4 of 4 reconciled, quarantined rows by rule.
5. *"As the Wexmoor General manager, can I see Ashby Vale?"*: Signed in as a mapped site manager, the user sees no other site.

## 4.5 Evidence
Each run produces `reports/junit*.xml`, `reports/test_evidence.html|md` and `reports/tc_results.json`. CI keeps them as build artefacts for 90 days. The TEST stage keeps its evidence for 365 days, and the PROD approval references it.
