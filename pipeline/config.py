"""Every path and setting in one place."""

import os
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = Path(os.environ.get("AQ_DATA_DIR", ROOT / "data"))
RAW_FILE = DATA / "raw" / "cpcb-aqi.parquet"
STATE_FILE = DATA / "raw" / "source_state.json"
WAREHOUSE = DATA / "warehouse.duckdb"
RESULTS = Path(os.environ.get("AQ_RESULTS_DIR", ROOT / "results"))
DBT_DIR = ROOT / "dbt"
BULLETINS = Path(os.environ.get("AQ_BULLETIN_DIR", ROOT / "bulletins"))
SITE_DATA = Path(os.environ.get("AQ_SITE_DATA_DIR", ROOT / "site" / "data"))

# Hourly AQI of every CPCB station since 2017, collected by github.com/Vonter/india-cpcb-aqi
SOURCE_URL = os.environ.get(
    "AQ_SOURCE_URL",
    "https://raw.githubusercontent.com/Vonter/india-cpcb-aqi/main/data/cpcb-aqi.parquet",
)

HOUR_COLUMNS = [f"{h:02d}:00:00" for h in range(24)]
EXPECTED_COLUMNS = ["Station ID", "State", "City", "Station Name", "Date", *HOUR_COLUMNS]

# CPCB's official bulletin with the AQI of every city: one PDF per day, out after 4 pm
BULLETIN_URL = os.environ.get("AQ_BULLETIN_URL", "https://cpcb.gov.in/backend/api/public-files?code=")
FIRST_BULLETIN = date(2026, 1, 1)
