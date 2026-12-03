"""Source extracts & landing (Source -> Landing)."""
import pandas as pd
import pytest

from framework import checks

EXPECTED_SCHEMAS = {
    "pas_patients": ["local_patient_id", "nhs_number", "date_of_birth", "sex_code", "postcode", "gp_practice_code", "last_updated"],
    "eds_attendances": ["attendance_id", "local_patient_id", "site_code", "arrival_datetime", "departure_datetime", "arrival_mode", "acuity", "disposal_code"],
    "pas_referrals": ["referral_id", "local_patient_id", "specialty_code", "referral_received_date", "clock_stop_date", "priority"],
    "pas_admissions": ["spell_id", "local_patient_id", "site_code", "specialty_code", "admission_datetime", "discharge_datetime", "admission_method_code"],
    "ref_sites": ["site_code", "site_name", "locality", "has_ed"],
    "ref_specialties": ["specialty_code", "specialty_name", "division"],
    "ref_user_access": ["user_email", "site_code"],
}


@pytest.mark.tc("TC-SRC-001")
@pytest.mark.smoke
@pytest.mark.regression
@pytest.mark.parametrize("table", sorted(EXPECTED_SCHEMAS))
def test_source_file_present_with_agreed_schema(env, table):
    f = env["source"] / f"{table}.csv"
    assert f.exists(), f"missing extract {f.name}"
    cols = list(pd.read_csv(f, nrows=0).columns)
    assert cols == EXPECTED_SCHEMAS[table], f"schema drift in {table}: {cols}"


@pytest.mark.tc("TC-SRC-002")
@pytest.mark.regression
def test_landing_row_counts_match_source_files(con, env):
    assert checks.check_landing_counts(con, env["source"]) == []


@pytest.mark.tc("TC-SRC-003")
def test_test_data_contains_planted_defects(manifest):
    """Test-data readiness: negative-path data exists, otherwise DQ tests would pass vacuously."""
    assert manifest["eds_attendances"]["departure_before_arrival"] > 0
    assert manifest["eds_attendances"]["boundary_240"] > 0 and manifest["eds_attendances"]["boundary_241"] > 0
    assert manifest["pas_patients"]["invalid_nhs_number_rows"] > 0
    assert manifest["pas_patients"]["scd_change_rows"] > 0
    assert manifest["pas_referrals"]["clock_stop_before_referral"] > 0
    assert manifest["pas_admissions"]["discharge_before_admission"] > 0
