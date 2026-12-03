# 2. Test strategy and plan

## 2.1 Objectives
1. Prove that data is **complete, accurate and traceable** from the source extract to the Power BI visual.
2. Prove that each KPI matches its agreed business definition, including the edge cases.
3. Prove that **security and IG** controls work: RLS, and no identifiers in the reporting layer.
4. Leave behind a **sustainable framework** that the internal team can run and extend: a reusable check library, a regression pack, CI/CD gates, and evidence that is generated automatically.

## 2.2 Scope
**In scope:** source interface schemas; landing; staging cleansing and DQ rules; quarantine; the star schema and SCD2; the ETL control table; the Power BI export; the semantic model (relationships, DAX, RLS, metadata); report structure and bindings; deployment parameterisation; refresh in the Service; UAT; accessibility; performance.

**Out of scope:** source-system (PAS/EDS) functional testing; Power BI platform and gateway infrastructure; penetration testing (organisational IT security owns this).

## 2.3 Approach: risk-based, shift-left, automate the repeatable
| Risk | Impact | Mitigation and tests |
|---|---|---|
| Rows lost or duplicated between layers | Wrong activity counts | Control-table identity, independent oracle counts, DW→export reconciliation (TC-ETL-001/002, TC-SIT-001) |
| Business rule misimplemented (e.g. 4-hour boundary) | National/local performance misreported | Boundary data planted at 240/241 minutes; oracle comparison (TC-TRN-001); fault injection proves detection |
| DAX filter-context errors | KPI correct in one visual, wrong in another | DAX regression pack across grand total, by site, by month, by specialty, by FY, prior year (TC-KPI-001..008) |
| Historic attribute drift | Activity attributed to the wrong GP or practice | SCD2 tests and a point-in-time example (TC-DW-003..005) |
| RLS leakage | IG breach | Static role tests, emulation per user, Service impersonation (TC-SEC-001..005) |
| Identifiers exposed | IG breach | Column and value scans plus a BPA rule (TC-IG-001) |
| Report and model drift | Broken visuals after a model change | Report↔model binding test, BPA, CI gate (TC-RPT-001, TC-MOD-006) |
| Tests that cannot fail | False assurance | Fault injection (TC-E2E-002) |

## 2.4 Test levels
| Level | What | Where | Who |
|---|---|---|---|
| Component | Static model and report analysis, DAX lint, BPA | Every PR (CI) | Automated |
| System | ETL, transformations, DW structure, DQ rules | Every PR (CI) | Automated |
| **SIT / integration** | Contracts and reconciliation between layers: source→landing, DW→export, export→model, model→report, deployed model→Service refresh, Service DAX vs SQL | CI and CD (DEV/TEST) | Automated + Test Analyst |
| **End to end** | Fresh run from raw source to KPI; record trace; fault injection; post-deployment E2E in the Service | CI and CD | Automated |
| UAT | Business walkthroughs, card-vs-SQL checks, accessibility, performance | TEST workspace | Business users + Test Analyst |

## 2.5 Test oracle strategy
Expected results never come from the code under test. `tests/framework/oracle.py` re-implements every documented rule **from the raw source files in pandas**, independently of the SQL ETL. The DAX regression expectations (`tests/dax/expected`) are generated from the oracle and reviewed in pull requests. The same expected files are used in two places:
- locally, against the export data through the reporting-layer emulator
- in the Power BI Service, through the Execute Queries REST API

## 2.6 Test data management
Synthetic, deterministic data (seed 20261031) uses the NHS test number range (999…). It holds **known defects**, recorded in `_defect_manifest.json`, so that negative paths are always exercised: invalid NHS numbers, duplicates, departure before arrival, future dates, unknown codes, dirty codes, 240/241-minute boundaries, and 900 SCD2 changes. No live patient data is used in any non-production environment.

## 2.7 Environments
| Env | Data | Purpose |
|---|---|---|
| Local / CI | DuckDB warehouse + CSV export | Build verification, regression, SIT contracts, E2E, faults |
| DEV workspace | Azure SQL DEV (synthetic) | Deploy, refresh, DAX pack |
| TEST workspace | Azure SQL TEST (synthetic) | SIT in the Service, RLS impersonation, UAT, performance |
| PROD workspace | Azure SQL PROD (live) | Smoke only: refresh succeeds, 4/4 loads reconciled, data present |

## 2.8 Entry and exit criteria
**Entry:** the build is green; source interface specification v1.0 is agreed; test data is loaded; the business rules document is signed off.
**Exit:**
- 100% of Critical and High test cases pass.
- No open Critical or High defects.
- Medium defects have an agreed workaround.
- The regression pack is green in TEST.
- The evidence pack is generated, and the test certificate is signed by the Test Lead, Product Owner and IAO.

## 2.9 Defect management
Defects are logged in the defect log and the team's tracker with severity (Critical, High, Medium, Low), priority, layer, root cause and the test case that found them. Data quality issues that originate in a source system are raised with the system owner and tracked to closure. Each one is visible to users through the DQ page.

## 2.10 Deliverables
- Test strategy and plan (this section)
- Test case register (67 cases) and requirements traceability (11 requirements)
- Regression pack (62 cases: 53 automated in CI, 5 automated in CD, 4 manual)
- SIT and E2E specifications
- Manual test scripts MS-01..07
- Automated suite and CI/CD pipelines
- Defect log
- Evidence report (HTML/MD, generated per run)
- Test completion report and certificate
- Knowledge transfer guide

## 2.11 Roles
- **Test Analyst:** strategy, framework, execution, evidence.
- **BI Developer:** fixes and unit checks.
- **Data Engineer:** ETL fixes and source liaison.
- **Product Owner:** UAT and acceptance.
- **IAO:** IG and RLS sign-off.
- **Test Lead:** approves the TEST gate.
