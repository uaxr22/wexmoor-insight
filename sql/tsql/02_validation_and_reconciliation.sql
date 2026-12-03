/* =====================================================================
   Wexmoor Insight Portal - SQL validation & reconciliation pack (T-SQL)
   For manual / exploratory testing in SSMS or Azure Data Studio.
   Each check returns ZERO ROWS when it passes (except the KPI snapshot).
   Test case ids map to test-management/test_cases.csv
   ===================================================================== */
DECLARE @batch VARCHAR(20) = (SELECT TOP 1 batch_id FROM audit.etl_control ORDER BY run_utc DESC);
DECLARE @extract_date DATE = '2026-10-31';

/* TC-ETL-001  Row count reconciliation: source = duplicates + rejected + loaded */
SELECT * FROM audit.etl_control
WHERE batch_id = @batch AND source_rows <> duplicates_removed + rejected_rows + loaded_rows;

/* TC-ETL-002  Landing vs warehouse count for ED (independent recount) */
SELECT 'ED' AS area, l.cnt AS landing_distinct, q.cnt AS quarantined, f.cnt AS fact_rows
FROM (SELECT COUNT(*) cnt FROM (SELECT DISTINCT * FROM landing.eds_attendances) d) l
CROSS JOIN (SELECT COUNT(*) cnt FROM audit.dq_quarantine WHERE batch_id=@batch AND source_table='eds_attendances') q
CROSS JOIN (SELECT COUNT(*) cnt FROM dw.fact_ed_attendance) f
WHERE l.cnt <> q.cnt + f.cnt;

/* TC-DQ-001  Duplicate business keys in facts */
SELECT attendance_id, COUNT(*) FROM dw.fact_ed_attendance GROUP BY attendance_id HAVING COUNT(*) > 1;
SELECT referral_id,  COUNT(*) FROM dw.fact_referral      GROUP BY referral_id  HAVING COUNT(*) > 1;
SELECT spell_id,     COUNT(*) FROM dw.fact_admission     GROUP BY spell_id     HAVING COUNT(*) > 1;

/* TC-DQ-004  Business rule: departure must not precede arrival */
SELECT * FROM dw.fact_ed_attendance WHERE departure_datetime < arrival_datetime;

/* TC-TRN-001  4-hour flag derivation incl. 240/241 minute boundary */
SELECT * FROM dw.fact_ed_attendance
WHERE within_4hr_flag <> CASE WHEN DATEDIFF(MINUTE, arrival_datetime, departure_datetime) <= 240 THEN 1 ELSE 0 END;

/* TC-RI-001  Orphan foreign keys (should never happen - Unknown member = -1) */
SELECT f.* FROM dw.fact_ed_attendance f LEFT JOIN dw.dim_site s ON s.site_key = f.site_key WHERE s.site_key IS NULL;
SELECT f.* FROM dw.fact_referral f LEFT JOIN dw.dim_specialty s ON s.specialty_key = f.specialty_key WHERE s.specialty_key IS NULL;
SELECT f.* FROM dw.fact_admission f LEFT JOIN dw.dim_patient p ON p.patient_key = f.patient_key WHERE p.patient_key IS NULL;

/* TC-SCD-001  Exactly one current row per patient */
SELECT local_patient_id FROM dw.dim_patient WHERE patient_key <> -1
GROUP BY local_patient_id HAVING SUM(CAST(is_current AS INT)) <> 1;

/* TC-SCD-002  No overlapping or gapped validity windows */
WITH v AS (
  SELECT local_patient_id, valid_from, valid_to,
         LEAD(valid_from) OVER (PARTITION BY local_patient_id ORDER BY valid_from) AS next_from
  FROM dw.dim_patient WHERE patient_key <> -1)
SELECT * FROM v WHERE next_from IS NOT NULL AND DATEADD(DAY, 1, valid_to) <> next_from;

/* TC-SCD-003  Fact rows point at the patient version valid on the event date */
SELECT f.attendance_id FROM dw.fact_ed_attendance f
JOIN dw.dim_patient p ON p.patient_key = f.patient_key
WHERE f.patient_key <> -1 AND CAST(f.arrival_datetime AS DATE) NOT BETWEEN p.valid_from AND p.valid_to;

/* TC-IG-001  No direct identifiers in the reporting layer */
SELECT TABLE_SCHEMA, TABLE_NAME, COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS
WHERE TABLE_SCHEMA = 'dw' AND COLUMN_NAME IN ('nhs_number','date_of_birth','postcode','patient_name');

/* TC-KPI-xxx  KPI snapshot - compare with Power BI cards (expected values: tests/baselines/kpi_baseline.json) */
SELECT
  (SELECT COUNT(*) FROM dw.fact_ed_attendance)                                                     AS ed_attendances,
  (SELECT CAST(SUM(CAST(within_4hr_flag AS INT)) AS DECIMAL(12,4)) / COUNT(*) FROM dw.fact_ed_attendance) AS ed_pct_within_4hr,
  (SELECT SUM(CAST(over_12hr_flag AS INT)) FROM dw.fact_ed_attendance)                             AS ed_12hr_waits,
  (SELECT COUNT(*) FROM dw.fact_referral WHERE referral_date <= @extract_date
          AND (clock_stop_date IS NULL OR clock_stop_date > @extract_date))                         AS rtt_waiting_list,
  (SELECT COUNT(*) FROM dw.fact_referral WHERE is_open = 1 AND days_waited >= 364)                 AS rtt_52wk_waiters,
  (SELECT COUNT(*) FROM dw.fact_admission)                                                          AS admissions,
  (SELECT CAST(SUM(CAST(readmitted_30d_flag AS INT)) AS DECIMAL(12,4)) / NULLIF(SUM(CAST(is_discharged AS INT)),0)
     FROM dw.fact_admission)                                                                        AS readmission_rate_30d;
