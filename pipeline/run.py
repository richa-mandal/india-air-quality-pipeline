"""Run the whole pipeline on your own machine, without Airflow.

    python -m pipeline.run            # does nothing if there is no new data
    python -m pipeline.run --force    # run every step anyway
"""

import argparse
import time

from .bulletin import bulletin
from .extract import extract
from .load import load
from .publish import publish
from .report import report
from .transform import transform


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    new_station_file = extract(force=args.force)
    new_bulletins = bulletin()
    if not (new_station_file or new_bulletins or args.force):
        print("nothing to do")
        return
    for step in (load, transform, report, publish):
        start = time.time()
        step()
        print(f"{step.__name__}: finished in {time.time() - start:.1f} s")


if __name__ == "__main__":
    main()
