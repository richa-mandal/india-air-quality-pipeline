"""Step 3: run dbt, which builds the tables and tests them."""

import os
import subprocess
import sys
from pathlib import Path

from . import config


def transform():
    """Run `dbt build`. A failed data test stops the pipeline with an error."""
    dbt = Path(sys.executable).parent / "dbt"
    command = [str(dbt) if dbt.exists() else "dbt", "build", "--full-refresh", "--profiles-dir", "."]
    env = {**os.environ, "AQ_WAREHOUSE": str(config.WAREHOUSE)}
    subprocess.run(command, cwd=config.DBT_DIR, env=env, check=True)


if __name__ == "__main__":
    transform()
