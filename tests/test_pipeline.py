"""Run the real pipeline on a tiny made-up file with known mistakes in it."""

import http.server
import threading

import duckdb
import numpy as np
import pandas as pd
import pytest

from pipeline import config
from pipeline.extract import extract
from pipeline.load import SourceLayoutError, load
from pipeline.report import report
from pipeline.transform import transform

DAYS = 20


def make_source():
    """Three stations for 20 days: one healthy, one frozen for 80 hours, one with a value of 700."""
    rng = np.random.default_rng(0)
    frames = []
    for number, city in enumerate(["Delhi", "Indore", "Bengaluru"]):
        hours = rng.integers(40, 300, size=DAYS * 24).astype(float)
        hours[1:][np.diff(hours) == 0] += 1          # no accidental repeats
        if city == "Indore":
            hours[100:180] = 77                      # frozen sensor
        if city == "Bengaluru":
            hours[5] = 700                           # impossible value
            hours[48:68] = np.nan                    # a day with only 4 readings
        frame = pd.DataFrame(hours.reshape(DAYS, 24), columns=config.HOUR_COLUMNS)
        frame.insert(0, "Date", pd.date_range("2026-01-01", periods=DAYS))
        frame.insert(0, "Station Name", f"Main Road, {city} - TEST")
        frame.insert(0, "City", city)
        frame.insert(0, "State", "Test State")
        frame.insert(0, "Station ID", f"site_{number}")
        frames.append(frame)
    return pd.concat(frames, ignore_index=True)


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    """Point every path at an empty folder so tests never touch real data."""
    monkeypatch.setattr(config, "RAW_FILE", tmp_path / "raw" / "source.parquet")
    monkeypatch.setattr(config, "STATE_FILE", tmp_path / "raw" / "state.json")
    monkeypatch.setattr(config, "WAREHOUSE", tmp_path / "warehouse.duckdb")
    monkeypatch.setattr(config, "RESULTS", tmp_path / "results")
    config.RAW_FILE.parent.mkdir()
    return tmp_path


def query(sql):
    with duckdb.connect(str(config.WAREHOUSE), read_only=True) as connection:
        return connection.execute(sql).fetchall()


def test_whole_pipeline_finds_the_planted_problems(workspace):
    make_source().to_parquet(config.RAW_FILE)
    load()
    transform()
    report()

    quality = dict(query("select quality, count(*) from fct_aqi_hourly group by 1"))
    assert quality["stuck"] == 80
    assert quality["out_of_range"] == 1
    assert sum(quality.values()) == 3 * DAYS * 24 - 20

    frozen_city = query("select distinct city from fct_aqi_hourly join dim_station using (station_id) where quality = 'stuck'")
    assert frozen_city == [("Indore",)]

    # The day with only 4 readings must not get a daily average.
    thin_day = "station_id = 'site_2' and reading_date = '2026-01-03'"
    assert query(f"select count(*) from fct_station_daily where {thin_day}") == [(0,)]
    assert (config.RESULTS / "summary.md").exists()


def test_loading_twice_does_not_duplicate_rows(workspace):
    make_source().to_parquet(config.RAW_FILE)
    assert load() == load() == 3 * DAYS
    assert query("select count(*) from raw.load_log") == [(2,)]


def test_a_renamed_column_stops_the_load(workspace):
    make_source().rename(columns={"City": "Town"}).to_parquet(config.RAW_FILE)
    with pytest.raises(SourceLayoutError, match="City"):
        load()


def test_unchanged_source_is_not_downloaded_again(workspace):
    class Server(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            unchanged = self.headers.get("If-None-Match") == '"v1"'
            self.send_response(304 if unchanged else 200)
            self.send_header("ETag", '"v1"')
            self.end_headers()
            if not unchanged:
                self.wfile.write(b"file content")

        def log_message(self, *args):
            pass

    server = http.server.HTTPServer(("127.0.0.1", 0), Server)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}/file"
    assert extract(url) is True
    assert config.RAW_FILE.read_bytes() == b"file content"
    assert extract(url) is False
    server.shutdown()
