# 7. Test completion report and testing certificate

## 7.1 Execution summary (build verification cycle, release v1.0.0)
| Measure | Result |
|---|---|
| Automated tests executed | **90**: 90 passed, 0 failed, 0 skipped |
| Test cases | 67 in total: **55 passed**; 5 automated (CD) pending Service deployment; 7 manual pending UAT |
| Critical / High test cases passed | 100% of those executable in CI (DAX, SIT and E2E cases in the Service are pending) |
| Fault injection | 5/5 injected defects detected; 0 false positives |
| ETL reconciliation | 4/4 sources RECONCILED (132,654 source rows → 132,297 loaded, 187 quarantined, 170 duplicates removed) |
| Requirements covered | 11/11 |
| Defects | 8 logged: 3 closed (1 High), 5 open (0 Critical, 0 High, 4 Medium, 1 Low) |
| Evidence | `reports/test_evidence.html`, `reports/junit.xml`, `reports/tc_results.json` |

## 7.2 Residual risks
1. **Service-stage tests not yet executed.** Deployment, refresh in the Power BI Service, the DAX pack in the Service and RLS impersonation all need a tenant, a service principal and workspaces. The pipelines are delivered and their parameterisation is tested, but they have not run against a live tenant.
2. **PBIP not opened in Power BI Desktop in this cycle.** `model.bim` and `report.json` are generated and checked statically (bindings, relationships, DAX references, layout). Desktop may still report issues on first open, for example theme or visual formatting defaults. MS-00 covers opening and checking it.
3. **Open Medium defects:** DEF-004/005 (source DQ), DEF-006 (readmission recency), DEF-007 (RTT RLS scope).

## 7.3 Recommendation
**Conditional sign-off for promotion to TEST.** Promotion to PROD depends on four things:
- (a) the CD TEST stage is green (refresh plus DAX pack 10/10)
- (b) manual scripts MS-00 to MS-07 have passed
- (c) the IAO decision on DEF-007
- (d) the Product Owner decision on DEF-006

---

## TESTING CERTIFICATE
**Wexmoor Health NHS Trust: Data & Analytics** *(fictitious organisation)*

| | |
|---|---|
| Product | Wexmoor Insight Portal (Power BI dashboards, semantic model, ETL and warehouse) |
| Release | v1.0.0 |
| Test phase | Build verification: system, SIT (CI scope), E2E (CI scope), regression |
| Environment | CI: DuckDB warehouse, PBIP static analysis, Python 3.12 |
| Test period | 03/12/2026 |
| Evidence reference | CI run artefact `test-evidence-<run>`; `reports/test_evidence.html` |
| Result | **PASSED: CONDITIONAL.** 55/55 executed test cases passed. 12 test cases are pending the Service and UAT stages |
| Conditions | Complete CD TEST stage; manual scripts MS-00..07; IAO decision on DEF-007; PO decision on DEF-006 |

I certify that the testing described above was carried out in line with the agreed test strategy, and that the results and evidence are a true record.

| Role | Name | Signature | Date |
|---|---|---|---|
| Test Analyst | ____________________ | ____________ | ___/___/______ |
| Test Lead | ____________________ | ____________ | ___/___/______ |
| Product Owner | ____________________ | ____________ | ___/___/______ |
| Information Asset Owner | ____________________ | ____________ | ___/___/______ |
