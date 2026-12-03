# Business and data quality rules (v1.0)

Data as at: **31/10/2026, 23:59:59** (extract cut-off). NHS financial year: April to March.

## KPI rules
| Rule | Definition |
|---|---|
| ED time in department | departure − arrival, in whole minutes |
| Within 4 hours | minutes ≤ 240 (**240 = within; 241 = breach**) |
| 12-hour wait | minutes > 720 |
| ED admitted | disposal_code = `ADM` |
| RTT open pathway at date D | referral_date ≤ D and (clock_stop is null or clock_stop > D) |
| RTT 18+ weeks | open at D and referral_date ≤ D − 126 days |
| RTT 52+ weeks | open at D and referral_date ≤ D − 364 days |
| Admission type | method 11, 12, 13 = Elective; 21–25, 28 = Emergency |
| LOS | discharge date − admission date (midnights) |
| 30-day readmission | discharged spell followed by an Emergency admission of the same patient, after the discharge time and within 30 days of the discharge date |

## DQ rules
| ID | Source | Rule | Action |
|---|---|---|---|
| PAT-00 / ED-00 / RTT-00 / ADM-00 | all | Exact duplicate record | Remove duplicate |
| PAT-01 | patients | NHS number fails modulus 11 | Reject |
| PAT-02 | patients | Missing local patient ID | Reject |
| PAT-W1 | patients | Missing DOB | Warn (age band Unknown) |
| ED-01 | ED | Departure missing | Reject |
| ED-02 | ED | Departure before arrival | Reject |
| ED-03 | ED | Arrival after cut-off | Reject |
| ED-04 | ED | Arrival missing or invalid | Reject |
| ED-05 | ED | Conflicting records for the same attendance ID | Reject (all versions) |
| ED-W1 | ED | Site code with spaces or lower case | Cleanse |
| ED-W2 | ED | Site not in reference data | Default to Unknown (-1) |
| ED-W3 | ED | Patient not on PAS (or quarantined) | Default to Unknown (-1) |
| RTT-01 | referrals | Clock stop before referral | Reject |
| RTT-02 | referrals | Referral after extract date | Reject |
| RTT-03 | referrals | Referral date missing or invalid | Reject |
| RTT-04 | referrals | Conflicting records for the same referral ID | Reject |
| RTT-W1 / RTT-W2 | referrals | Unknown specialty / patient | Default to Unknown (-1) |
| ADM-01 | admissions | Discharge before admission | Reject |
| ADM-02 | admissions | Invalid admission method | Reject |
| ADM-03 | admissions | Admission after cut-off | Reject |
| ADM-04 | admissions | Admission missing or invalid | Reject |
| ADM-05 | admissions | Conflicting records for the same spell ID | Reject |
| ADM-W1 | admissions | Unknown patient | Default to Unknown (-1) |

Rule precedence: when a row breaks several reject rules, it is recorded once, under the first rule it breaks in this order: ED-04, ED-01, ED-02, ED-03, ED-05; RTT-03, RTT-02, RTT-01, RTT-04; ADM-04, ADM-01, ADM-02, ADM-03, ADM-05.
