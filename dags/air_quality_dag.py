"""Airflow DAG: run the pipeline every evening, for a server that is always on.
(The live version runs on GitHub Actions: see .github/workflows/live.yml.)

Each step is a normal command that also works in a terminal. `extract` and
`bulletin` exit with code 99 when they find nothing new, and Airflow marks them
as skipped. The rest runs if at least one of the two brought new data.

Set AQ_PROJECT to this repository's folder and AQ_PYTHON to the Python that has
the project's requirements installed. (dbt and Airflow need different library
versions, so they live in separate environments.)
"""

import os
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import DAG

PROJECT = os.environ.get("AQ_PROJECT", "/opt/india-air-quality-pipeline")
PYTHON = os.environ.get("AQ_PYTHON", "python")


def step(name, **kwargs):
    return BashOperator(
        task_id=name,
        bash_command=f"{PYTHON} -m pipeline.{name}",
        cwd=PROJECT,
        append_env=True,
        **kwargs,
    )


with DAG(
    dag_id="india_air_quality",
    schedule="37 17 * * *",                      # CPCB's bulletin comes out after 4 pm
    start_date=datetime(2027, 1, 1, tzinfo=ZoneInfo("Asia/Kolkata")),
    catchup=False,
    max_active_runs=1,
    default_args={"retries": 2, "retry_delay": timedelta(minutes=5)},
    tags=["air-quality"],
):
    sources = [step("extract", skip_on_exit_code=99), step("bulletin", skip_on_exit_code=99)]
    load = step("load", trigger_rule="none_failed_min_one_success")
    sources >> load >> step("transform") >> step("report") >> step("publish")
