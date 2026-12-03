# 9. Knowledge transfer and runbook

## 9.1 Everyday commands
| Task | Command |
|---|---|
| Set up | `python -m venv .venv`, then activate it, then `pip install -r requirements.txt` |
| Full build | `make build` (Windows: `set PYTHONPATH=src`, then `python -m wexmoor.generate_source`, `python -m wexmoor.etl.run_etl`, `python powerbi/build_pbip.py`) |
| Everything | `make test` (about 25 seconds) |
| Smoke only | `pytest -m smoke` |
| Regression pack | `pytest -m regression` |
| Prove tests can fail | `pytest -m faults`, or `WEXMOOR_FAULT=ed_4hr_boundary python -m wexmoor.etl.run_etl` followed by `pytest` |
| Assure an existing load | `WEXMOOR_USE_EXISTING=1 pytest` (tests data/ and powerbi/data/ as they are) |
| Evidence report | `make evidence` → `reports/test_evidence.html` |
| DAX pack against the Service | Set `PBI_*` env vars, then `python tools/run_dax_tests.py` |

## 9.2 How to…
- **Test a new measure:**
  1. Add it in `powerbi/build_pbip.py` and run `make pbip`.
  2. Add a DAX query in `tests/dax/queries` and an entry in `dax_tests.json`.
  3. Implement the expected logic in `oracle.py` (`query()`) and the import-data logic in `reporting_layer.py`.
  4. Run `make expectations` and review the JSON diff.
  5. Add a test case in `build_test_register.py`.
- **Add a DQ rule:**
  1. Add a CASE branch and description in `sql/duckdb/20_staging.sql`.
  2. Mirror the rule in `oracle.py`.
  3. Plant the defect in `generate_source.py` and the manifest.
  4. Add the rule to `check_quarantine_vs_manifest`.
- **Accept an intended KPI change:** update `tests/baselines/kpi_baseline.json` in the same pull request. The reviewer approves the new values.
- **Investigate a failure:** every check returns readable messages, for example `ED within_4hr: expected 53344 actual 53304`. Rerun the single test with `pytest -k <name> -vv`, then use the SQL pack in `sql/tsql/02_*` or DuckDB (`duckdb data/warehouse/wexmoor_dw.duckdb`) to drill into it.

## 9.3 Knowledge-transfer plan
| Session | Content | Outcome |
|---|---|---|
| 1 (1 hour) | Architecture, data flow, business rules, DQ rules | Team can explain how each KPI is derived |
| 2 (1.5 hours) | Framework walkthrough: oracle, checks, DAX pack, emulator | Team runs and reads the suite |
| 3 (1.5 hours) | Hands-on: add a measure and its test; inject a fault and watch it fail | Team extends the pack on its own |
| 4 (1 hour) | CI/CD, approvals, evidence, certificates | Team can run a release |
| Shadowing | Next release run by the internal team, with the Test Analyst reviewing | Sign-off of KT |

## 9.4 Repository map
`src/` generator and ETL · `sql/duckdb` ETL SQL · `sql/tsql` SQL Server DDL and validation pack · `powerbi/` PBIP, generator and deploy parameters · `tests/` framework and suites · `tools/` DAX runner, evidence, BPA · `test-management/` register, RTM, regression pack · `deploy/` fabric-cicd deploy · `.github/`, `azure-pipelines.yml` CI/CD · `docs/` this pack.
