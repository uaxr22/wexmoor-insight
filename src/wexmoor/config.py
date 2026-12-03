"""Central configuration for the Wexmoor Insight Portal analytics pipeline.

Wexmoor Health NHS Trust is a FICTITIOUS organisation. All data is synthetic.
"""
from __future__ import annotations

import os
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE_DIR = Path(os.environ.get("WEXMOOR_SOURCE_DIR", ROOT / "data" / "source"))
WAREHOUSE_DIR = Path(os.environ.get("WEXMOOR_WAREHOUSE_DIR", ROOT / "data" / "warehouse"))
WAREHOUSE_DB = WAREHOUSE_DIR / "wexmoor_dw.duckdb"
POWERBI_DATA_DIR = Path(os.environ.get("WEXMOOR_PBI_DATA_DIR", ROOT / "powerbi" / "data"))
SQL_DIR = ROOT / "sql" / "duckdb"

# Reporting period / "data as at" date of the extract
PERIOD_START = date(2024, 11, 1)
EXTRACT_DATE = date(2026, 10, 31)
EXTRACT_CUTOFF = datetime(2026, 10, 31, 23, 59, 59)

# Business rules (single source of truth - documented in docs/business-rules.md)
ED_4HR_THRESHOLD_MINUTES = 240      # within 4 hours if minutes_in_dept <= 240
ED_12HR_THRESHOLD_MINUTES = 720     # 12-hour wait if minutes_in_dept > 720
RTT_18_WEEK_DAYS = 126              # waiting >= 126 days = over 18 weeks
RTT_52_WEEK_DAYS = 364              # waiting >= 364 days = 52+ weeks
READMISSION_WINDOW_DAYS = 30
ELECTIVE_METHODS = {"11", "12", "13"}
EMERGENCY_METHODS = {"21", "22", "23", "24", "25", "28"}
ED_4HR_LOCAL_TARGET = 0.78

# Fault injection (used to prove the tests detect defects - "test the tests")
FAULT = os.environ.get("WEXMOOR_FAULT", "").strip().lower()
