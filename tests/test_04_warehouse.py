"""Data warehouse structure, integrity and data quality."""
import pytest

from framework import checks


@pytest.mark.tc("TC-DW-001")
@pytest.mark.regression
def test_surrogate_keys_unique_and_unknown_members_present(con):
    assert checks.check_surrogate_keys(con) == []


@pytest.mark.tc("TC-DW-002")
@pytest.mark.smoke
@pytest.mark.regression
def test_referential_integrity(con):
    assert checks.check_referential_integrity(con) == []


@pytest.mark.tc("TC-DW-003", "TC-DW-004")
@pytest.mark.regression
def test_scd2_patient_history(con):
    assert checks.check_scd2(con) == []


@pytest.mark.tc("TC-DW-005")
@pytest.mark.regression
def test_facts_point_to_version_valid_at_event_date(con):
    assert checks.check_fact_scd_alignment(con) == []


@pytest.mark.tc("TC-DW-005")
def test_scd2_point_in_time_example(con):
    """A patient who changed GP practice: activity before the change keeps the OLD practice."""
    row = con.execute("""
        SELECT p1.local_patient_id, p1.gp_practice_code, p2.gp_practice_code, p2.valid_from
        FROM dw.dim_patient p1 JOIN dw.dim_patient p2
          ON p1.local_patient_id = p2.local_patient_id AND p1.version_no = 1 AND p2.version_no = 2
        WHERE p1.gp_practice_code <> p2.gp_practice_code
          AND EXISTS (SELECT 1 FROM dw.fact_admission f WHERE f.patient_key = p1.patient_key)
          AND EXISTS (SELECT 1 FROM dw.fact_admission f WHERE f.patient_key = p2.patient_key)
        ORDER BY p1.local_patient_id LIMIT 1""").fetchone()
    assert row, "no SCD2 change found in test data"
    pid, old_gp, new_gp, changed = row
    before = con.execute("""SELECT DISTINCT p.gp_practice_code FROM dw.fact_admission f JOIN dw.dim_patient p USING (patient_key)
                            WHERE p.local_patient_id = ? AND CAST(f.admission_datetime AS DATE) < ?""", [pid, changed]).fetchall()
    after = con.execute("""SELECT DISTINCT p.gp_practice_code FROM dw.fact_admission f JOIN dw.dim_patient p USING (patient_key)
                           WHERE p.local_patient_id = ? AND CAST(f.admission_datetime AS DATE) >= ?""", [pid, changed]).fetchall()
    assert before and after, "chosen patient must have activity either side of the change"
    assert all(r[0] == old_gp for r in before)
    assert all(r[0] == new_gp for r in after)


@pytest.mark.tc("TC-DW-006")
@pytest.mark.regression
def test_date_dimension_contiguous_and_covers_facts(con):
    assert checks.check_date_dimension(con) == []


@pytest.mark.tc("TC-DQ-001", "TC-DQ-002")
@pytest.mark.smoke
@pytest.mark.regression
def test_business_rules_hold_in_warehouse(con):
    assert checks.check_business_rules(con) == []


@pytest.mark.tc("TC-DQ-003")
@pytest.mark.regression
def test_mandatory_columns_populated(con):
    assert checks.check_mandatory_columns(con) == []


@pytest.mark.tc("TC-DQ-004")
@pytest.mark.regression
def test_dq_summary_matches_quarantine(con):
    assert checks.check_dq_summary_matches_quarantine(con) == []
