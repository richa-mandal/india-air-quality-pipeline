# India air-quality pipeline

**Live page: [richa-mandal.github.io/india-air-quality-pipeline](https://richa-mandal.github.io/india-air-quality-pipeline/)**, updated every evening

A data pipeline for India's air-quality index (AQI). Every day it reads the official bulletin of the Central Pollution Control Board (CPCB) for about 280 cities, combines it with 23.8 million hourly station readings, rebuilds and tests the SQL tables, and publishes the page.

**Python · SQL · dbt · DuckDB · GitHub Actions · Airflow · Docker**

```mermaid
flowchart LR
    B[(Daily bulletin<br/>one PDF per day)] --> G[bulletin<br/>read the table,<br/>keep new days]
    S[(Station readings<br/>one Parquet file)] --> E[extract<br/>only if the file changed]
    G --> L[load<br/>check the layout,<br/>raw tables]
    E --> L
    L --> T[transform<br/>dbt: 10 tables,<br/>38 data tests]
    T --> R[report<br/>charts and summary]
    T --> P[publish<br/>web page]
```

A full rebuild takes about a minute on a 2-core machine. Results of the run on 1 January 2027: [`results/summary.md`](results/summary.md).

## What the data shows

**The two sources agree.** For every city and day I averaged the station readings at 4 pm and compared the result with the bulletin. In January to November 2026 both were within 1 AQI point on 99.6% of 82,090 city-days. So each city has one continuous daily series from 2017 until today: worked out from the stations before 2026, and taken from the bulletin since then. A data test repeats this comparison in every run.

**Part of India's AQI improvement comes from adding stations in cleaner places.** The average over all stations fell 22% from 2019 to 2026 (January to November of each year). For the 104 stations that reported in all eight years, it fell only 12%. The network tripled in that time, and the newer stations have a lower average (93, against 125 for the older ones in 2026).

![AQI trend for all stations and for the same stations every year](results/trend.png)

**Some sensors are stuck.** 155,433 readings belong to runs where the value did not change for three days or more. Two stations in Karnataka account for a quarter of them. Another 99 readings are above 500, which the AQI scale does not allow. The pipeline flags these readings and leaves them out of the averages, but never deletes them.

**Some stations were filed under the wrong state.** Three stations in Aurangabad, Maharashtra, are listed under Bihar in the station file. They stood out when I matched both sources. [`station_fixes.csv`](dbt/seeds/station_fixes.csv) corrects them.

![Monthly AQI in Delhi, Indore and Bengaluru](results/cities.png)

## How it stays live

[`live.yml`](.github/workflows/live.yml) runs on GitHub Actions four times a day, because the bulletin comes out after 4 pm but not always at the same time. A run that finds nothing new stops early. Otherwise it rebuilds and tests everything, publishes the page, and saves the new figures in [`bulletins/`](bulletins).

If something breaks, the page keeps its last good values:

- The figures are saved last. If a test or the upload fails, they still count as new, and the next run tries again.
- A PDF that can't be read does not hold up the days after it. The pipeline asks for it again in every run.
- When a run fails, or no bulletin has come for more than three days, GitHub sends me an email.

## Tables

| Table | One row per | Used for |
|---|---|---|
| `fct_aqi_hourly` | station and hour | every reading, with a quality flag: `ok`, `stuck` or `out_of_range` |
| `fct_station_daily` | station and day | daily average, only when at least 16 hours are good |
| `fct_city_daily` | city and day | the official AQI at 4 pm, from the bulletin or worked out from the stations |
| `dim_station` | station | name, city, state, agency, first and last reading |
| `dim_city` | city | state and position on the map |
| `mart_city_latest` | city | the newest bulletin, compared with the week and the year before |
| `mart_city_month` | city and month | charts and comparisons between cities |
| `mart_source_check` | month | how well the two sources agree |
| `mart_station_health` | station | which stations are silent, patchy or stuck in the last 90 days |
| `mart_yearly_trend` | year | all stations against the same stations every year |

## Design choices

- **Keep the figures, not the PDFs.** Each bulletin becomes one small CSV file. A day that has a file is never downloaded again.
- **Check the PDF before trusting it.** The reader refuses a bulletin if the date is wrong, a row number is missing or a number is impossible. A data test then checks that every AQI value fits the category printed next to it: a few misprints give a warning, more than ten stop the run. I compared the result with the tables of two other open projects, [AQI_bulletins](https://github.com/urbanemissions-info/AQI_bulletins) and [JanVayu](https://github.com/JanVayu/JanVayu), and the values are the same.
- **Let the tests stop a run.** The very first live run failed, because a test found two values for the same city and day: since November 2026 the bulletin lists Kalyan twice, each row for a part of its stations. The staging model now combines such rows, weighted by their stations.
- **Do nothing when nothing changed.** `extract` sends the station file's last fingerprint (ETag) to the server. If the file is the same, it is not downloaded.
- **Fail early.** `load` compares the columns with what the pipeline expects. If the source renames a column, the run stops with a clear message instead of filling tables with gaps.
- **Flag, never delete.** Bad readings stay in the fact table with a reason. A dbt test checks that every filled hour in the raw file arrives there.
- **Rebuild everything.** The sources can correct old values, and a full rebuild takes about a minute. An incremental model would be faster but harder to get right, so I would only add one if the data grew a lot.
- **GitHub Actions for the live version, Airflow for a server.** Airflow needs a machine that is always on. GitHub Actions is free for public projects, so the live version runs there. The [Airflow DAG](dags/air_quality_dag.py) runs the same commands: it skips a source with nothing new, and continues if at least one of the two has new data.

## Run it

```bash
git clone https://github.com/richa-mandal/india-air-quality-pipeline
cd india-air-quality-pipeline
pip install -r requirements.txt
python -m pytest           # runs the whole pipeline on tiny made-up data
python -m pipeline.run     # downloads 31 MB and builds everything
```

Look at the result with any DuckDB client:

```sql
-- data/warehouse.duckdb
select city, aqi, category, round(week_mean) as week_mean
from mart_city_latest
order by aqi desc
limit 10;
```

See the web page on your own computer:

```bash
python -m http.server --directory site      # then open http://localhost:8000
```

With Docker:

```bash
docker build -t air-quality .
docker run -v "$PWD/data:/app/data" -v "$PWD/results:/app/results" air-quality
```

With Airflow, every day at 17:37 India time:

```bash
export AQ_PROJECT=$PWD                 # this folder
export AQ_PYTHON=$(which python)       # the Python that has requirements.txt installed
export AIRFLOW__CORE__DAGS_FOLDER=$PWD/dags
airflow dags test india_air_quality    # one test run (Airflow installed in its own environment)
```

## Folders

| Folder | What is inside |
|---|---|
| `pipeline/` | one Python file per step: `extract`, `bulletin`, `load`, `transform`, `report`, `publish` |
| `bulletins/` | the figures of every bulletin since January 2026, one file per day |
| `dbt/models/` | the SQL that builds the tables |
| `dbt/tests/` | data tests written as SQL queries |
| `site/` | the web page |
| `dags/` | the Airflow schedule |
| `.github/workflows/` | the daily live run, and the tests that run on every change |
| `tests/` | tests that run the pipeline on small data with planted mistakes |

## Limits

- The station file is updated about twice a year. Between updates, only the city values are new.
- AQI is itself an average over up to 24 hours, so short peaks are smoothed out.
- City averages depend on where the stations stand. Cities with one station are less reliable.
- "Stuck" means 72 identical hours. A real value can also repeat for that long, but it is very unlikely.
- City positions come from CPCB's list of stations; I added 45 cities by hand.

## Data and credits

Daily bulletins: [Central Pollution Control Board (CPCB)](https://cpcb.gov.in/daily-aqi). This project keeps only the figures.

Station readings: CPCB, collected in [Vonter/india-cpcb-aqi](https://github.com/Vonter/india-cpcb-aqi) under the [Open Database License](https://opendatacommons.org/licenses/odbl/1-0/). Tables you build from it fall under the same licence.

Code: MIT licence.
