"""ETL: Landing -> Staging -> Warehouse reconciliation and DQ handling."""
import pytest

from framework import checks


@pytest.mark.tc("TC-ETL-001")
@pytest.mark.smoke
@pytest.mark.regression
def test_control_table_reconciles(con):
    assert checks.check_control_reconciled(con) == []


@pytest.mark.tc("TC-ETL-002")
@pytest.mark.regression
def test_control_counts_match_independent_oracle(con, oracle):
    assert checks.check_control_vs_oracle(con, oracle) == []


@pytest.mark.tc("TC-ETL-003")
@pytest.mark.regression
def test_reject_rules_quarantine_expected_rows(con, oracle):
    assert checks.check_quarantine_rules(con, oracle) == []


@pytest.mark.tc("TC-ETL-003")
def test_every_planted_defect_quarantined(con, manifest):
    assert checks.check_quarantine_vs_manifest(con, manifest) == []


@pytest.mark.tc("TC-ETL-004")
@pytest.mark.regression
def test_no_duplicate_business_keys(con):
    assert checks.check_no_duplicate_business_keys(con) == []


@pytest.mark.tc("TC-ETL-005", "TC-ETL-006")
@pytest.mark.regression
def test_cleansing_and_unknown_member_defaulting(con, oracle):
    assert checks.check_unknown_members(con, oracle) == []


@pytest.mark.tc("TC-ETL-008")
def test_quarantine_records_are_auditable(con):
    bad = con.execute("""SELECT count(*) FROM audit.dq_quarantine
                         WHERE rule_id IS NULL OR rule_description IS NULL OR raw_record IS NULL OR raw_record = ''
                            OR source_key IS NULL""").fetchone()[0]
    assert bad == 0
