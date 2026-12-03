-- =====================================================================
-- 10_landing.sql  :  Land raw source extracts as-is (all VARCHAR)
-- Landing = exact copy of the source file. No cleansing. Used for
-- source-to-landing row count reconciliation (test SRC-xx).
-- =====================================================================
CREATE SCHEMA IF NOT EXISTS landing;
CREATE SCHEMA IF NOT EXISTS staging;
CREATE SCHEMA IF NOT EXISTS dw;
CREATE SCHEMA IF NOT EXISTS audit;

CREATE OR REPLACE TABLE landing.pas_patients    AS SELECT * FROM read_csv('{{SOURCE_DIR}}/pas_patients.csv',    all_varchar = true, header = true);
CREATE OR REPLACE TABLE landing.eds_attendances AS SELECT * FROM read_csv('{{SOURCE_DIR}}/eds_attendances.csv', all_varchar = true, header = true);
CREATE OR REPLACE TABLE landing.pas_referrals   AS SELECT * FROM read_csv('{{SOURCE_DIR}}/pas_referrals.csv',   all_varchar = true, header = true);
CREATE OR REPLACE TABLE landing.pas_admissions  AS SELECT * FROM read_csv('{{SOURCE_DIR}}/pas_admissions.csv',  all_varchar = true, header = true);
CREATE OR REPLACE TABLE landing.ref_sites       AS SELECT * FROM read_csv('{{SOURCE_DIR}}/ref_sites.csv',       all_varchar = true, header = true);
CREATE OR REPLACE TABLE landing.ref_specialties AS SELECT * FROM read_csv('{{SOURCE_DIR}}/ref_specialties.csv', all_varchar = true, header = true);
CREATE OR REPLACE TABLE landing.ref_user_access AS SELECT * FROM read_csv('{{SOURCE_DIR}}/ref_user_access.csv', all_varchar = true, header = true);

CREATE TABLE IF NOT EXISTS audit.dq_quarantine (
    batch_id      VARCHAR,
    source_table  VARCHAR,
    source_key    VARCHAR,
    rule_id       VARCHAR,
    rule_description VARCHAR,
    raw_record    VARCHAR
);
DELETE FROM audit.dq_quarantine WHERE batch_id = '{{BATCH_ID}}';
