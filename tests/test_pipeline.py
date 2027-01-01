"""Run the real pipeline on tiny made-up data with known mistakes in it."""

import base64
import http.server
import json
import subprocess
import threading
import urllib.parse
from datetime import date
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
import pytest

from pipeline import config
from pipeline.bulletin import BulletinError, bulletin, parse_rows, read_pdf, save
from pipeline.extract import extract
from pipeline.load import SourceLayoutError, load
from pipeline.publish import publish
from pipeline.report import report
from pipeline.transform import transform

DAYS = 20
SAMPLE_PDF = (Path(__file__).parent / "sample_bulletin.pdf").read_bytes()      # five made-up cities
CATEGORIES = {50: "Good", 100: "Satisfactory", 200: "Moderate", 300: "Poor", 400: "Very Poor", 500: "Severe"}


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


def make_bulletins(source, error=0):
    """Bulletins for the last ten days. They agree with the stations unless there is an error."""
    for day, rows in source[source["Date"] >= "2026-01-11"].groupby("Date"):
        records = []
        for city, aqi in zip(rows["City"], rows["16:00:00"]):
            aqi = int(aqi) + error
            # CPCB lists some cities twice, each row for a part of the stations. Here it is Delhi.
            for part in [aqi - 3, aqi + 3] if city == "Delhi" else [aqi]:
                category = next(name for highest, name in CATEGORIES.items() if part <= highest)
                records.append({"date": day.date(), "city": city, "aqi": part, "category": category,
                                "pollutants": "PM10", "stations_reporting": 1, "stations_total": 1})
        save(records, day.date())


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    """Point every path at an empty folder so tests never touch real data."""
    monkeypatch.setattr(config, "RAW_FILE", tmp_path / "raw" / "source.parquet")
    monkeypatch.setattr(config, "STATE_FILE", tmp_path / "raw" / "state.json")
    monkeypatch.setattr(config, "WAREHOUSE", tmp_path / "warehouse.duckdb")
    monkeypatch.setattr(config, "RESULTS", tmp_path / "results")
    monkeypatch.setattr(config, "BULLETINS", tmp_path / "bulletins")
    monkeypatch.setattr(config, "SITE_DATA", tmp_path / "site")
    config.RAW_FILE.parent.mkdir()
    return tmp_path


def query(sql):
    with duckdb.connect(str(config.WAREHOUSE), read_only=True) as connection:
        return connection.execute(sql).fetchall()


def serve(handler):
    """Start a small web server on this computer and return its address."""
    server = http.server.HTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{server.server_port}"


def test_whole_pipeline_finds_the_planted_problems(workspace):
    source = make_source()
    source.to_parquet(config.RAW_FILE)
    make_bulletins(source)
    load()
    transform()
    report()
    publish()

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

    # The last ten days come from the bulletins, the days before from the stations.
    sources = query("select source, count(distinct reading_date) from fct_city_daily group by 1 order by 1")
    assert sources == [("bulletin", 10), ("stations", 10)]
    assert query("select city_days, city_days_within_1 from mart_source_check") == [(30, 30)]

    latest = json.loads((config.SITE_DATA / "latest.json").read_text())
    assert latest["day"] == "2026-01-20" and len(latest["cities"]) == 3
    history = json.loads((config.SITE_DATA / "city" / "indore.json").read_text())
    assert history["daily"]["aqi"][-1] == int(source[source.City == "Indore"]["16:00:00"].iloc[-1])


def test_bulletins_that_contradict_the_stations_stop_the_pipeline(workspace):
    source = make_source()
    source.to_parquet(config.RAW_FILE)
    make_bulletins(source, error=30)
    load()
    with pytest.raises(subprocess.CalledProcessError):
        transform()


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

    url = serve(Server) + "/file"
    assert extract(url) is True
    assert config.RAW_FILE.read_bytes() == b"file content"
    assert extract(url) is False


def test_the_table_in_the_pdf_is_read_correctly():
    records = read_pdf(SAMPLE_PDF, date(2026, 1, 5))
    assert [r["city"] for r in records] == ["Aurangabad (Maharashtra)", "Bengaluru", "Delhi", "Greater Noida", "Indore"]
    assert [r["aqi"] for r in records] == [96, 45, 353, 277, 115]
    assert [r["pollutants"] for r in records] == ["PM10 PM2.5", "PM10 O3", "PM2.5", "CO PM2.5", "NO2 CO"]
    assert (records[1]["stations_reporting"], records[1]["stations_total"]) == (7, 14)


def test_a_bulletin_with_a_missing_row_or_the_wrong_date_is_refused():
    row = lambda number: [str(number), "Delhi", "Good", "40", "CO", "1/1"]
    assert len(parse_rows([row(1), row(2), row(3)], date(2026, 1, 5))) == 3
    with pytest.raises(BulletinError, match="expected row 2"):
        parse_rows([row(1), row(3)], date(2026, 1, 5))
    with pytest.raises(BulletinError, match="another day"):
        read_pdf(SAMPLE_PDF, date(2026, 1, 6))


def test_only_days_without_a_file_are_downloaded(workspace, monkeypatch):
    asked_for = []

    class Website(http.server.BaseHTTPRequestHandler):
        """Has the bulletin of 5 January and answers 403 for every other day, as CPCB's does."""

        def do_GET(self):
            code = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)["code"][0]
            day = base64.b64decode(code).decode()[-12:-4]
            asked_for.append(day)
            self.send_response(200 if day == "20260105" else 403)
            self.end_headers()
            if day == "20260105":
                self.wfile.write(SAMPLE_PDF)

        def log_message(self, *args):
            pass

    monkeypatch.setattr(config, "BULLETIN_URL", serve(Website) + "/files?code=")
    monkeypatch.setattr(config, "FIRST_BULLETIN", date(2026, 1, 4))
    assert bulletin(today=date(2026, 1, 6), pause=0) == 1
    assert asked_for == ["20260104", "20260105", "20260106"]
    asked_for.clear()
    assert bulletin(today=date(2026, 1, 6), pause=0) == 0
    assert asked_for == ["20260104", "20260106"]
