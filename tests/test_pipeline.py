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


def station(number, city, hours, first_day="2026-01-01"):
    """One station in the layout of the source file: a row per day and a column per hour."""
    days = len(hours) // 24
    frame = pd.DataFrame(hours.reshape(days, 24), columns=config.HOUR_COLUMNS)
    frame.insert(0, "Date", pd.date_range(first_day, periods=days))
    frame.insert(0, "Station Name", f"Main Road, {city} - TEST")
    frame.insert(0, "City", city)
    frame.insert(0, "State", "Test State")
    frame.insert(0, "Station ID", f"site_{number}")
    return frame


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
        frames.append(station(number, city, hours))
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
    assert history["monthly"]["aqi"] == []                      # January is not over yet


def test_the_page_gets_only_finished_months(workspace):
    hours = 100.0 + np.arange(DAYS * 24) % 7                    # from 25 December to 13 January
    source = station(0, "Indore", hours, first_day="2025-12-25")
    source.to_parquet(config.RAW_FILE)
    make_bulletins(source)
    load()
    transform()
    publish()
    history = json.loads((config.SITE_DATA / "city" / "indore.json").read_text())
    assert len(history["daily"]["aqi"]) == DAYS
    assert history["monthly"]["start"] == "2025-12-01" and len(history["monthly"]["aqi"]) == 1


def test_bulletins_that_contradict_the_stations_stop_the_pipeline(workspace):
    source = make_source()
    source.to_parquet(config.RAW_FILE)
    make_bulletins(source, error=30)
    load()
    with pytest.raises(subprocess.CalledProcessError):
        transform()


def test_one_misprinted_category_is_only_a_warning_but_many_stop_the_pipeline(workspace):
    source = make_source()
    source.to_parquet(config.RAW_FILE)
    make_bulletins(source)

    def misprint(file):
        rows = pd.read_csv(file)
        rows.loc[0, "category"] = "Modrate"
        rows.to_csv(file, index=False)

    files = sorted(config.BULLETINS.glob("*/*.csv"))
    misprint(files[0])
    load()
    transform()

    for file in files:
        pd.read_csv(file).assign(category="Modrate").to_csv(file, index=False)
    load()
    with pytest.raises(subprocess.CalledProcessError):
        transform()


def test_a_year_joins_the_trend_when_its_november_is_complete(workspace):
    def years_in_trend(last_day):
        days = (date.fromisoformat(last_day) - date(2023, 1, 1)).days + 1
        hours = 100.0 + np.arange(days * 24) % 7          # changes every hour, so nothing looks frozen
        station(0, "Delhi", hours, first_day="2023-01-01").to_parquet(config.RAW_FILE)
        load()
        transform()
        return query("select year, same_stations from mart_yearly_trend order by year")

    assert years_in_trend("2025-11-29") == [(2023, 1), (2024, 1)]
    assert years_in_trend("2025-11-30") == [(2023, 1), (2024, 1), (2025, 1)]
    assert years_in_trend("2026-04-30") == [(2023, 1), (2024, 1), (2025, 1)]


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


@pytest.mark.parametrize("aqi, stations", [("501", "1/1"), ("-1", "1/1"), ("40", "0/1")])
def test_a_bulletin_with_impossible_numbers_is_refused(aqi, stations):
    with pytest.raises(BulletinError, match="impossible"):
        parse_rows([["1", "Delhi", "Good", aqi, "CO", stations]], date(2026, 1, 5))


def cpcb_website(monkeypatch, answers):
    """Stand in for CPCB's website. An answer is a file or an error code. Days without an answer
    get 403, as on the real website. Returns the list of days that the pipeline asked for."""
    asked_for = []

    class Website(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            code = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)["code"][0]
            day = base64.b64decode(code).decode()[-12:-4]
            asked_for.append(day)
            answer = answers.get(day, 403)
            self.send_response(answer if isinstance(answer, int) else 200)
            self.end_headers()
            if isinstance(answer, bytes):
                self.wfile.write(answer)

        def log_message(self, *args):
            pass

    monkeypatch.setattr(config, "BULLETIN_URL", serve(Website) + "/files?code=")
    monkeypatch.setattr(config, "FIRST_BULLETIN", date(2026, 1, 4))
    monkeypatch.setattr("pipeline.bulletin.time.sleep", lambda seconds: None)
    return asked_for


def test_only_days_without_a_file_are_downloaded(workspace, monkeypatch):
    asked_for = cpcb_website(monkeypatch, {"20260105": SAMPLE_PDF})
    assert bulletin(today=date(2026, 1, 6)) == 1
    assert asked_for == ["20260104", "20260105", "20260106"]
    asked_for.clear()
    assert bulletin(today=date(2026, 1, 6)) == 0
    assert asked_for == ["20260104", "20260106"]


@pytest.mark.parametrize("answer", [b"<html>Maintenance</html>", b"%PDF-1.7 cut off", SAMPLE_PDF, 500],
                         ids=["a web page", "a broken PDF", "the PDF of another day", "an error"])
def test_a_bad_bulletin_does_not_hold_up_the_next_day(workspace, monkeypatch, answer):
    cpcb_website(monkeypatch, {"20260104": answer, "20260105": SAMPLE_PDF})
    assert bulletin(today=date(2026, 1, 5)) == 1
    assert [file.stem for file in config.BULLETINS.glob("*/*.csv")] == ["2026-01-05"]


def test_when_the_website_is_down_the_run_carries_on_without_new_bulletins(workspace, monkeypatch):
    monkeypatch.setattr(config, "BULLETIN_URL", "http://127.0.0.1:1/files?code=")      # nobody answers there
    monkeypatch.setattr(config, "FIRST_BULLETIN", date(2026, 1, 4))
    waits = []
    monkeypatch.setattr("pipeline.bulletin.time.sleep", waits.append)
    assert bulletin(today=date(2026, 1, 31)) == 0
    assert len(waits) <= 3            # it gives up after the first day instead of trying all 28
