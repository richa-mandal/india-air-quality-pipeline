"""Step 1b: get CPCB's official daily bulletin and keep its figures.

Every day after 4 pm CPCB publishes a PDF with the AQI of about 280 cities.
This step reads the table in the PDF and saves the figures (not the PDF) as
bulletins/<year>/<day>.csv. It only asks for days that have no file yet, so if
a run is missed or a file is broken, the next run tries those days again.
"""

import base64
import csv
import io
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from http.client import HTTPException
from zoneinfo import ZoneInfo

import pdfplumber

from . import config

COLUMNS = ["date", "city", "aqi", "category", "pollutants", "stations_reporting", "stations_total"]
NOTHING_NEW = 99      # exit code that tells Airflow to skip the remaining steps


class BulletinError(Exception):
    """The bulletin does not look the way we expect, so its numbers can't be trusted."""


def file_for(day):
    return config.BULLETINS / str(day.year) / f"{day}.csv"


def missing_days(today):
    """Every day from the first bulletin until today that has no file yet."""
    days = (today - config.FIRST_BULLETIN).days + 1
    every_day = (config.FIRST_BULLETIN + timedelta(n) for n in range(days))
    return [day for day in every_day if not file_for(day).exists()]


def download(day, tries=3, wait=10):
    """Return the PDF of one day, or None if CPCB has not published it."""
    name = f"daily_aqi_bulletin/AQI_Bulletin_{day:%Y%m%d}.pdf"
    code = base64.b64encode(name.encode()).decode()      # the website wants the name in base64
    url = config.BULLETIN_URL + urllib.parse.quote(code)
    for attempt in range(1, tries + 1):
        try:
            with urllib.request.urlopen(url, timeout=60) as response:
                return response.read()
        except urllib.error.HTTPError as error:
            if error.code in (403, 404):                 # the website's answer for "no such file"
                return None
            if attempt == tries:
                raise BulletinError(f"{day}: the website answered with an error ({error})")
        except (OSError, HTTPException):                 # no answer, or the connection broke
            if attempt == tries:
                raise
        time.sleep(wait * attempt)


def read_pollutants(cell):
    """'PM , O' above '2.5 3' becomes 'PM2.5 O3'. The PDF prints small numbers on their own line."""
    names, _, numbers = cell.partition("\n")
    numbers = iter(numbers.split())
    complete = lambda name: name == "CO" or name[-1].isdigit()
    return " ".join(
        name if complete(name) else name + next(numbers, "?")
        for name in re.findall(r"[A-Z]+\d*", names)
    )


def parse_rows(rows, day):
    """Turn the cells of the table into records, and check that no city is missing."""
    records = []
    for number, (serial, city, category, aqi, pollutants, stations) in enumerate(rows, start=1):
        if int(serial) != number:
            raise BulletinError(f"{day}: expected row {number} but found row {serial}")
        reporting, total = stations.split("/")
        if not 0 <= int(aqi) <= 500 or int(reporting) < 1:
            raise BulletinError(f"{day}: impossible numbers for {city}: AQI {aqi}, stations {stations}")
        records.append({
            "date": day,
            "city": " ".join(city.split()).title(),      # CPCB writes "greater noida" on some days
            "aqi": int(aqi),
            "category": " ".join(category.split()),
            "pollutants": read_pollutants(pollutants or ""),
            "stations_reporting": int(reporting),
            "stations_total": int(total),
        })
    if not records:
        raise BulletinError(f"{day}: no table found")
    return records


def read_pdf(content, day):
    """Read the table that runs over all pages of the PDF."""
    if not content.startswith(b"%PDF"):
        raise BulletinError(f"{day}: the website sent something that is not a PDF")
    with pdfplumber.open(io.BytesIO(content)) as pdf:
        if f"{day:%b %d, %Y}" not in pdf.pages[0].extract_text():
            raise BulletinError(f"{day}: the PDF is for another day")
        rows = [row for page in pdf.pages for table in page.extract_tables() for row in table]
    # Rows with a city start with a number. The others are headings and the colour key.
    return parse_rows([row for row in rows if (row[0] or "").strip().isdigit()], day)


def save(records, day):
    path = file_for(day)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as file:
        writer = csv.DictWriter(file, COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(records)


def bulletin(today=None, pause=0.5):
    """Save every bulletin we don't have yet. Returns how many were new."""
    today = today or datetime.now(ZoneInfo("Asia/Kolkata")).date()      # the date in India
    new = []
    for day in missing_days(today):
        try:
            content = download(day)
            if content:
                save(read_pdf(content, day), day)
                new.append(day)
        except (OSError, HTTPException) as error:        # the website is down: don't ask for more days
            print(f"bulletin: no answer from the website ({error!r})")
            break
        except Exception as error:                       # a bad file must not hold up the days after it
            print(f"bulletin: can't use the file of {day} ({error!r})")
        time.sleep(pause)                                # be polite to the website
    print(f"bulletin: {len(new)} new" + (f", the latest for {new[-1]}" if new else ""))
    return len(new)


if __name__ == "__main__":
    sys.exit(0 if bulletin() else NOTHING_NEW)
