# India air-quality pipeline

A daily data pipeline for the air-quality index (AQI) of every government monitoring station in India: from the published file to tested SQL tables, charts and a list of stations that need attention.

**Python · SQL · dbt · DuckDB · Airflow · Docker**

```mermaid
flowchart LR
    S[(CPCB readings<br/>one Parquet file)] --> E[extract<br/>only if the file changed]
    E --> L[load<br/>check the layout,<br/>raw tables]
    L --> T[transform<br/>dbt: 6 tables,<br/>23 data tests]
    T --> R[report<br/>charts and summary]
```

**Latest run:** 23.8 million hourly readings from 653 stations in 331 cities, January 2017 to November 2026. A full rebuild takes about a minute on a 2-core machine. See [`results/summary.md`](results/summary.md).

## What the data shows

**Part of India's AQI improvement comes from adding stations in cleaner places.** The average over all stations fell 22% from 2019 to 2026 (January to November of each year, because 2026 has no December data yet). For the 104 stations that reported in all eight years, it fell only 12%. The network tripled in that time, and the newer stations have a lower average (93, against 125 for the older ones in 2026).

![AQI trend for all stations and for the same stations every year](results/trend.png)

**Some sensors are stuck.** 155,433 readings belong to runs where the value did not change for three days or more. Two stations in Karnataka account for a quarter of them. Another 99 readings are above 500, which the AQI scale does not allow. The pipeline flags these readings and leaves them out of the averages, but never deletes them.

![Monthly AQI in Delhi, Indore and Bengaluru](results/cities.png)

## Tables

| Table | One row per | Used for |
|---|---|---|
| `fct_aqi_hourly` | station and hour | every reading, with a quality flag: `ok`, `stuck` or `out_of_range` |
| `dim_station` | station | name, city, state, agency, first and last reading |
| `fct_station_daily` | station and day | daily average, only when at least 16 hours are good |
| `mart_city_month` | city and month | charts and comparisons between cities |
| `mart_station_health` | station | which stations are silent, patchy or stuck in the last 90 days |
| `mart_yearly_trend` | year | all stations against the same stations every year |

A 90-day health check on the latest run found 509 healthy stations, 58 with many gaps, 55 silent and 31 with a sensor to check.

## Design choices

- **Do nothing when nothing changed.** `extract` sends the file's last fingerprint (ETag) to the server. If the file is the same, the run stops there and Airflow marks the other steps as skipped.
- **Fail early.** `load` compares the columns with what the pipeline expects. If the source renames a column, the run stops with a clear message instead of filling tables with gaps.
- **Flag, never delete.** Bad readings stay in the fact table with a reason. A dbt test checks that every filled hour in the raw file arrives there.
- **Rebuild everything.** The source can correct old values, and a full rebuild takes about a minute. An incremental model would be faster but harder to get right, so I would only add one if the data grew a lot.
- **Two environments.** dbt and Airflow need different library versions. Airflow only starts commands, so it can live on its own.

## Run it

```bash
git clone https://github.com/richa-mandal/india-air-quality-pipeline
cd india-air-quality-pipeline
pip install -r requirements.txt
python -m pytest           # runs the whole pipeline on a tiny made-up file
python -m pipeline.run     # downloads 31 MB and builds everything
```

Look at the result with any DuckDB client:

```sql
-- data/warehouse.duckdb
select city, round(avg(aqi_mean)) as aqi, sum(poor_days) as days_above_200
from mart_city_month
where month >= '2026-01-01'
group by city
order by aqi desc
limit 10;
```

With Docker:

```bash
docker build -t air-quality .
docker run -v "$PWD/data:/app/data" -v "$PWD/results:/app/results" air-quality
```

With Airflow, every day at 06:00 UTC:

```bash
export AQ_PROJECT=$PWD                 # this folder
export AQ_PYTHON=$(which python)       # the Python that has requirements.txt installed
export AIRFLOW__CORE__DAGS_FOLDER=$PWD/dags
airflow dags test india_air_quality    # one test run (Airflow installed in its own environment)
```

## Folders

| Folder | What is inside |
|---|---|
| `pipeline/` | one Python file per step: `extract`, `load`, `transform`, `report` |
| `dbt/models/` | the SQL that builds the tables |
| `dbt/tests/` | data tests written as SQL queries |
| `dags/` | the Airflow schedule |
| `tests/` | tests that run the pipeline on a small file with planted mistakes |

## Limits

- AQI is itself an average over up to 24 hours, so short peaks are smoothed out.
- City averages depend on where the stations stand. Cities with one station are less reliable.
- "Stuck" means 72 identical hours. A real value can also repeat for that long, but it is very unlikely.

## Data and credits

Readings: Central Pollution Control Board (CPCB), collected in [Vonter/india-cpcb-aqi](https://github.com/Vonter/india-cpcb-aqi) under the [Open Database License](https://opendatacommons.org/licenses/odbl/1-0/). Tables you build from it fall under the same licence.

Code: MIT licence.
