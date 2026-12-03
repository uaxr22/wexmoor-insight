-- =====================================================================
-- 40_audit.sql  :  ETL control (row-count reconciliation) & DQ rule summary
-- Reconciliation identity per source:  source = duplicates + rejected + loaded
-- =====================================================================
CREATE TABLE IF NOT EXISTS audit.etl_control (
    batch_id VARCHAR, run_utc TIMESTAMP, extract_date DATE, source_table VARCHAR, target_table VARCHAR,
    source_rows BIGINT, duplicates_removed BIGINT, rejected_rows BIGINT, loaded_rows BIGINT, status VARCHAR
);
DELETE FROM audit.etl_control WHERE batch_id = '{{BATCH_ID}}';

INSERT INTO audit.etl_control
WITH src AS (
    SELECT 'pas_patients' AS source_table, 'dw.dim_patient' AS target_table,
           (SELECT count(*) FROM landing.pas_patients) AS source_rows,
           (SELECT count(*) FROM (SELECT DISTINCT * FROM landing.pas_patients)) AS distinct_rows,
           (SELECT count(*) FROM dw.dim_patient WHERE patient_key <> -1) AS loaded_rows
    UNION ALL
    SELECT 'eds_attendances', 'dw.fact_ed_attendance',
           (SELECT count(*) FROM landing.eds_attendances),
           (SELECT count(*) FROM (SELECT DISTINCT * FROM landing.eds_attendances)),
           (SELECT count(*) FROM dw.fact_ed_attendance)
    UNION ALL
    SELECT 'pas_referrals', 'dw.fact_referral',
           (SELECT count(*) FROM landing.pas_referrals),
           (SELECT count(*) FROM (SELECT DISTINCT * FROM landing.pas_referrals)),
           (SELECT count(*) FROM dw.fact_referral)
    UNION ALL
    SELECT 'pas_admissions', 'dw.fact_admission',
           (SELECT count(*) FROM landing.pas_admissions),
           (SELECT count(*) FROM (SELECT DISTINCT * FROM landing.pas_admissions)),
           (SELECT count(*) FROM dw.fact_admission)
), rej AS (
    SELECT source_table, count(*) AS rejected_rows
    FROM audit.dq_quarantine WHERE batch_id = '{{BATCH_ID}}' GROUP BY source_table
)
SELECT '{{BATCH_ID}}', TIMESTAMP '{{RUN_UTC}}', DATE '{{EXTRACT_DATE}}', src.source_table, src.target_table,
       src.source_rows,
       src.source_rows - src.distinct_rows,
       coalesce(rej.rejected_rows, 0),
       src.loaded_rows,
       CASE WHEN src.source_rows = (src.source_rows - src.distinct_rows) + coalesce(rej.rejected_rows, 0) + src.loaded_rows
            THEN 'RECONCILED' ELSE 'MISMATCH' END
FROM src LEFT JOIN rej USING (source_table);

CREATE OR REPLACE TABLE audit.dq_rule_summary AS
SELECT '{{BATCH_ID}}' AS batch_id, rule_id, source_table, rule_description, 'Reject (quarantine)' AS action, count(*) AS affected_rows
FROM audit.dq_quarantine WHERE batch_id = '{{BATCH_ID}}'
GROUP BY ALL
UNION ALL SELECT '{{BATCH_ID}}', 'PAT-00', 'pas_patients',    'Exact duplicate record', 'Remove duplicate', duplicates_removed FROM audit.etl_control WHERE batch_id = '{{BATCH_ID}}' AND source_table = 'pas_patients'
UNION ALL SELECT '{{BATCH_ID}}', 'ED-00',  'eds_attendances', 'Exact duplicate record', 'Remove duplicate', duplicates_removed FROM audit.etl_control WHERE batch_id = '{{BATCH_ID}}' AND source_table = 'eds_attendances'
UNION ALL SELECT '{{BATCH_ID}}', 'RTT-00', 'pas_referrals',   'Exact duplicate record', 'Remove duplicate', duplicates_removed FROM audit.etl_control WHERE batch_id = '{{BATCH_ID}}' AND source_table = 'pas_referrals'
UNION ALL SELECT '{{BATCH_ID}}', 'ADM-00', 'pas_admissions',  'Exact duplicate record', 'Remove duplicate', duplicates_removed FROM audit.etl_control WHERE batch_id = '{{BATCH_ID}}' AND source_table = 'pas_admissions'
UNION ALL SELECT '{{BATCH_ID}}', 'PAT-W1', 'pas_patients', 'Date of birth missing - age band set to Unknown', 'Warn', count(*) FROM staging.patients WHERE date_of_birth IS NULL
UNION ALL SELECT '{{BATCH_ID}}', 'ED-W1', 'eds_attendances', 'Site code had spaces/lower case - cleansed', 'Cleanse', count(*) FROM landing.eds_attendances WHERE site_code <> upper(trim(site_code))
UNION ALL SELECT '{{BATCH_ID}}', 'ED-W2', 'eds_attendances', 'Site code not in reference data - Unknown site', 'Default to Unknown', count(*) FROM dw.fact_ed_attendance WHERE site_key = -1
UNION ALL SELECT '{{BATCH_ID}}', 'ED-W3', 'eds_attendances', 'Patient not found on PAS - Unknown patient', 'Default to Unknown', count(*) FROM dw.fact_ed_attendance WHERE patient_key = -1
UNION ALL SELECT '{{BATCH_ID}}', 'RTT-W1', 'pas_referrals', 'Specialty code not in reference data - Unknown specialty', 'Default to Unknown', count(*) FROM dw.fact_referral WHERE specialty_key = -1
UNION ALL SELECT '{{BATCH_ID}}', 'RTT-W2', 'pas_referrals', 'Patient not found on PAS - Unknown patient', 'Default to Unknown', count(*) FROM dw.fact_referral WHERE patient_key = -1
UNION ALL SELECT '{{BATCH_ID}}', 'ADM-W1', 'pas_admissions', 'Patient not found on PAS - Unknown patient', 'Default to Unknown', count(*) FROM dw.fact_admission WHERE patient_key = -1;
