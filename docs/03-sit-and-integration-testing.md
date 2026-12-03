# 3. System integration testing (SIT) and integration test specification

SIT proves that each pair of components agrees on its **interface contract**, and that data crosses every boundary without loss, duplication or corruption. Each interface below has an owner, a contract, automated tests and an expected result.

## 3.1 Integration points
| # | Interface | Contract | Tests | Expected result |
|---|---|---|---|---|
| I1 | PAS/EDS extract → Landing | Interface spec: 7 files, column names and order, CSV UTF-8, one header row | TC-SRC-001, TC-SRC-002 | Schemas identical; landing rows = file rows |
| I2 | Landing → Staging/Quarantine | DQ rule catalogue (docs/business-rules.md) | TC-ETL-001..006, TC-ETL-008 | Every row accounted for: source = duplicates + rejected + loaded |
| I3 | Staging → Warehouse | Star schema DDL, SCD2, unknown members | TC-DW-001..006, TC-TRN-001..008 | Keys unique; zero orphans; SCD2 contiguous; aggregates = oracle |
| I4 | Warehouse → Power BI export / Azure SQL views | Export column list; IG exclusions | TC-SIT-001, TC-IG-001 | Row counts and checksums equal; no identifiers |
| I5 | Export → Semantic model | `model.bim` columns, types, relationships | TC-MOD-005, TC-MOD-002 (data check) | Same column sets; values castable; one-side keys unique; no missing keys |
| I6 | Semantic model → Report | Visual field bindings | TC-RPT-001 | Every bound field or measure exists |
| I7 | Repository → Power BI Service | fabric-cicd + `parameter.yml` | TC-SIT-004 (parameterisation), TC-SIT-002 (CD deploy and refresh) | Valid model per environment; source swapped to Azure SQL; refresh Completed |
| I8 | Deployed model → Users | RLS, Execute Queries | TC-SEC-003/004, TC-SIT-003 (DAX pack in Service) | DAX results = oracle expectations; RLS limits rows |
| I9 | Service KPIs ↔ SQL warehouse | KPI snapshot query (`sql/tsql/02`) | TC-SIT-003, TC-RPT-004 (manual) | Same values |

## 3.2 SIT scenarios
| ID | Scenario | Steps | Expected |
|---|---|---|---|
| SIT-01 | Clean nightly load | Run ETL on standard extract | 4/4 sources RECONCILED; DQ page updates; data-as-at = 31/10/2026 |
| SIT-02 | Extract with schema drift (column renamed) | Rename `site_code` in a copy of the EDS file; run TC-SRC-001 | ETL stops at staging (column not found) and TC-SRC-001 pinpoints the drift. Nothing is exported, so users keep the previous good data |
| SIT-03 | Resent file (duplicates) | Load extract containing 120 exact duplicates | Duplicates removed (ED-00 = 120); no duplicate attendance IDs |
| SIT-04 | Reference data gap | ED rows with unmapped site `WX99` | Loaded against the *Unknown* site; visible on the DQ page (ED-W2 = 15); totals still reconcile |
| SIT-05 | Patient not on PAS / invalid NHS number | ED rows for patients missing from the valid PAS set | Activity kept with Unknown patient (279 rows); patient rows quarantined (PAT-01 = 22) |
| SIT-06 | Model and export contract change | Developer adds a column to the export only | TC-MOD-005 fails in the PR until model.bim is updated |
| SIT-07 | Report bound to a renamed measure | Rename a measure in the model only | TC-RPT-001 fails in the PR |
| SIT-08 | Deployment to TEST | CD deploy-test job | Source swapped to SQL; refresh Completed; DAX pack 10/10 |
| SIT-09 | RLS in the Service | DAX-007 as ashby.gm, DAX-010 as an unmapped user | Only WX02; no rows |
| SIT-10 | Re-run / recovery | Run the ETL twice | New batch; same counts; no duplicates (TC-ETL-007) |

## 3.3 Integration test data
The standard synthetic extract is used. Its known defect counts let every negative-path SIT scenario assert an exact number, not just "some rows".

## 3.4 Execution and results (this cycle)
- **I1–I7:** automated in CI. **All passed.** (90/90 tests passed. The deployment parameterisation was tested for DEV, TEST and PROD.)
- **I8–I9:** automated in the CD pipeline, plus manual TC-RPT-004. **Pending** the first deployment to the TEST workspace. The pipeline and scripts are delivered, but they have not been run against a live tenant in this cycle.
