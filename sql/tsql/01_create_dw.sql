/* =====================================================================
   Wexmoor Insight Portal - SQL Server / Azure SQL target DDL
   Mirrors the DuckDB warehouse used in local dev & CI (sql/duckdb).
   Fictitious organisation - Wexmoor Health NHS Trust.
   ===================================================================== */
IF SCHEMA_ID('landing') IS NULL EXEC('CREATE SCHEMA landing');
IF SCHEMA_ID('staging') IS NULL EXEC('CREATE SCHEMA staging');
IF SCHEMA_ID('dw')      IS NULL EXEC('CREATE SCHEMA dw');
IF SCHEMA_ID('audit')   IS NULL EXEC('CREATE SCHEMA audit');
GO

CREATE TABLE dw.dim_date (
    date_key          INT          NOT NULL CONSTRAINT pk_dim_date PRIMARY KEY,
    [date]            DATE         NOT NULL UNIQUE,
    calendar_year     SMALLINT     NOT NULL,
    month_num         TINYINT      NOT NULL,
    month_name        CHAR(3)      NOT NULL,
    month_year        VARCHAR(8)   NOT NULL,
    month_key         INT          NOT NULL,
    month_start       DATE         NOT NULL,
    financial_year    CHAR(7)      NOT NULL,
    financial_quarter CHAR(2)      NOT NULL,
    day_name          VARCHAR(9)   NOT NULL,
    is_weekend        BIT          NOT NULL
);

CREATE TABLE dw.dim_site (
    site_key   INT          NOT NULL CONSTRAINT pk_dim_site PRIMARY KEY,
    site_code  VARCHAR(5)   NOT NULL UNIQUE,
    site_name  VARCHAR(100) NOT NULL,
    locality   VARCHAR(50)  NOT NULL,
    has_ed     BIT          NOT NULL
);

CREATE TABLE dw.dim_specialty (
    specialty_key  INT          NOT NULL CONSTRAINT pk_dim_specialty PRIMARY KEY,
    specialty_code VARCHAR(5)   NOT NULL UNIQUE,
    specialty_name VARCHAR(100) NOT NULL,
    division       VARCHAR(50)  NOT NULL
);

/* SCD Type 2. No NHS number / DOB / full postcode held (data minimisation). */
CREATE TABLE dw.dim_patient (
    patient_key        INT          NOT NULL CONSTRAINT pk_dim_patient PRIMARY KEY,
    patient_pseudo_id  CHAR(16)     NOT NULL,
    sex                VARCHAR(10)  NOT NULL,
    age_band           VARCHAR(10)  NOT NULL,
    gp_practice_code   VARCHAR(10)  NOT NULL,
    postcode_district  VARCHAR(5)   NOT NULL,
    valid_from         DATE         NOT NULL,
    valid_to           DATE         NOT NULL,
    is_current         BIT          NOT NULL,
    version_no         INT          NOT NULL,
    local_patient_id   VARCHAR(10)  NULL,  -- restricted: not exported to Power BI
    CONSTRAINT ck_dim_patient_validity CHECK (valid_to >= valid_from)
);
CREATE UNIQUE INDEX ux_dim_patient_current ON dw.dim_patient(local_patient_id) WHERE is_current = 1 AND local_patient_id IS NOT NULL;

CREATE TABLE dw.fact_ed_attendance (
    ed_attendance_key  INT          NOT NULL CONSTRAINT pk_fact_ed PRIMARY KEY,
    attendance_id      VARCHAR(12)  NOT NULL UNIQUE,
    patient_key        INT          NOT NULL REFERENCES dw.dim_patient(patient_key),
    site_key           INT          NOT NULL REFERENCES dw.dim_site(site_key),
    arrival_date_key   INT          NOT NULL REFERENCES dw.dim_date(date_key),
    arrival_datetime   DATETIME2(0) NOT NULL,
    departure_datetime DATETIME2(0) NOT NULL,
    minutes_in_dept    INT          NOT NULL CHECK (minutes_in_dept >= 0),
    within_4hr_flag    BIT          NOT NULL,
    over_12hr_flag     BIT          NOT NULL,
    admitted_flag      BIT          NOT NULL,
    arrival_mode       VARCHAR(20)  NOT NULL,
    acuity             TINYINT      NULL,
    disposal_code      VARCHAR(5)   NOT NULL
);

CREATE TABLE dw.fact_referral (
    referral_key        INT         NOT NULL CONSTRAINT pk_fact_referral PRIMARY KEY,
    referral_id         VARCHAR(12) NOT NULL UNIQUE,
    patient_key         INT         NOT NULL REFERENCES dw.dim_patient(patient_key),
    specialty_key       INT         NOT NULL REFERENCES dw.dim_specialty(specialty_key),
    referral_date_key   INT         NOT NULL REFERENCES dw.dim_date(date_key),
    clock_stop_date_key INT         NULL     REFERENCES dw.dim_date(date_key),
    referral_date       DATE        NOT NULL,
    clock_stop_date     DATE        NULL,
    priority            VARCHAR(10) NOT NULL,
    is_open             BIT         NOT NULL,
    days_waited         INT         NOT NULL CHECK (days_waited >= 0)
);

CREATE TABLE dw.fact_admission (
    admission_key         INT          NOT NULL CONSTRAINT pk_fact_admission PRIMARY KEY,
    spell_id              VARCHAR(12)  NOT NULL UNIQUE,
    patient_key           INT          NOT NULL REFERENCES dw.dim_patient(patient_key),
    site_key              INT          NOT NULL REFERENCES dw.dim_site(site_key),
    specialty_key         INT          NOT NULL REFERENCES dw.dim_specialty(specialty_key),
    admission_date_key    INT          NOT NULL REFERENCES dw.dim_date(date_key),
    discharge_date_key    INT          NULL     REFERENCES dw.dim_date(date_key),
    admission_datetime    DATETIME2(0) NOT NULL,
    discharge_datetime    DATETIME2(0) NULL,
    admission_method_code CHAR(2)      NOT NULL,
    admission_type        VARCHAR(10)  NOT NULL CHECK (admission_type IN ('Elective','Emergency')),
    is_discharged         BIT          NOT NULL,
    los_days              INT          NULL CHECK (los_days >= 0),
    readmitted_30d_flag   BIT          NOT NULL
);

CREATE TABLE dw.sec_user_site (
    user_email VARCHAR(200) NOT NULL,
    site_code  VARCHAR(5)   NOT NULL,
    CONSTRAINT pk_sec_user_site PRIMARY KEY (user_email, site_code)
);

CREATE TABLE audit.dq_quarantine (
    batch_id VARCHAR(20), source_table VARCHAR(50), source_key VARCHAR(20),
    rule_id VARCHAR(10), rule_description VARCHAR(200), raw_record NVARCHAR(MAX),
    quarantined_utc DATETIME2(0) DEFAULT SYSUTCDATETIME()
);

CREATE TABLE audit.etl_control (
    batch_id VARCHAR(20), run_utc DATETIME2(0), extract_date DATE, source_table VARCHAR(50), target_table VARCHAR(50),
    source_rows BIGINT, duplicates_removed BIGINT, rejected_rows BIGINT, loaded_rows BIGINT,
    status VARCHAR(12)
);

CREATE TABLE audit.dq_rule_summary (
    batch_id VARCHAR(20), rule_id VARCHAR(10), source_table VARCHAR(50),
    rule_description VARCHAR(200), action VARCHAR(30), affected_rows BIGINT
);
GO
