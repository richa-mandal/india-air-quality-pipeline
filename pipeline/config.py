"""Every path and setting in one place."""

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = Path(os.environ.get("AQ_DATA_DIR", ROOT / "data"))
RAW_FILE = DATA / "raw" / "cpcb-aqi.parquet"
STATE_FILE = DATA / "raw" / "source_state.json"
WAREHOUSE = DATA / "warehouse.duckdb"
RESULTS = Path(os.environ.get("AQ_RESULTS_DIR", ROOT / "results"))
DBT_DIR = ROOT / "dbt"

# Hourly AQI of every CPCB station since 2017, collected by github.com/Vonter/india-cpcb-aqi
SOURCE_URL = os.environ.get(
    "AQ_SOURCE_URL",
    "https://raw.githubusercontent.com/Vonter/india-cpcb-aqi/main/data/cpcb-aqi.parquet",
)

HOUR_COLUMNS = [f"{h:02d}:00:00" for h in range(24)]
EXPECTED_COLUMNS = ["Station ID", "State", "City", "Station Name", "Date", *HOUR_COLUMNS]
