"""Framework hygiene: every automated test case in the register has a test, and every test maps to a test case."""
import csv
import json
import re

from conftest import ROOT


def test_register_and_tests_are_traceable():
    reg = {r["test_case_id"]: r for r in csv.DictReader(open(ROOT / "test-management" / "test_cases.csv", encoding="utf-8"))}
    used = set()
    for f in (ROOT / "tests").glob("test_*.py"):
        used |= set(re.findall(r"TC-[A-Z0-9]+-\d{3}", f.read_text()))
    used |= {t["tc"] for t in json.loads((ROOT / "tests" / "dax" / "dax_tests.json").read_text())["tests"]}
    assert not used - set(reg), f"tests reference unknown test cases: {used - set(reg)}"
    missing = [k for k, v in reg.items() if v["automation"] == "Automated" and k not in used]
    assert not missing, f"automated test cases with no test: {missing}"
