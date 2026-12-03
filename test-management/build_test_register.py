"""Single source for the test case register, requirements traceability and regression pack.

    python test-management/build_test_register.py
Writes test_cases.csv, requirements.csv and regression_pack.csv next to this file.
"""
import csv
from pathlib import Path

HERE = Path(__file__).resolve().parent

REQUIREMENTS = [
    ("BR-01", "ED 4-hour performance, 12-hour waits and time in department reported by site and month", "Business"),
    ("BR-02", "RTT waiting list, 18-week and 52-week waits reported at month end and by specialty", "Business"),
    ("BR-03", "Inpatient admissions, discharges, length of stay and 30-day readmissions reported", "Business"),
    ("BR-04", "Data quality and load reconciliation visible to users (assurance page)", "Business"),
    ("BR-05", "Site managers see only their own sites (row-level security)", "Security"),
    ("BR-06", "No direct patient identifiers in the reporting layer (IG / data minimisation)", "IG"),
    ("BR-07", "Historic activity reported against patient attributes valid at the time (SCD2)", "Business"),
    ("BR-08", "Source data validated, cleansed and reconciled end to end (source -> DW -> Power BI)", "Data"),
    ("NFR-01", "Nightly ETL completes within SLA; report pages render within 5 seconds", "Performance"),
    ("NFR-02", "Dashboards usable and accessible (WCAG 2.2 AA principles, NHS digital service standards)", "Usability"),
    ("NFR-03", "Releases deployed via CI/CD with automated regression and sign-off evidence", "Process"),
]

# id, area, level, type, title, reqs, steps, expected, priority, automation, script, regression, smoke
A, M, CI = "Automated", "Manual", "Automated (CD)"
TC = [
    ("TC-SRC-001", "Source", "System", "Functional", "Source extracts present with agreed schema", "BR-08",
     "Check each of the 7 extracts exists; compare header to interface specification", "All files present; column names/order match spec", "High", A, "test_01_source.py::test_source_file_present_with_agreed_schema", "Y", "Y"),
    ("TC-SRC-002", "Source", "Integration", "Reconciliation", "Landing row counts equal source file row counts", "BR-08",
     "Count data rows per file; count rows in landing.<table>", "Counts equal for every table", "High", A, "test_01_source.py::test_landing_row_counts_match_source_files", "Y", "N"),
    ("TC-SRC-003", "Source", "System", "Test data", "Test data contains negative-path defects", "BR-08",
     "Inspect _defect_manifest.json", "Each defect category planted at least once", "Medium", A, "test_01_source.py::test_test_data_contains_planted_defects", "N", "N"),
    ("TC-ETL-001", "ETL", "System", "Reconciliation", "Control table: source = duplicates + rejected + loaded", "BR-04;BR-08",
     "Query audit.etl_control for latest batch", "Status RECONCILED for all 4 sources; identity holds", "Critical", A, "test_02_etl.py::test_control_table_reconciles", "Y", "Y"),
    ("TC-ETL-002", "ETL", "System", "Reconciliation", "Control counts equal independent oracle counts", "BR-08",
     "Derive expected counts from raw files with oracle; compare with control table", "All four counts equal per source", "Critical", A, "test_02_etl.py::test_control_counts_match_independent_oracle", "Y", "N"),
    ("TC-ETL-003", "ETL", "System", "Negative", "Reject rules quarantine the right rows with the right rule id", "BR-04;BR-08",
     "Compare quarantine counts by rule with oracle and planted-defect manifest", "Counts equal per rule (PAT-01, ED-01..03, RTT-01..02, ADM-01..02)", "Critical", A, "test_02_etl.py::test_reject_rules_quarantine_expected_rows", "Y", "N"),
    ("TC-ETL-004", "ETL", "System", "Functional", "Exact duplicates removed; no duplicate business keys", "BR-08",
     "Group facts by attendance_id/referral_id/spell_id", "No key appears more than once", "High", A, "test_02_etl.py::test_no_duplicate_business_keys", "Y", "N"),
    ("TC-ETL-005", "ETL", "System", "Functional", "Site codes cleansed (trim / upper case)", "BR-08",
     "Find landing rows with ' wx01'/'WX01  '; check fact site", "Resolved to the correct site, not Unknown", "Medium", A, "test_02_etl.py::test_cleansing_and_unknown_member_defaulting", "Y", "N"),
    ("TC-ETL-006", "ETL", "System", "Functional", "Unmatched codes default to Unknown member (-1)", "BR-08",
     "Count facts with key -1; compare with oracle", "Unknown site/specialty/patient counts equal oracle; nothing dropped", "High", A, "test_02_etl.py::test_cleansing_and_unknown_member_defaulting", "Y", "N"),
    ("TC-ETL-007", "ETL", "System", "Functional", "ETL re-run is idempotent", "BR-08",
     "Run ETL twice on the same warehouse", "New batch id; same loaded rows; no duplicates", "High", A, "test_08_e2e.py::test_etl_rerun_is_idempotent", "Y", "N"),
    ("TC-ETL-008", "ETL", "System", "Audit", "Quarantine records auditable", "BR-04",
     "Query audit.dq_quarantine", "Every row has rule id, description, source key and raw record", "Medium", A, "test_02_etl.py::test_quarantine_records_are_auditable", "N", "N"),
    ("TC-TRN-001", "Transformation", "System", "Boundary", "ED 4-hour flag incl. 240/241 minute boundary", "BR-01",
     "Check rows at exactly 240 and 241 minutes; recompute flag for all rows", "240 = within 4 hours; 241 = breach; no mismatches", "Critical", A, "test_03_transformations.py::test_ed_time_in_department_flags_and_240_minute_boundary", "Y", "N"),
    ("TC-TRN-002", "Transformation", "System", "Functional", "ED 12-hour wait flag (> 720 minutes)", "BR-01",
     "Recompute flag from timestamps", "No mismatches; totals equal oracle", "High", A, "test_03_transformations.py::test_ed_aggregates_match_oracle", "Y", "N"),
    ("TC-TRN-003", "Transformation", "System", "Functional", "Minutes in department derivation", "BR-01",
     "Recompute departure - arrival in minutes", "Equal for every row; sum equals oracle", "High", A, "test_03_transformations.py::test_ed_aggregates_match_oracle", "Y", "N"),
    ("TC-TRN-004", "Transformation", "System", "Functional", "RTT days waited and open status", "BR-02",
     "Recompute days waited to clock stop or extract date", "Row count, open count and total days equal oracle", "High", A, "test_03_transformations.py::test_rtt_days_waited_and_open_status", "Y", "N"),
    ("TC-TRN-005", "Transformation", "System", "Functional", "Admission type from method code", "BR-03",
     "Map 11-13 -> Elective, 21-28 -> Emergency", "Emergency count equals oracle", "High", A, "test_03_transformations.py::test_admission_type_and_length_of_stay", "Y", "N"),
    ("TC-TRN-006", "Transformation", "System", "Functional", "Length of stay (midnights)", "BR-03",
     "Recompute LOS for discharged spells", "Total LOS equals oracle; no negatives", "High", A, "test_03_transformations.py::test_admission_type_and_length_of_stay", "Y", "N"),
    ("TC-TRN-007", "Transformation", "System", "Functional", "30-day emergency readmission flag (row level)", "BR-03",
     "Independently compute flagged spells; compare sets", "Identical set of flagged spell ids", "Critical", A, "test_03_transformations.py::test_30_day_readmission_flag_row_level", "Y", "N"),
    ("TC-TRN-008", "Transformation", "System", "Boundary", "NHS financial year / quarter derivation", "BR-01;BR-02;BR-03",
     "Check 31/03/2025, 01/04/2025, 15/01/2026 and all dates", "2024/25 Q4, 2025/26 Q1, 2025/26 Q4; no mismatches", "Medium", A, "test_03_transformations.py::test_financial_year_and_quarter", "Y", "N"),
    ("TC-DW-001", "Data warehouse", "System", "Structural", "Surrogate keys unique, not null; Unknown members exist", "BR-08",
     "Count vs distinct keys per table", "Unique; one -1 row per dimension", "High", A, "test_04_warehouse.py::test_surrogate_keys_unique_and_unknown_members_present", "Y", "N"),
    ("TC-DW-002", "Data warehouse", "System", "Integrity", "Referential integrity of all fact foreign keys", "BR-08",
     "LEFT JOIN facts to dimensions", "Zero orphan rows", "Critical", A, "test_04_warehouse.py::test_referential_integrity", "Y", "Y"),
    ("TC-DW-003", "Data warehouse", "System", "Functional", "SCD2: exactly one current row per patient", "BR-07",
     "Group dim_patient by patient", "is_current sums to 1", "High", A, "test_04_warehouse.py::test_scd2_patient_history", "Y", "N"),
    ("TC-DW-004", "Data warehouse", "System", "Functional", "SCD2: no overlapping or gapped validity windows", "BR-07",
     "Compare valid_to + 1 day with next valid_from", "Contiguous history", "High", A, "test_04_warehouse.py::test_scd2_patient_history", "Y", "N"),
    ("TC-DW-005", "Data warehouse", "System", "Functional", "Facts join to the patient version valid on the event date", "BR-07",
     "Check event date between valid_from and valid_to; point-in-time example", "Zero misaligned rows; pre-change activity shows old GP practice", "High", A, "test_04_warehouse.py::test_facts_point_to_version_valid_at_event_date", "Y", "N"),
    ("TC-DW-006", "Data warehouse", "System", "Structural", "Date dimension contiguous and covers all fact dates", "BR-01;BR-02;BR-03",
     "Count days between min and max; compare fact date ranges", "No gaps; every fact date present", "Medium", A, "test_04_warehouse.py::test_date_dimension_contiguous_and_covers_facts", "Y", "N"),
    ("TC-DQ-001", "Data quality", "System", "Negative", "No logically impossible records in the warehouse", "BR-08",
     "Departure < arrival, discharge < admission, clock stop < referral, LOS < 0", "Zero rows", "Critical", A, "test_04_warehouse.py::test_business_rules_hold_in_warehouse", "Y", "Y"),
    ("TC-DQ-002", "Data quality", "System", "Negative", "No activity dated after the extract date", "BR-08",
     "Search facts for dates after 31/10/2026", "Zero rows", "High", A, "test_04_warehouse.py::test_business_rules_hold_in_warehouse", "Y", "Y"),
    ("TC-DQ-003", "Data quality", "System", "Completeness", "Mandatory fact columns populated", "BR-08",
     "Count nulls in mandatory columns", "Zero nulls", "High", A, "test_04_warehouse.py::test_mandatory_columns_populated", "Y", "N"),
    ("TC-DQ-004", "Data quality", "System", "Reconciliation", "DQ rule summary agrees with quarantine table", "BR-04",
     "Compare dq_rule_summary reject counts with quarantine", "Equal per rule", "Medium", A, "test_04_warehouse.py::test_dq_summary_matches_quarantine", "Y", "N"),
    ("TC-IG-001", "Information governance", "System", "Security", "No direct identifiers in exports or model", "BR-06",
     "Scan model columns and export files for NHS number/DOB/postcode/local id", "None found", "Critical", A, "test_05_semantic_model.py::test_no_patient_identifiers_in_model; test_07_reporting_layer.py::test_no_identifiers_in_power_bi_exports", "Y", "Y"),
    ("TC-SEC-001", "Security", "System", "Static", "RLS roles defined correctly", "BR-05",
     "Inspect model roles and filter expressions", "'Site Manager' filters dim_site by USERPRINCIPALNAME via sec_user_site; read only", "Critical", A, "test_05_semantic_model.py::test_rls_roles_defined_correctly", "Y", "N"),
    ("TC-SEC-002", "Security", "SIT", "Security", "RLS: site manager sees only mapped sites", "BR-05",
     "Evaluate ED/admissions as each mapped user", "Only mapped sites returned; UPN case-insensitive", "Critical", A, "test_07_reporting_layer.py::test_rls_site_manager_sees_only_mapped_sites", "Y", "N"),
    ("TC-SEC-003", "Security", "SIT", "Security", "RLS in Power BI Service via impersonation", "BR-05",
     "Run DAX-007 with impersonatedUserName ashby.gm", "Only WX02 returned", "Critical", CI, "tools/run_dax_tests.py (DAX-007)", "Y", "N"),
    ("TC-SEC-004", "Security", "SIT", "Security", "RLS: unmapped user sees no site data", "BR-05",
     "Evaluate as a user not in sec_user_site (locally and DAX-010 in service)", "No rows returned", "High", A, "test_07_reporting_layer.py::test_rls_unmapped_user_sees_nothing", "Y", "N"),
    ("TC-SEC-005", "Security", "UAT", "Security", "'View as role' check in Power BI Service", "BR-05",
     "In Service: Security > Test as role for each site manager", "Visuals show only mapped site; RTT trust-level as designed", "High", M, "Manual script MS-05", "Y", "N"),
    ("TC-MOD-001", "Semantic model", "Component", "Static", "Tables load via single import partition with typed columns", "BR-08",
     "Parse model.bim partitions and M", "Each table loads its own export; all columns typed", "High", A, "test_05_semantic_model.py::test_tables_have_single_import_partition_and_valid_types", "Y", "N"),
    ("TC-MOD-002", "Semantic model", "Component", "Static", "Star schema relationships valid and single-direction", "BR-08",
     "Parse relationships; verify one side unique in data", "1:* from dims to facts; one active date relationship per fact", "High", A, "test_05_semantic_model.py::test_relationships_valid_single_direction_star", "Y", "N"),
    ("TC-MOD-003", "Semantic model", "Component", "Static", "Measures documented, formatted; DAX references resolve", "NFR-03",
     "Lint every measure and RLS expression", "Format string, description, folder present; no broken refs; DIVIDE used", "Medium", A, "test_05_semantic_model.py::test_dax_references_resolve", "Y", "N"),
    ("TC-MOD-004", "Semantic model", "Component", "Static", "Date table marked; auto date/time off; sort-by valid", "BR-01",
     "Inspect dim_date properties and annotations", "dataCategory Time, key = date, TI disabled", "Medium", A, "test_05_semantic_model.py::test_date_table_marked_and_auto_datetime_off", "Y", "N"),
    ("TC-MOD-005", "Semantic model", "SIT", "Integration", "ETL export to model contract", "BR-08",
     "Compare model sourceColumns with export headers; type-cast values", "Identical column sets; all values castable", "Critical", A, "test_05_semantic_model.py::test_model_columns_match_etl_export_contract", "Y", "N"),
    ("TC-MOD-006", "Semantic model", "Component", "Static", "Best Practice Analyzer rules pass", "NFR-03",
     "Run Tabular Editor 2 CLI with tools/bpa_rules.json", "No error-severity violations", "Medium", CI, ".github/workflows/ci.yml (bpa job)", "Y", "N"),
    ("TC-KPI-001", "DAX / KPI", "SIT", "Calculation", "Headline KPIs (DAX-001)", "BR-01;BR-02;BR-03",
     "Run DAX-001; compare with oracle expected", "All 11 KPIs equal (ratios to 1e-9)", "Critical", A, "test_07_reporting_layer.py::test_dax_query_matches_expected[DAX-001]", "Y", "Y"),
    ("TC-KPI-002", "DAX / KPI", "SIT", "Calculation", "ED by site (DAX-002)", "BR-01",
     "Run DAX-002", "Per-site attendances and % within 4 hours equal expected", "High", A, "test_07_reporting_layer.py::test_dax_query_matches_expected[DAX-002]", "Y", "N"),
    ("TC-KPI-003", "DAX / KPI", "SIT", "Calculation", "ED monthly FY 2025/26 (DAX-003)", "BR-01",
     "Run DAX-003", "12 months equal expected", "High", A, "test_07_reporting_layer.py::test_dax_query_matches_expected[DAX-003]", "Y", "N"),
    ("TC-KPI-004", "DAX / KPI", "SIT", "Calculation", "RTT month-end waiting list (DAX-004)", "BR-02",
     "Run DAX-004", "46 month-end snapshots equal expected; months after data-as-at blank", "Critical", A, "test_07_reporting_layer.py::test_dax_query_matches_expected[DAX-004]", "Y", "N"),
    ("TC-KPI-005", "DAX / KPI", "SIT", "Calculation", "RTT by specialty incl. Unknown (DAX-005)", "BR-02",
     "Run DAX-005", "13 specialties equal expected", "High", A, "test_07_reporting_layer.py::test_dax_query_matches_expected[DAX-005]", "Y", "N"),
    ("TC-KPI-006", "DAX / KPI", "SIT", "Calculation", "Admissions by FY and type (DAX-006)", "BR-03",
     "Run DAX-006", "Equal expected", "High", A, "test_07_reporting_layer.py::test_dax_query_matches_expected[DAX-006]", "Y", "N"),
    ("TC-KPI-007", "DAX / KPI", "SIT", "Calculation", "Discharges, readmission rate, LOS by discharge FY (DAX-008)", "BR-03",
     "Run DAX-008 (USERELATIONSHIP)", "Equal expected", "Critical", A, "test_07_reporting_layer.py::test_dax_query_matches_expected[DAX-008]", "Y", "N"),
    ("TC-KPI-008", "DAX / KPI", "SIT", "Calculation", "Time intelligence: prior year (DAX-009)", "BR-01",
     "Run DAX-009", "PY equals same month last year; blank where no data", "Medium", A, "test_07_reporting_layer.py::test_dax_query_matches_expected[DAX-009]", "Y", "N"),
    ("TC-KPI-009", "DAX / KPI", "System", "Regression", "KPI baseline unchanged vs approved release", "NFR-03",
     "Compare DAX-001 with tests/baselines/kpi_baseline.json", "No drift (or approved baseline change in PR)", "High", A, "test_07_reporting_layer.py::test_kpi_baseline_unchanged", "Y", "N"),
    ("TC-SIT-001", "Integration", "SIT", "Reconciliation", "Warehouse to Power BI export reconciliation", "BR-08",
     "Compare row counts and column checksums DW vs export", "Equal", "Critical", A, "test_07_reporting_layer.py::test_warehouse_to_power_bi_export_reconciles", "Y", "Y"),
    ("TC-SIT-002", "Integration", "SIT", "Integration", "Dataset refresh in Power BI Service succeeds", "BR-08;NFR-01",
     "Trigger refresh via REST after deploy; poll status", "Refresh Completed; no errors", "Critical", CI, "deploy/deploy.py --refresh", "Y", "Y"),
    ("TC-SIT-003", "Integration", "SIT", "Integration", "Service KPIs equal SQL warehouse KPIs", "BR-08",
     "Run DAX pack in Service; run sql/tsql/02 KPI snapshot", "Values agree", "Critical", CI, "tools/run_dax_tests.py; sql/tsql/02_validation_and_reconciliation.sql", "Y", "N"),
    ("TC-SIT-004", "Integration", "SIT", "Integration", "Deployment parameterisation valid for DEV, TEST and PROD", "NFR-03;BR-08",
     "Apply powerbi/parameter.yml to model.bim for each environment", "Valid JSON; source swapped to Azure SQL; correct server per environment", "High", A, "test_10_deployment.py::test_parameter_yml_produces_valid_sql_model", "Y", "N"),
    ("TC-RPT-001", "Report", "SIT", "Static", "Every visual binds to an existing model field", "BR-01;BR-02;BR-03;BR-04",
     "Parse report.json prototype queries against model.bim", "No broken bindings", "Critical", A, "test_06_report.py::test_every_visual_field_exists_in_model", "Y", "Y"),
    ("TC-RPT-002", "Report", "System", "Static", "Agreed pages present in order", "BR-01;BR-02;BR-03;BR-04",
     "List report sections", "5 pages in agreed order", "Medium", A, "test_06_report.py::test_pages_present_in_agreed_order", "Y", "N"),
    ("TC-RPT-003", "Report", "System", "Usability", "Visuals titled, on canvas, not overlapping; slicers present", "NFR-02",
     "Inspect layout geometry", "All conditions met", "Medium", A, "test_06_report.py::test_visuals_titled_within_canvas_and_not_overlapping", "Y", "N"),
    ("TC-RPT-004", "Report", "UAT", "Functional", "Card values on each page match the SQL KPI snapshot", "BR-01;BR-02;BR-03",
     "Open report; clear slicers; compare cards with SQL pack output", "Values match (rounding per format string)", "Critical", M, "Manual script MS-01", "Y", "N"),
    ("TC-RPT-005", "Report", "UAT", "Functional", "Slicers and cross-filtering behave correctly", "BR-01;BR-02;BR-03",
     "Select site / financial year / division; click bars", "All visuals filter consistently; totals reconcile", "High", M, "Manual script MS-02", "Y", "N"),
    ("TC-RPT-006", "Report", "UAT", "Usability", "Accessibility and usability review", "NFR-02",
     "Keyboard navigation, tab order, alt text, contrast, colour not sole carrier of meaning", "No blocking accessibility issues", "High", M, "Manual script MS-03", "N", "N"),
    ("TC-RPT-007", "Report", "UAT", "Functional", "Data-as-at, refresh time and DQ page reflect latest batch", "BR-04",
     "Compare Data Quality page with audit.etl_control", "Matches latest batch; 4 of 4 reconciled", "High", M, "Manual script MS-04", "Y", "N"),
    ("TC-E2E-001", "End to end", "E2E", "End to end", "Fresh pipeline: raw source to Power BI KPIs", "BR-08",
     "Generate source, run ETL, export, evaluate KPIs; trace one record through all layers", "KPIs equal oracle from raw source; record traceable", "Critical", A, "test_08_e2e.py", "Y", "Y"),
    ("TC-E2E-002", "End to end", "E2E", "Fault injection", "Injected defects are detected (tests the tests)", "NFR-03",
     "Run ETL with each of 5 faults; run checks", "Every fault detected; clean run has no false positives", "High", A, "test_09_fault_injection.py", "Y", "N"),
    ("TC-E2E-003", "End to end", "E2E", "End to end", "Post-deployment E2E in Service (refresh + DAX pack + RLS)", "NFR-03",
     "CD pipeline deploy-test stage", "Refresh succeeds; DAX pack 10/10 pass", "Critical", CI, ".github/workflows/cd.yml", "Y", "N"),
    ("TC-E2E-004", "End to end", "UAT", "Business acceptance", "Business user walkthrough of portal scenarios", "BR-01;BR-02;BR-03;BR-05",
     "Operational manager answers 5 scripted business questions", "Answers correct; user confident in figures", "High", M, "Manual script MS-06", "N", "N"),
    ("TC-PERF-001", "Performance", "System", "Performance", "ETL completes within SLA", "NFR-01",
     "Time full ETL run", "< 60 s locally (scaled SLA in production)", "Medium", A, "test_08_e2e.py::test_etl_runtime_within_sla", "Y", "N"),
    ("TC-PERF-002", "Performance", "UAT", "Performance", "Report pages render within 5 seconds", "NFR-01",
     "Power BI Desktop Performance Analyzer, cold cache, each page", "All visuals < 5 s", "Medium", M, "Manual script MS-07", "N", "N"),
]

HEAD = ["test_case_id", "area", "test_level", "test_type", "title", "requirements", "steps", "expected_result",
        "priority", "automation", "automated_test", "regression_pack", "smoke_pack"]


def main() -> None:
    with open(HERE / "test_cases.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(HEAD)
        w.writerows(TC)
    with open(HERE / "requirements.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["requirement_id", "description", "category", "test_cases"])
        for rid, desc, cat in REQUIREMENTS:
            w.writerow([rid, desc, cat, "; ".join(t[0] for t in TC if rid in t[5].split(";"))])
    with open(HERE / "regression_pack.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["test_case_id", "title", "automation", "smoke", "how_to_run"])
        for t in TC:
            if t[11] == "Y":
                how = {A: "pytest -m regression", CI: "CD pipeline", M: "Manual script"}[t[9]]
                w.writerow([t[0], t[4], t[9], t[12], how])
    print(f"{len(TC)} test cases, {sum(t[11] == 'Y' for t in TC)} in regression pack, {len(REQUIREMENTS)} requirements")
    uncovered = [r[0] for r in REQUIREMENTS if not any(r[0] in t[5].split(';') for t in TC)]
    assert not uncovered, uncovered


if __name__ == "__main__":
    main()
