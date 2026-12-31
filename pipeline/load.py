"""Step 2: check the file's layout and load it unchanged into the warehouse."""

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


def load(path=None):
    """Replace raw.aqi_wide with the new file and write one line to raw.load_log."""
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
        # One transaction: either both statements happen or neither does.
        connection.execute("begin")
        connection.execute(f"create or replace table raw.aqi_wide as select * from '{path}'")
        connection.execute(
            """insert into raw.load_log
               select current_localtimestamp(), ?, count(*), min("Date"), max("Date")
               from raw.aqi_wide""",
            [checksum],
        )
        connection.execute("commit")
        rows = connection.execute("select count(*) from raw.aqi_wide").fetchone()[0]
    print(f"load: {rows:,} station-days in raw.aqi_wide")
    return rows


if __name__ == "__main__":
    load()
