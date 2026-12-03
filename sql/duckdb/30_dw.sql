-- =====================================================================
-- 30_dw.sql  :  Star schema (Kimball). Surrogate keys, -1 = Unknown member.
-- =====================================================================

-- ---------------------------------------------------------------- dim_date
CREATE OR REPLACE TABLE dw.dim_date AS
WITH d AS (SELECT CAST(range AS DATE) AS dt FROM range(DATE '2023-01-01', DATE '2027-04-01', INTERVAL 1 DAY))
SELECT
    CAST(strftime(dt, '%Y%m%d') AS INT)                AS date_key,
    dt                                                 AS date,
    year(dt)                                           AS calendar_year,
    month(dt)                                          AS month_num,
    strftime(dt, '%b')                                 AS month_name,
    strftime(dt, '%b %Y')                              AS month_year,
    year(dt) * 100 + month(dt)                         AS month_key,
    CAST(date_trunc('month', dt) AS DATE)              AS month_start,
    CASE WHEN month(dt) >= 4 THEN year(dt) ELSE year(dt) - 1 END
        || '/' || lpad(CAST((CASE WHEN month(dt) >= 4 THEN year(dt) + 1 ELSE year(dt) END) % 100 AS VARCHAR), 2, '0')
                                                       AS financial_year,
    'Q' || CAST(((month(dt) + 8) % 12) // 3 + 1 AS VARCHAR) AS financial_quarter,
    strftime(dt, '%A')                                 AS day_name,
    CASE WHEN dayofweek(dt) IN (0, 6) THEN 1 ELSE 0 END AS is_weekend
FROM d;

-- ---------------------------------------------------------------- dim_site
CREATE OR REPLACE TABLE dw.dim_site AS
SELECT -1 AS site_key, 'UNK' AS site_code, 'Unknown' AS site_name, 'Unknown' AS locality, 0 AS has_ed
UNION ALL
SELECT CAST(row_number() OVER (ORDER BY site_code) AS INT), site_code, site_name, locality, has_ed
FROM staging.sites;

-- ---------------------------------------------------------------- dim_specialty
CREATE OR REPLACE TABLE dw.dim_specialty AS
SELECT -1 AS specialty_key, 'UNK' AS specialty_code, 'Unknown' AS specialty_name, 'Unknown' AS division
UNION ALL
SELECT CAST(row_number() OVER (ORDER BY specialty_code) AS INT), specialty_code, specialty_name, division
FROM staging.specialties;

-- ---------------------------------------------------------------- dim_patient (SCD Type 2, pseudonymised)
-- NHS number, DOB and full postcode are NOT carried into the warehouse (IG / data minimisation)
CREATE OR REPLACE TABLE dw.dim_patient AS
WITH v AS (
    SELECT *,
        row_number() OVER (PARTITION BY local_patient_id ORDER BY last_updated) AS version_no,
        lead(CAST(last_updated AS DATE)) OVER (PARTITION BY local_patient_id ORDER BY last_updated) AS next_from
    FROM staging.patients
)
SELECT -1 AS patient_key, 'UNKNOWN' AS patient_pseudo_id, 'Unknown' AS sex, 'Unknown' AS age_band,
       'UNK' AS gp_practice_code, 'UNK' AS postcode_district,
       DATE '1900-01-01' AS valid_from, DATE '9999-12-31' AS valid_to, 1 AS is_current, 0 AS version_no,
       NULL AS local_patient_id
UNION ALL
SELECT
    CAST(row_number() OVER (ORDER BY local_patient_id, version_no) AS INT) AS patient_key,
    substr(md5('wexmoor-salt-' || local_patient_id), 1, 16)                 AS patient_pseudo_id,
    CASE sex_code WHEN '1' THEN 'Male' WHEN '2' THEN 'Female' ELSE 'Not known' END AS sex,
    CASE
        WHEN date_of_birth IS NULL THEN 'Unknown'                           -- PAT-W1 (warning)
        WHEN date_diff('year', date_of_birth, DATE '{{EXTRACT_DATE}}') < 18 THEN '0-17'
        WHEN date_diff('year', date_of_birth, DATE '{{EXTRACT_DATE}}') < 40 THEN '18-39'
        WHEN date_diff('year', date_of_birth, DATE '{{EXTRACT_DATE}}') < 65 THEN '40-64'
        WHEN date_diff('year', date_of_birth, DATE '{{EXTRACT_DATE}}') < 80 THEN '65-79'
        ELSE '80+' END                                                      AS age_band,
    gp_practice_code,
    split_part(postcode, ' ', 1)                                            AS postcode_district,
    CASE WHEN version_no = 1 THEN DATE '1900-01-01' ELSE CAST(last_updated AS DATE) END AS valid_from,
    CASE WHEN next_from IS NULL THEN DATE '9999-12-31' ELSE CAST(next_from - INTERVAL {{SCD_GAP_DAYS}} DAY AS DATE) END AS valid_to,
    CASE WHEN next_from IS NULL THEN 1 ELSE 0 END                           AS is_current,
    version_no,
    local_patient_id
FROM v;

-- ---------------------------------------------------------------- fact_ed_attendance
CREATE OR REPLACE TABLE dw.fact_ed_attendance AS
SELECT
    CAST(row_number() OVER (ORDER BY e.attendance_id) AS INT)           AS ed_attendance_key,
    e.attendance_id,
    coalesce(p.patient_key, -1)                                         AS patient_key,
    coalesce(s.site_key, -1)                                            AS site_key,
    CAST(strftime(e.arrival_datetime, '%Y%m%d') AS INT)                 AS arrival_date_key,
    e.arrival_datetime,
    e.departure_datetime,
    e.minutes_in_dept,
    CASE WHEN e.minutes_in_dept {{ED_4HR_OP}} {{ED_4HR}} THEN 1 ELSE 0 END AS within_4hr_flag,
    CASE WHEN e.minutes_in_dept > {{ED_12HR}} THEN 1 ELSE 0 END         AS over_12hr_flag,
    CASE WHEN e.disposal_code = 'ADM' THEN 1 ELSE 0 END                 AS admitted_flag,
    e.arrival_mode,
    e.acuity,
    e.disposal_code
FROM staging.ed_attendances e
LEFT JOIN dw.dim_site s ON s.site_code = e.site_code AND s.site_key <> -1
LEFT JOIN dw.dim_patient p
       ON p.local_patient_id = e.local_patient_id
      AND CAST(e.arrival_datetime AS DATE) BETWEEN p.valid_from AND p.valid_to;

-- ---------------------------------------------------------------- fact_referral (accumulating snapshot)
CREATE OR REPLACE TABLE dw.fact_referral AS
SELECT
    CAST(row_number() OVER (ORDER BY r.referral_id) AS INT)          AS referral_key,
    r.referral_id,
    coalesce(p.patient_key, -1)                                      AS patient_key,
    coalesce(sp.specialty_key, -1)                                   AS specialty_key,
    CAST(strftime(r.referral_date, '%Y%m%d') AS INT)                 AS referral_date_key,
    CASE WHEN r.clock_stop_date IS NOT NULL
         THEN CAST(strftime(r.clock_stop_date, '%Y%m%d') AS INT) END AS clock_stop_date_key,
    r.referral_date,
    r.clock_stop_date,
    r.priority,
    CASE WHEN r.clock_stop_date IS NULL THEN 1 ELSE 0 END            AS is_open,
    date_diff('day', r.referral_date, coalesce(r.clock_stop_date, DATE '{{EXTRACT_DATE}}')) AS days_waited
FROM staging.referrals r
LEFT JOIN dw.dim_specialty sp ON sp.specialty_code = r.specialty_code AND sp.specialty_key <> -1
LEFT JOIN dw.dim_patient p
       ON p.local_patient_id = r.local_patient_id
      AND r.referral_date BETWEEN p.valid_from AND p.valid_to;

-- ---------------------------------------------------------------- fact_admission
CREATE OR REPLACE TABLE dw.fact_admission AS
WITH a AS (
    SELECT a.*,
        EXISTS (
            SELECT 1 FROM staging.admissions r
            WHERE r.local_patient_id = a.local_patient_id
              AND r.spell_id <> a.spell_id
              AND r.admission_type = 'Emergency'
              AND a.discharge_datetime IS NOT NULL
              AND r.admission_datetime > a.discharge_datetime
              AND CAST(r.admission_datetime AS DATE) <= CAST(a.discharge_datetime AS DATE) + INTERVAL {{READMIT_DAYS}} DAY
        ) AS readmitted
    FROM staging.admissions a
)
SELECT
    CAST(row_number() OVER (ORDER BY a.spell_id) AS INT)                     AS admission_key,
    a.spell_id,
    coalesce(p.patient_key, -1)                                              AS patient_key,
    coalesce(s.site_key, -1)                                                 AS site_key,
    coalesce(sp.specialty_key, -1)                                           AS specialty_key,
    CAST(strftime(a.admission_datetime, '%Y%m%d') AS INT)                    AS admission_date_key,
    CASE WHEN a.discharge_datetime IS NOT NULL
         THEN CAST(strftime(a.discharge_datetime, '%Y%m%d') AS INT) END      AS discharge_date_key,
    a.admission_datetime,
    a.discharge_datetime,
    a.admission_method_code,
    a.admission_type,
    CASE WHEN a.discharge_datetime IS NULL THEN 0 ELSE 1 END                 AS is_discharged,
    CASE WHEN a.discharge_datetime IS NOT NULL
         THEN date_diff('day', CAST(a.admission_datetime AS DATE), CAST(a.discharge_datetime AS DATE)) END AS los_days,
    CASE WHEN a.readmitted THEN 1 ELSE 0 END                                 AS readmitted_30d_flag
FROM a
LEFT JOIN dw.dim_site s       ON s.site_code = a.site_code AND s.site_key <> -1
LEFT JOIN dw.dim_specialty sp ON sp.specialty_code = a.specialty_code AND sp.specialty_key <> -1
LEFT JOIN dw.dim_patient p
       ON p.local_patient_id = a.local_patient_id
      AND CAST(a.admission_datetime AS DATE) BETWEEN p.valid_from AND p.valid_to;

-- ---------------------------------------------------------------- security (RLS) mapping
CREATE OR REPLACE TABLE dw.sec_user_site AS
SELECT DISTINCT lower(trim(user_email)) AS user_email, upper(trim(site_code)) AS site_code
FROM landing.ref_user_access;
