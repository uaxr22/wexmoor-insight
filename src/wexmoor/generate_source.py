"""Generate synthetic source-system extracts for the fictitious Wexmoor Health NHS Trust.

Source systems simulated
  * PAS  - Patient Administration System: patients, referrals (RTT), admissions
  * EDS  - Emergency Department System: ED attendances
  * REF  - Reference data: sites, specialties, report user access (RLS)

Deliberate data-quality defects are planted so the ETL quarantine rules and the
test suite can be proven. Every planted defect is recorded in
data/source/_defect_manifest.json.

NHS numbers use the 999 range reserved for testing; they are not real.
Run:  python -m wexmoor.generate_source
"""
from __future__ import annotations

import csv
import json
import random
from datetime import date, datetime, timedelta

from wexmoor import config as C

SEED = 20261031

SITES = [
    ("WX01", "Wexmoor General Hospital", "Wexmoor", 1),
    ("WX02", "Ashby Vale Hospital", "Ashby", 1),
    ("WX03", "Northfield Community Hospital", "Northfield", 0),
]
SPECIALTIES = [
    ("100", "General Surgery", "Surgery"),
    ("101", "Urology", "Surgery"),
    ("110", "Trauma and Orthopaedics", "Surgery"),
    ("120", "Ear Nose and Throat", "Surgery"),
    ("130", "Ophthalmology", "Surgery"),
    ("300", "General Internal Medicine", "Medicine"),
    ("301", "Gastroenterology", "Medicine"),
    ("320", "Cardiology", "Medicine"),
    ("330", "Dermatology", "Medicine"),
    ("340", "Respiratory Medicine", "Medicine"),
    ("400", "Neurology", "Medicine"),
    ("502", "Gynaecology", "Women and Children"),
]
GP_PRACTICES = [f"WXP{n:03d}" for n in range(1, 16)]
USER_ACCESS = [
    ("trust.exec@wexmoor.nhs.example", "WX01"),
    ("trust.exec@wexmoor.nhs.example", "WX02"),
    ("trust.exec@wexmoor.nhs.example", "WX03"),
    ("wexmoor.gm@wexmoor.nhs.example", "WX01"),
    ("ashby.gm@wexmoor.nhs.example", "WX02"),
    ("northfield.gm@wexmoor.nhs.example", "WX03"),
]


def nhs_check_digit(nine: str) -> int | None:
    total = sum(int(d) * w for d, w in zip(nine, range(10, 1, -1)))
    check = 11 - (total % 11)
    if check == 11:
        return 0
    if check == 10:
        return None
    return check


def make_nhs_number(rng: random.Random, used: set[str]) -> str:
    while True:
        nine = "999" + f"{rng.randint(0, 999999):06d}"
        cd = nhs_check_digit(nine)
        if cd is None:
            continue
        n = nine + str(cd)
        if n not in used:
            used.add(n)
            return n


def invalidate_nhs_number(n: str) -> str:
    nine = n[:9]
    good = int(n[9])
    for d in range(10):
        if d != good:
            return nine + str(d)
    raise AssertionError


def fmt_dt(d: datetime | None) -> str:
    return "" if d is None else d.strftime("%Y-%m-%d %H:%M:%S")


def fmt_d(d: date | None) -> str:
    return "" if d is None else d.isoformat()


_OUT = {"dir": C.SOURCE_DIR}


def write_csv(name: str, header: list[str], rows: list[list]) -> None:
    _OUT["dir"].mkdir(parents=True, exist_ok=True)
    with open(_OUT["dir"] / name, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


def daterange(start: date, end: date):
    d = start
    while d <= end:
        yield d
        d += timedelta(days=1)


def generate(out_dir=None) -> dict:
    from pathlib import Path
    _OUT["dir"] = Path(out_dir) if out_dir else C.SOURCE_DIR
    rng = random.Random(SEED)
    manifest: dict[str, dict[str, int]] = {}

    # ------------------------------------------------------------------ reference
    write_csv("ref_sites.csv", ["site_code", "site_name", "locality", "has_ed"], [list(s) for s in SITES])
    write_csv("ref_specialties.csv", ["specialty_code", "specialty_name", "division"], [list(s) for s in SPECIALTIES])
    write_csv("ref_user_access.csv", ["user_email", "site_code"], [list(u) for u in USER_ACCESS])

    # ------------------------------------------------------------------ patients
    used: set[str] = set()
    patients = []  # (local_id, nhs, dob, sex, postcode, gp, last_updated)
    for i in range(1, 6001):
        local_id = f"WX{i:07d}"
        dob = date(1930, 1, 1) + timedelta(days=rng.randint(0, 34000))
        if dob > date(2025, 6, 1):
            dob = date(2025, 6, 1) - timedelta(days=rng.randint(0, 3000))
        sex = rng.choices(["1", "2", "9"], weights=[48, 50, 2])[0]
        postcode = f"WX{rng.randint(1, 9)} {rng.randint(1, 9)}{rng.choice('ABDEFGHJLNPQRSTUWXYZ')}{rng.choice('ABDEFGHJLNPQRSTUWXYZ')}"
        gp = rng.choice(GP_PRACTICES)
        lu = datetime(2023, 1, 1) + timedelta(days=rng.randint(0, 700), hours=rng.randint(8, 17))
        patients.append([local_id, make_nhs_number(rng, used), fmt_d(dob), sex, postcode, gp, fmt_dt(lu)])

    patient_rows = [p[:] for p in patients]
    # SCD2 history: ~15% change GP practice / postcode during the period
    scd_changes = 0
    for p in rng.sample(patients, 900):
        new = p[:]
        new[5] = rng.choice([g for g in GP_PRACTICES if g != p[5]])
        new[4] = f"WX{rng.randint(1, 9)} {rng.randint(1, 9)}AB"
        new[6] = fmt_dt(datetime(2025, 1, 1) + timedelta(days=rng.randint(0, 600), hours=10))
        patient_rows.append(new)
        scd_changes += 1

    # Defects
    invalid_nhs_ids = rng.sample(range(len(patients)), 20)
    for idx in invalid_nhs_ids:
        patient_rows[idx][1] = invalidate_nhs_number(patient_rows[idx][1])
    invalid_nhs_local_ids = {patient_rows[i][0] for i in invalid_nhs_ids}
    # any later SCD row for those patients carries the same bad NHS number
    for r in patient_rows[len(patients):]:
        if r[0] in invalid_nhs_local_ids:
            r[1] = patient_rows[[p[0] for p in patients].index(r[0])][1]
    bad_nhs_rows = sum(1 for r in patient_rows if r[0] in invalid_nhs_local_ids)
    null_dob = 0
    for idx in rng.sample([i for i in range(len(patients)) if i not in invalid_nhs_ids], 10):
        patient_rows[idx][2] = ""
        null_dob += 1
    dup_src = rng.sample([r for r in patient_rows if r[0] not in invalid_nhs_local_ids], 15)
    patient_rows.extend([r[:] for r in dup_src])
    rng.shuffle(patient_rows)
    write_csv("pas_patients.csv",
              ["local_patient_id", "nhs_number", "date_of_birth", "sex_code", "postcode", "gp_practice_code", "last_updated"],
              patient_rows)
    manifest["pas_patients"] = {
        "source_rows": len(patient_rows), "distinct_patients": len(patients), "scd_change_rows": scd_changes,
        "invalid_nhs_number_rows": bad_nhs_rows, "invalid_nhs_number_patients": len(invalid_nhs_ids),
        "null_dob_rows": null_dob, "exact_duplicate_rows": 15,
    }
    valid_local_ids = [p[0] for p in patients]

    # ------------------------------------------------------------------ ED attendances
    ed_rows = []
    att_id = 5_000_000
    for d in daterange(C.PERIOD_START, C.EXTRACT_DATE):
        winter = d.month in (12, 1, 2)
        for site_code, *_rest, has_ed in SITES:
            if not has_ed:
                continue
            n = int(rng.gauss(60 if site_code == "WX01" else 35, 6) * (1.12 if winter else 1.0))
            for _ in range(max(n, 5)):
                att_id += 1
                arrival = datetime(d.year, d.month, d.day) + timedelta(minutes=rng.randint(0, 1439))
                acuity = rng.choices([1, 2, 3, 4, 5], weights=[3, 17, 40, 30, 10])[0]
                mu = 5.02 + (0.15 if winter else 0) + (0.25 if acuity <= 2 else 0) - (0.3 if acuity == 5 else 0)
                minutes = max(10, int(rng.lognormvariate(mu, 0.55)))
                departure = arrival + timedelta(minutes=minutes)
                admitted = rng.random() < (0.55 if acuity <= 2 else 0.22)
                disposal = "ADM" if admitted else rng.choice(["DIS", "DIS", "DIS", "REF", "LWBS"])
                mode = "Ambulance" if rng.random() < (0.6 if acuity <= 2 else 0.2) else "Walk-in"
                pid = rng.choice(valid_local_ids)
                ed_rows.append([str(att_id), pid, site_code, fmt_dt(arrival), fmt_dt(departure), mode, str(acuity), disposal])

    # boundary cases at exactly 240 and 241 minutes (critical for 4-hour standard)
    for k, mins in enumerate([240] * 40 + [241] * 40):
        r = ed_rows[1000 + k * 37]
        arr = datetime.strptime(r[3], "%Y-%m-%d %H:%M:%S")
        r[4] = fmt_dt(arr + timedelta(minutes=mins))

    def pick(n, exclude):
        idx = rng.sample([i for i in range(len(ed_rows)) if i not in exclude], n)
        exclude.update(idx)
        return idx

    touched: set[int] = set(range(1000, 1000 + 80 * 37))
    for i in pick(40, touched):  # departure before arrival
        arr = datetime.strptime(ed_rows[i][3], "%Y-%m-%d %H:%M:%S")
        ed_rows[i][4] = fmt_dt(arr - timedelta(minutes=rng.randint(5, 120)))
    for i in pick(30, touched):  # missing departure
        ed_rows[i][4] = ""
    for i in pick(25, touched):  # dirty site codes - cleansed by ETL
        ed_rows[i][2] = rng.choice([" " + ed_rows[i][2].lower(), ed_rows[i][2] + "  "])
    for i in pick(15, touched):  # unknown site
        ed_rows[i][2] = "WX99"
    for i in pick(50, touched):  # patient not on PAS
        ed_rows[i][1] = f"ZZ{rng.randint(1000000, 9999999)}"
    future = []
    for k in range(10):  # future arrivals
        att_id += 1
        arr = datetime(2026, 11, 2 + k, 10, 0)
        future.append([str(att_id), rng.choice(valid_local_ids), "WX01", fmt_dt(arr), fmt_dt(arr + timedelta(minutes=90)), "Walk-in", "4", "DIS"])
    ed_rows.extend(future)
    dups = [r[:] for r in rng.sample(ed_rows[:len(ed_rows) - 10], 120)]
    # only duplicate rows that are otherwise clean
    dups = [r for r in dups if r[4] and r[4] > r[3] and r[2] in ("WX01", "WX02") and r[1].startswith("WX")]
    ed_rows.extend(dups)
    rng.shuffle(ed_rows)
    write_csv("eds_attendances.csv",
              ["attendance_id", "local_patient_id", "site_code", "arrival_datetime", "departure_datetime", "arrival_mode", "acuity", "disposal_code"],
              ed_rows)
    manifest["eds_attendances"] = {
        "source_rows": len(ed_rows), "exact_duplicate_rows": len(dups), "departure_before_arrival": 40,
        "missing_departure": 30, "future_arrival": 10, "dirty_site_code": 25, "unknown_site": 15,
        "unknown_patient": 50, "boundary_240": 40, "boundary_241": 40,
    }

    # ------------------------------------------------------------------ referrals (RTT)
    ref_rows = []
    rid = 7_000_000
    ref_start = date(2023, 6, 1)
    for d in daterange(ref_start, C.EXTRACT_DATE):
        if d.weekday() >= 5:
            continue
        for _ in range(int(rng.gauss(28, 4))):
            rid += 1
            spec = rng.choice(SPECIALTIES)[0]
            wait = int(rng.lognormvariate(4.3, 0.75))  # days to clock stop
            if spec in ("110", "130"):
                wait = int(wait * 1.5)
            stop = d + timedelta(days=wait)
            stop_s = fmt_d(stop) if stop <= C.EXTRACT_DATE else ""
            prio = rng.choices(["Routine", "Urgent", "2WW"], weights=[75, 18, 7])[0]
            ref_rows.append([str(rid), rng.choice(valid_local_ids), spec, fmt_d(d), stop_s, prio])
    pool = list(range(len(ref_rows)))
    rng.shuffle(pool)
    bad_stop = pool[:30]
    for i in bad_stop:
        r = ref_rows[i]
        r[4] = fmt_d(date.fromisoformat(r[3]) - timedelta(days=rng.randint(1, 30)))
    for i in pool[30:55]:
        ref_rows[i][2] = "999"
    for k in range(20):
        rid += 1
        ref_rows.append([str(rid), rng.choice(valid_local_ids), "100", fmt_d(date(2026, 11, 10) + timedelta(days=k)), "", "Routine"])
    rdups = [r[:] for r in (ref_rows[i] for i in pool[100:120])]
    ref_rows.extend(rdups)
    rng.shuffle(ref_rows)
    write_csv("pas_referrals.csv",
              ["referral_id", "local_patient_id", "specialty_code", "referral_received_date", "clock_stop_date", "priority"],
              ref_rows)
    manifest["pas_referrals"] = {
        "source_rows": len(ref_rows), "exact_duplicate_rows": 20, "clock_stop_before_referral": 30,
        "future_referral": 20, "unknown_specialty": 25,
    }

    # ------------------------------------------------------------------ admissions
    adm_rows = []
    sid = 9_000_000
    for d in daterange(C.PERIOD_START, C.EXTRACT_DATE):
        for site_code, *_r in SITES:
            base = {"WX01": 24, "WX02": 14, "WX03": 4}[site_code]
            for _ in range(max(0, int(rng.gauss(base, 3)))):
                sid += 1
                emergency = rng.random() < 0.45
                method = rng.choice(sorted(C.EMERGENCY_METHODS)) if emergency else rng.choice(sorted(C.ELECTIVE_METHODS))
                spec = rng.choice(SPECIALTIES)[0]
                adm = datetime(d.year, d.month, d.day, rng.randint(0, 23), rng.randint(0, 59))
                if not emergency and rng.random() < 0.45:
                    los = 0
                else:
                    los = max(0, int(rng.expovariate(1 / (6.0 if emergency else 3.0))))
                dis = datetime(adm.year, adm.month, adm.day) + timedelta(days=los, hours=rng.randint(9, 20))
                if dis <= adm:
                    dis = adm + timedelta(hours=4)
                dis_s = fmt_dt(dis) if dis <= C.EXTRACT_CUTOFF else ""
                adm_rows.append([str(sid), rng.choice(valid_local_ids), site_code, spec, fmt_dt(adm), dis_s, method])
    # create genuine 30-day emergency readmissions
    readmit_seed = 0
    discharged = [r for r in adm_rows if r[5]]
    for r in rng.sample(discharged, 900):
        dis = datetime.strptime(r[5], "%Y-%m-%d %H:%M:%S")
        re_adm = dis + timedelta(days=rng.randint(1, 45), hours=rng.randint(0, 12))
        if re_adm > C.EXTRACT_CUTOFF - timedelta(days=2):
            continue
        sid += 1
        re_dis = re_adm + timedelta(days=rng.randint(1, 8))
        adm_rows.append([str(sid), r[1], r[2], r[3], fmt_dt(re_adm), fmt_dt(re_dis) if re_dis <= C.EXTRACT_CUTOFF else "", "21"])
        readmit_seed += 1
    apool = list(range(len(adm_rows)))
    rng.shuffle(apool)
    n_bad_dis = 0
    for i in apool[:60]:
        r = adm_rows[i]
        if r[5] and n_bad_dis < 25:
            adm = datetime.strptime(r[4], "%Y-%m-%d %H:%M:%S")
            r[5] = fmt_dt(adm - timedelta(hours=rng.randint(2, 48)))
            n_bad_dis += 1
    for i in apool[60:70]:
        adm_rows[i][6] = "99"
    adups = [r[:] for r in (adm_rows[i] for i in apool[200:215])]
    adm_rows.extend(adups)
    rng.shuffle(adm_rows)
    write_csv("pas_admissions.csv",
              ["spell_id", "local_patient_id", "site_code", "specialty_code", "admission_datetime", "discharge_datetime", "admission_method_code"],
              adm_rows)
    manifest["pas_admissions"] = {
        "source_rows": len(adm_rows), "exact_duplicate_rows": 15, "discharge_before_admission": n_bad_dis,
        "invalid_admission_method": 10, "seeded_readmissions": readmit_seed,
    }

    manifest["_meta"] = {"seed": SEED, "extract_date": C.EXTRACT_DATE.isoformat(), "generated_utc": "deterministic"}
    with open(_OUT["dir"] / "_defect_manifest.json", "w") as f:
        json.dump(manifest, f, indent=2)
    return manifest


if __name__ == "__main__":
    m = generate()
    print(json.dumps(m, indent=2))
