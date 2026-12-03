# Wexmoor Insight Portal: Power BI analytics with an automated testing framework

> **Wexmoor Health NHS Trust is a fictitious organisation. All data is synthetic** (NHS numbers are in the 999 test range).

This is a working end-to-end analytics product. It covers synthetic PAS/EDS source extracts, an ETL with data-quality quarantine, a star-schema data warehouse (SCD2), a Power BI semantic model and report (PBIP, DAX, dynamic RLS), and the **testing and assurance framework** around them. The framework includes an independent oracle, SQL reconciliation, a DAX regression pack, SIT and E2E tests, fault injection, evidence generation and CI/CD.

## Quick start
```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
make build      # generate source -> ETL -> warehouse -> Power BI export -> PBIP
make test       # 90 automated tests (about 25 s)
make evidence   # reports/test_evidence.html
```
Windows without make: `set PYTHONPATH=src`, then run `python -m wexmoor.generate_source`, `python -m wexmoor.etl.run_etl`, `python powerbi/build_pbip.py` and `python -m pytest`.

**Open in Power BI Desktop:** open `powerbi/WexmoorInsight.pbip`, set the **DataFolder** parameter to the full path of `powerbi\data\` (ending with a backslash), then select Refresh. See `docs/08-manual-test-scripts.md`, MS-00.

## Documentation
| | |
|---|---|
| 1 | [Summary note](docs/01-summary-note.md) |
| 2 | [Test strategy and plan](docs/02-test-strategy-and-plan.md) |
| 3 | [SIT and integration testing](docs/03-sit-and-integration-testing.md) |
| 4 | [End-to-end testing](docs/04-end-to-end-testing.md) |
| 5 | [Test cases, regression pack and automation](docs/05-test-cases-and-regression-pack.md) |
| 6 | [Defect log](docs/06-defect-log.md) |
| 7 | [Test completion report and certificate](docs/07-test-completion-report-and-certificate.md) |
| 8 | [Manual test scripts](docs/08-manual-test-scripts.md) |
| 9 | [Knowledge transfer and runbook](docs/09-knowledge-transfer.md) |
| 10 | [Deployment setup (Power BI Service)](docs/10-deployment-setup.md) |
| – | [Business and DQ rules](docs/business-rules.md) · [Test case register](test-management/test_cases.csv) · [RTM](test-management/requirements.csv) · [Regression pack](test-management/regression_pack.csv) |

## Architecture
```
data/source/*.csv ──► sql/duckdb (landing → staging/quarantine → dw star schema → audit) ──► powerbi/data/*.csv
                                                                                          │
                     sql/tsql (SQL Server / Azure SQL DDL + validation pack)               ▼
                                                              powerbi/WexmoorInsight.pbip (model.bim + report.json)
                                                                                          │  fabric-cicd + parameter.yml
                                                                                          ▼
                                                              Power BI Service DEV → TEST → PROD (refresh, DAX tests, RLS)
```
