"""Airflow DAG: run the pipeline every morning.

Each step is a normal command that also works in a terminal. If the source
file has not changed, `extract` exits with code 99 and Airflow skips the rest.

Set AQ_PROJECT to this repository's folder and AQ_PYTHON to the Python that has
the project's requirements installed. (dbt and Airflow need different library
versions, so they live in separate environments.)
"""

import os
from datetime import datetime, timedelta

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
    schedule="0 6 * * *",
    start_date=datetime(2027, 1, 1),
    catchup=False,
    max_active_runs=1,
    default_args={"retries": 2, "retry_delay": timedelta(minutes=5)},
    tags=["air-quality"],
):
    step("extract", skip_on_exit_code=99) >> step("load") >> step("transform") >> step("report")
