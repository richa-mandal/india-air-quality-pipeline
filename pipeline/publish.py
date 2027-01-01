"""Step 5: write the small data files that the web page in site/ reads."""

import json
import re
from collections import defaultdict
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import duckdb

from . import config


def slug(city):
    """'Aurangabad (Bihar)' becomes 'aurangabad-bihar', for file names and links."""
    return re.sub(r"[^a-z]+", "-", city.lower()).strip("-")


def write(name, content):
    path = config.SITE_DATA / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(content, ensure_ascii=False, separators=(",", ":"), default=str))


def next_day(day):
    return day + timedelta(days=1)


def next_month(day):
    return date(day.year + day.month // 12, day.month % 12 + 1, 1)


def without_gaps(readings, step):
    """One value for every day (or month) from the first to the last, None where there is none."""
    if not readings:                                     # a new city has no finished month yet
        return {"start": None, "aqi": []}
    day, last, values = min(readings), max(readings), []
    start = day
    while day <= last:
        values.append(readings.get(day))
        day = step(day)
    return {"start": start, "aqi": values}


def count_tests():
    """Read from dbt's own log how many data tests ran and how many passed."""
    results = json.loads((config.DBT_DIR / "target" / "run_results.json").read_text())["results"]
    tests = [result["status"] for result in results if result["unique_id"].startswith("test.")]
    return {"run": len(tests), "passed": tests.count("pass")}


def publish():
    """Write site/data/latest.json and one file per city."""
    with duckdb.connect(str(config.WAREHOUSE), read_only=True) as connection:

        def table(sql):
            """Run a query and return its rows as dictionaries."""
            result = connection.execute(sql)
            names = [column[0] for column in result.description]
            return [dict(zip(names, row)) for row in result.fetchall()]

        cities = table(
            """select city as name, state, latitude as lat, longitude as lon, aqi, category, pollutants,
                      stations_reporting as reporting, stations_total as stations, change,
                      round(week_mean)::integer as week, round(week_mean_last_year)::integer as "lastYear"
               from mart_city_latest order by aqi desc, name"""
        )
        newest = connection.execute("select max(reading_date) from mart_city_latest").fetchone()[0]
        trend = table(
            """select year, all_stations as stations, same_stations as "sameStations",
                      round(aqi_all_stations, 1)::double as "all", round(aqi_same_stations, 1)::double as same
               from mart_yearly_trend order by year"""
        )
        facts = table(
            """select count(*) as readings, count(*) filter (where quality = 'stuck') as stuck,
                      count(distinct station_id) as stations,
                      (select count(distinct reading_date) from stg_city_bulletin) as bulletins,
                      (select sum(city_days)::bigint from mart_source_check) as compared,
                      (select sum(city_days_within_1)::bigint from mart_source_check) as agree
               from fct_aqi_hourly"""
        )[0]

        daily, monthly = defaultdict(dict), defaultdict(dict)
        for city, day, aqi in connection.execute(
            "select city, reading_date, aqi from fct_city_daily where reading_date > ? and reading_date <= ?",
            [newest - timedelta(days=365), newest],
        ).fetchall():
            daily[city][day] = aqi
        running_month = next_day(newest).replace(day=1)  # its average would jump around, so it has to wait
        for city, month, aqi in connection.execute(
            "select city, month, round(aqi_mean)::integer from mart_city_month where month < ?", [running_month]
        ).fetchall():
            monthly[city][month] = aqi

    for city in cities:
        city["slug"] = slug(city["name"])
        write(f"city/{city['slug']}.json", {
            "name": city["name"],
            "daily": without_gaps(daily[city["name"]], next_day),
            "monthly": without_gaps(monthly[city["name"]], next_month),
        })
    write("latest.json", {
        "updated": datetime.now(ZoneInfo("Asia/Kolkata")).isoformat(timespec="minutes"),
        "day": newest,
        "cities": cities,
        "trend": trend,
        "facts": facts | {"tests": count_tests()},
    })
    print(f"publish: {len(cities)} cities for {newest}")


if __name__ == "__main__":
    publish()
