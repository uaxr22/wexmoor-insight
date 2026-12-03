"""Transformation / business rule tests (Staging -> Warehouse)."""
import pytest

from framework import checks


@pytest.mark.tc("TC-TRN-001", "TC-TRN-002", "TC-TRN-003")
@pytest.mark.regression
def test_ed_time_in_department_flags_and_240_minute_boundary(con):
    assert checks.check_ed_flags(con) == []


@pytest.mark.tc("TC-TRN-001", "TC-TRN-002", "TC-TRN-003")
@pytest.mark.regression
def test_ed_aggregates_match_oracle(con, oracle):
    assert checks.check_ed_vs_oracle(con, oracle) == []


@pytest.mark.tc("TC-TRN-004")
@pytest.mark.regression
def test_rtt_days_waited_and_open_status(con, oracle):
    assert checks.check_rtt_vs_oracle(con, oracle) == []


@pytest.mark.tc("TC-TRN-005", "TC-TRN-006")
@pytest.mark.regression
def test_admission_type_and_length_of_stay(con, oracle):
    assert checks.check_admissions_vs_oracle(con, oracle) == []


@pytest.mark.tc("TC-TRN-007")
@pytest.mark.regression
def test_30_day_readmission_flag_row_level(con, oracle):
    assert checks.check_readmission_row_level(con, oracle) == []


@pytest.mark.tc("TC-TRN-008")
@pytest.mark.regression
def test_financial_year_and_quarter(con):
    assert checks.check_financial_year(con) == []
