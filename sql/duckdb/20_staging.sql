-- =====================================================================
-- 20_staging.sql  :  Cleanse, type, de-duplicate and validate.
-- Rows failing a REJECT rule go to audit.dq_quarantine.
-- Rule catalogue: docs/business-rules.md  (rule ids PAT-xx, ED-xx, RTT-xx, ADM-xx)
-- =====================================================================

-- ---------------------------------------------------------------- PATIENTS
CREATE OR REPLACE TEMP TABLE _pat AS
SELECT DISTINCT                                           -- PAT-00 exact duplicate removal
    trim(local_patient_id)                  AS local_patient_id,
    regexp_replace(nhs_number, '\s', '', 'g') AS nhs_number,
    try_cast(date_of_birth AS DATE)         AS date_of_birth,
    trim(sex_code)                          AS sex_code,
    upper(trim(postcode))                   AS postcode,
    upper(trim(gp_practice_code))           AS gp_practice_code,
    try_cast(last_updated AS TIMESTAMP)     AS last_updated
FROM landing.pas_patients;

-- NHS number modulus 11 check
CREATE OR REPLACE TEMP TABLE _pat_tot AS
SELECT *,
    CASE WHEN regexp_full_match(coalesce(nhs_number, ''), '[0-9]{10}') THEN
          CAST(substr(nhs_number,1,1) AS INT)*10 + CAST(substr(nhs_number,2,1) AS INT)*9
        + CAST(substr(nhs_number,3,1) AS INT)*8  + CAST(substr(nhs_number,4,1) AS INT)*7
        + CAST(substr(nhs_number,5,1) AS INT)*6  + CAST(substr(nhs_number,6,1) AS INT)*5
        + CAST(substr(nhs_number,7,1) AS INT)*4  + CAST(substr(nhs_number,8,1) AS INT)*3
        + CAST(substr(nhs_number,9,1) AS INT)*2
    END AS _tot
FROM _pat;

CREATE OR REPLACE TEMP TABLE _pat_chk AS
SELECT * EXCLUDE (_tot),
    coalesce(
        (11 - (_tot % 11)) <> 10
        AND (CASE WHEN 11 - (_tot % 11) = 11 THEN 0 ELSE 11 - (_tot % 11) END) = CAST(substr(nhs_number,10,1) AS INT),
        FALSE) AS nhs_valid
FROM _pat_tot;

INSERT INTO audit.dq_quarantine
SELECT '{{BATCH_ID}}', 'pas_patients', local_patient_id,
       CASE WHEN local_patient_id IS NULL OR local_patient_id = '' THEN 'PAT-02' ELSE 'PAT-01' END,
       CASE WHEN local_patient_id IS NULL OR local_patient_id = '' THEN 'Missing local patient id' ELSE 'NHS number fails modulus 11 check' END,
       concat_ws('|', local_patient_id, nhs_number, date_of_birth, sex_code, postcode, gp_practice_code, last_updated)
FROM _pat_chk
WHERE NOT nhs_valid OR local_patient_id IS NULL OR local_patient_id = '';

CREATE OR REPLACE TABLE staging.patients AS
SELECT * EXCLUDE (nhs_valid) FROM _pat_chk
WHERE nhs_valid AND local_patient_id IS NOT NULL AND local_patient_id <> '';

-- ---------------------------------------------------------------- SITES / SPECIALTIES
CREATE OR REPLACE TABLE staging.sites AS
SELECT DISTINCT upper(trim(site_code)) AS site_code, trim(site_name) AS site_name,
       trim(locality) AS locality, CAST(has_ed AS INT) AS has_ed
FROM landing.ref_sites;

CREATE OR REPLACE TABLE staging.specialties AS
SELECT DISTINCT trim(specialty_code) AS specialty_code, trim(specialty_name) AS specialty_name,
       trim(division) AS division
FROM landing.ref_specialties;

-- ---------------------------------------------------------------- ED ATTENDANCES
CREATE OR REPLACE TEMP TABLE _ed AS
SELECT {{ED_DISTINCT}}                                    -- ED-00 exact duplicate removal
    trim(attendance_id)                                   AS attendance_id,
    trim(local_patient_id)                                AS local_patient_id,
    upper(trim(site_code))                                AS site_code,      -- ED-W1 cleanse site code
    try_strptime(arrival_datetime,   '%Y-%m-%d %H:%M:%S') AS arrival_datetime,
    try_strptime(departure_datetime, '%Y-%m-%d %H:%M:%S') AS departure_datetime,
    trim(arrival_mode)                                    AS arrival_mode,
    try_cast(acuity AS INT)                               AS acuity,
    upper(trim(disposal_code))                            AS disposal_code
FROM landing.eds_attendances;

CREATE OR REPLACE TEMP TABLE _ed_chk AS
SELECT *,
    CASE
        WHEN arrival_datetime IS NULL                         THEN 'ED-04'
        WHEN departure_datetime IS NULL                       THEN 'ED-01'
        WHEN departure_datetime < arrival_datetime            THEN 'ED-02'
        WHEN arrival_datetime > TIMESTAMP '{{EXTRACT_CUTOFF}}' THEN 'ED-03'
        WHEN count(*) OVER (PARTITION BY attendance_id) > 1   THEN 'ED-05'
    END AS reject_rule
FROM _ed;

INSERT INTO audit.dq_quarantine
SELECT '{{BATCH_ID}}', 'eds_attendances', attendance_id, reject_rule,
       CASE reject_rule
            WHEN 'ED-01' THEN 'Departure date/time missing'
            WHEN 'ED-02' THEN 'Departure before arrival'
            WHEN 'ED-03' THEN 'Arrival after extract cut-off (future dated)'
            WHEN 'ED-04' THEN 'Arrival date/time missing or invalid'
            WHEN 'ED-05' THEN 'Conflicting records for the same attendance id' END,
       concat_ws('|', attendance_id, local_patient_id, site_code, arrival_datetime, departure_datetime, arrival_mode, acuity, disposal_code)
FROM _ed_chk WHERE reject_rule IS NOT NULL;

CREATE OR REPLACE TABLE staging.ed_attendances AS
SELECT * EXCLUDE (reject_rule),
       date_diff('minute', arrival_datetime, departure_datetime) AS minutes_in_dept
FROM _ed_chk WHERE reject_rule IS NULL;

-- ---------------------------------------------------------------- REFERRALS (RTT)
CREATE OR REPLACE TEMP TABLE _ref AS
SELECT DISTINCT
    trim(referral_id)                          AS referral_id,
    trim(local_patient_id)                     AS local_patient_id,
    trim(specialty_code)                       AS specialty_code,
    try_cast(referral_received_date AS DATE)   AS referral_date,
    try_cast(nullif(clock_stop_date, '') AS DATE) AS clock_stop_date,
    trim(priority)                             AS priority
FROM landing.pas_referrals;

CREATE OR REPLACE TEMP TABLE _ref_chk AS
SELECT *,
    CASE
        WHEN referral_date IS NULL                         THEN 'RTT-03'
        WHEN referral_date > DATE '{{EXTRACT_DATE}}'       THEN 'RTT-02'
        WHEN clock_stop_date < referral_date               THEN 'RTT-01'
        WHEN count(*) OVER (PARTITION BY referral_id) > 1  THEN 'RTT-04'
    END AS reject_rule
FROM _ref;

INSERT INTO audit.dq_quarantine
SELECT '{{BATCH_ID}}', 'pas_referrals', referral_id, reject_rule,
       CASE reject_rule
            WHEN 'RTT-01' THEN 'Clock stop before referral received'
            WHEN 'RTT-02' THEN 'Referral received after extract date (future dated)'
            WHEN 'RTT-03' THEN 'Referral received date missing or invalid'
            WHEN 'RTT-04' THEN 'Conflicting records for the same referral id' END,
       concat_ws('|', referral_id, local_patient_id, specialty_code, referral_date, clock_stop_date, priority)
FROM _ref_chk WHERE reject_rule IS NOT NULL;

CREATE OR REPLACE TABLE staging.referrals AS
SELECT * EXCLUDE (reject_rule) FROM _ref_chk WHERE reject_rule IS NULL;

-- ---------------------------------------------------------------- ADMISSIONS
CREATE OR REPLACE TEMP TABLE _adm AS
SELECT DISTINCT
    trim(spell_id)                                         AS spell_id,
    trim(local_patient_id)                                 AS local_patient_id,
    upper(trim(site_code))                                 AS site_code,
    trim(specialty_code)                                   AS specialty_code,
    try_strptime(admission_datetime, '%Y-%m-%d %H:%M:%S')  AS admission_datetime,
    try_strptime(nullif(discharge_datetime, ''), '%Y-%m-%d %H:%M:%S') AS discharge_datetime,
    trim(admission_method_code)                            AS admission_method_code
FROM landing.pas_admissions;

CREATE OR REPLACE TEMP TABLE _adm_chk AS
SELECT *,
    CASE
        WHEN admission_datetime IS NULL                              THEN 'ADM-04'
        WHEN discharge_datetime < admission_datetime                 THEN 'ADM-01'
        WHEN admission_method_code NOT IN ({{ELECTIVE_LIST}}, {{EMERGENCY_LIST}}) THEN 'ADM-02'
        WHEN admission_datetime > TIMESTAMP '{{EXTRACT_CUTOFF}}'      THEN 'ADM-03'
        WHEN count(*) OVER (PARTITION BY spell_id) > 1               THEN 'ADM-05'
    END AS reject_rule
FROM _adm;

INSERT INTO audit.dq_quarantine
SELECT '{{BATCH_ID}}', 'pas_admissions', spell_id, reject_rule,
       CASE reject_rule
            WHEN 'ADM-01' THEN 'Discharge before admission'
            WHEN 'ADM-02' THEN 'Invalid admission method code'
            WHEN 'ADM-03' THEN 'Admission after extract cut-off (future dated)'
            WHEN 'ADM-04' THEN 'Admission date/time missing or invalid'
            WHEN 'ADM-05' THEN 'Conflicting records for the same spell id' END,
       concat_ws('|', spell_id, local_patient_id, site_code, specialty_code, admission_datetime, discharge_datetime, admission_method_code)
FROM _adm_chk WHERE reject_rule IS NOT NULL;

CREATE OR REPLACE TABLE staging.admissions AS
SELECT * EXCLUDE (reject_rule),
       CASE WHEN admission_method_code IN ({{ELECTIVE_LIST}}) THEN 'Elective' ELSE 'Emergency' END AS admission_type
FROM _adm_chk WHERE reject_rule IS NULL;
