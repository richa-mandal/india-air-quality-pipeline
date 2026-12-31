"""Step 1: download the source file, but only when it has changed."""

import json
import shutil
import sys
import urllib.error
import urllib.request

from . import config


def extract(url=None, force=False):
    """Download the source file. Returns True if there is new data to process.

    The server sends an ETag, a fingerprint of the file. We send the last one
    back, and if nothing has changed the server answers 304 and we stop early.
    """
    url = url or config.SOURCE_URL
    config.RAW_FILE.parent.mkdir(parents=True, exist_ok=True)
    state = {}
    if config.STATE_FILE.exists() and config.RAW_FILE.exists() and not force:
        state = json.loads(config.STATE_FILE.read_text())

    request = urllib.request.Request(url)
    if state.get("url") == url and state.get("etag"):
        request.add_header("If-None-Match", state["etag"])

    partial = config.RAW_FILE.with_suffix(".part")
    try:
        with urllib.request.urlopen(request, timeout=300) as response, open(partial, "wb") as out:
            shutil.copyfileobj(response, out)
            etag = response.headers.get("ETag")
    except urllib.error.HTTPError as error:
        if error.code == 304:
            print("extract: source has not changed")
            return False
        raise

    # Swap the file in only after a complete download, so a crash never leaves half a file.
    partial.replace(config.RAW_FILE)
    config.STATE_FILE.write_text(json.dumps({"url": url, "etag": etag}))
    print(f"extract: downloaded {config.RAW_FILE.stat().st_size / 1e6:.1f} MB")
    return True


NOTHING_NEW = 99      # exit code that tells Airflow to skip the remaining steps

if __name__ == "__main__":
    sys.exit(0 if extract() else NOTHING_NEW)
