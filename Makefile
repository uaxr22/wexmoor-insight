# Wexmoor Insight Portal - common tasks (Windows users: run the python commands directly, see README)
PY ?= python
export PYTHONPATH := src

.PHONY: build source etl pbip test smoke regression faults evidence expectations clean

build: source etl pbip            ## full local build
source:
	$(PY) -m wexmoor.generate_source > /dev/null
etl:
	$(PY) -m wexmoor.etl.run_etl
pbip:
	$(PY) powerbi/build_pbip.py
test:                             ## everything
	$(PY) -m pytest --junitxml=reports/junit.xml
smoke:
	$(PY) -m pytest -m smoke
regression:
	$(PY) -m pytest -m regression --junitxml=reports/junit.xml
faults:
	$(PY) -m pytest -m faults
evidence:
	$(PY) tools/build_evidence_report.py --junit reports/junit.xml
expectations:                     ## only after an agreed change to test data / business rules - review the diff!
	$(PY) tools/generate_dax_expectations.py
clean:
	rm -rf data/warehouse/*.duckdb powerbi/data/*.csv reports
