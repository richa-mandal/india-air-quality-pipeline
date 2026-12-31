"""Run the whole pipeline on your own machine, without Airflow.

    python -m pipeline.run            # does nothing if the source has not changed
    python -m pipeline.run --force    # run every step anyway
"""

import argparse
import time

from .extract import extract
from .load import load
from .report import report
from .transform import transform


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    if not extract(force=args.force) and not args.force:
        print("nothing to do")
        return
    for step in (load, transform, report):
        start = time.time()
        step()
        print(f"{step.__name__}: finished in {time.time() - start:.1f} s")


if __name__ == "__main__":
    main()
