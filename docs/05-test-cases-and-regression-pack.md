# 5. Test cases, regression pack and automation

The complete register is in `test-management/test_cases.csv`, with 67 test cases. Each one has steps, expected results, priority, automation status, the automated test that covers it, and whether it is in the regression or smoke pack. Requirements traceability is in `requirements.csv`. The pack itself is in `regression_pack.csv`. All three are generated from `build_test_register.py`, so the register cannot drift from the code. `tests/test_00_traceability.py` fails the build if an automated test case has no test, or if a test points at an unknown case.

## 5.1 Coverage by area
| Area | Cases | Automated (CI) | Automated (CD) | Manual |
|---|---:|---:|---:|---:|
| Source / landing | 3 | 3 | – | – |
| ETL | 8 | 8 | – | – |
| Transformation rules | 8 | 8 | – | – |
| Data warehouse | 6 | 6 | – | – |
| Data quality | 4 | 4 | – | – |
| IG & security | 6 | 4 | 1 | 1 |
| Semantic model | 6 | 5 | 1 | – |
| DAX / KPI | 9 | 9 | – | – |
| Integration (SIT) | 4 | 2 | 2 | – |
| Report | 7 | 3 | – | 4 |
| End to end | 4 | 2 | 1 | 1 |
| Performance | 2 | 1 | – | 1 |
| **Total** | **67** | **55** | **5** | **7** |

By priority there are 22 Critical, 31 High and 14 Medium cases. Every one of the 11 requirements (BR-01..08, NFR-01..03) is covered by at least one case.

## 5.2 Regression pack
- **Smoke pack** (`pytest -m smoke`, about 5 seconds): 11 cases. Source schemas, control reconciliation, referential integrity, impossible records, IG scan, headline KPIs, report bindings, DW→export, E2E.
- **Full regression** (`pytest -m regression`): 62 cases. 53 run in CI on every pull request, 5 in CD after deployment, and 4 are manual scripts run before each major release.
- **KPI baseline** (`tests/baselines/kpi_baseline.json`): the approved v1.0.0 values. Any change to a headline KPI fails the build until a reviewer approves a new baseline in the pull request.

## 5.3 Automation framework design
```
tests/
  framework/oracle.py          independent re-implementation of business rules from raw source
  framework/checks.py          reusable check library (returns failures; used by tests AND fault injection)
  framework/reporting_layer.py evaluates DAX regression queries on imported data incl. RLS
  dax/queries/*.dax            DAX regression pack (also executed in the Service)
  dax/expected/*.json          oracle-derived expected results (reviewed in PRs)
  test_00 ... test_10          pytest suites by layer, tagged with @pytest.mark.tc("TC-...")
tools/
  run_dax_tests.py             runs the DAX pack against a deployed model (REST executeQueries, RLS impersonation)
  build_evidence_report.py     JUnit + register -> evidence HTML/MD + per-test-case status
  generate_dax_expectations.py regenerates expected results from the oracle
  bpa_rules.json               Tabular Editor Best Practice Analyzer rules (IG, DAX, metadata)
```

**Adding a test:**
1. Add the case to `build_test_register.py`.
2. Add a check function to `checks.py`, or a DAX query with its expected file.
3. Add a pytest test tagged with the case ID.
4. Run `make test`. The traceability test confirms the mapping.

## 5.4 CI/CD quality gates
| Stage | Trigger | Gate |
|---|---|---|
| PR build (CI) | Every PR and push | Lint → build from scratch → PBIP matches generator → smoke → regression/SIT/E2E → fault injection → evidence → BPA. Any failure blocks the merge |
| DEV | Merge to main | Deploy (fabric-cicd) → refresh → DAX pack in Service |
| TEST | Test Lead approval | Deploy → refresh → DAX pack incl. RLS impersonation → evidence kept 365 days |
| PROD | Formal sign-off (certificate) | Deploy → refresh → smoke (4/4 reconciled, data present) |

GitHub Actions: `.github/workflows/ci.yml` and `cd.yml`. Azure DevOps: `azure-pipelines.yml`. Both run the same commands.
