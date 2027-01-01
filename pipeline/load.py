"""Step 2: load the station file and the bulletins, unchanged, into the warehouse."""

import hashlib

import duckdb

from . import config


class SourceLayoutError(Exception):
    """The source file does not look the way the pipeline expects."""


def check_layout(connection, path):
    """Stop early with a clear message if columns were renamed, dropped or added."""
    found = [row[0] for row in connection.execute(f"describe select * from '{path}'").fetchall()]
    missing = [c for c in config.EXPECTED_COLUMNS if c not in found]
    extra = [c for c in found if c not in config.EXPECTED_COLUMNS]
    if missing or extra:
        raise SourceLayoutError(f"source layout changed: missing {missing}, unexpected {extra}")


def load_bulletins(connection):
    """Replace raw.city_bulletin with the saved bulletins, one file per day."""
    connection.execute(
        """create or replace table raw.city_bulletin
           (date date, city varchar, aqi integer, category varchar, pollutants varchar,
            stations_reporting integer, stations_total integer)"""
    )
    files = config.BULLETINS / "*" / "*.csv"
    if any(config.BULLETINS.glob("*/*.csv")):
        connection.execute(f"insert into raw.city_bulletin select * from read_csv('{files}', header = true)")
    return connection.execute("select count(*) from raw.city_bulletin").fetchone()[0]


def load(path=None):
    """Replace the raw tables with the new data and write one line to raw.load_log."""
    path = path or config.RAW_FILE
    checksum = hashlib.sha256(open(path, "rb").read()).hexdigest()
    with duckdb.connect(str(config.WAREHOUSE)) as connection:
        check_layout(connection, path)
        connection.execute("create schema if not exists raw")
        connection.execute(
            """create table if not exists raw.load_log
               (loaded_at timestamp, sha256 varchar, station_days bigint,
                first_date date, last_date date)"""
        )
        # One transaction: either everything below happens or nothing does.
        connection.execute("begin")
        connection.execute(f"create or replace table raw.aqi_wide as select * from '{path}'")
        connection.execute(
            """insert into raw.load_log
               select current_localtimestamp(), ?, count(*), min("Date"), max("Date")
               from raw.aqi_wide""",
            [checksum],
        )
        city_days = load_bulletins(connection)
        connection.execute("commit")
        rows = connection.execute("select count(*) from raw.aqi_wide").fetchone()[0]
    print(f"load: {rows:,} station-days and {city_days:,} city-days from the bulletins")
    return rows


if __name__ == "__main__":
    load()
