"""
extract.py — Pull EV charging station data from Open Charge Map API for NSW, Australia.

Usage:
    python extract.py
    python extract.py --maxresults 1000
"""

import argparse
import csv
import json
import logging
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path

import requests
from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)s  %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
log = logging.getLogger(__name__)

BASE_URL = "https://api.openchargemap.io/v3/poi/"
RAW_DIR = Path("data/raw")

# NSW bounding box — OCM requires (lat,lon),(lat,lon) with parentheses
NSW_BBOX = "(-37.5,140.9),(-28.1,153.7)"

NSW_NAMES = {"nsw", "new south wales"}


def build_params(api_key: str, maxresults: int) -> dict:
    return {
        "boundingbox": NSW_BBOX,
        "maxresults": maxresults,
        "compact": "false",
        "output": "json",
        "key": api_key,
    }


def fetch_pois(params: dict, retries: int = 3) -> list:
    """
    Fetch POIs from the OCM API with exponential backoff on failure.
    Raises SystemExit if all retries are exhausted.
    """
    backoff_seconds = [2, 4, 8]

    for attempt in range(1, retries + 1):
        try:
            log.info("Requesting OCM API (attempt %d/%d)…", attempt, retries)
            response = requests.get(BASE_URL, params=params, timeout=60)

            if response.status_code != 200:
                raise requests.HTTPError(
                    f"HTTP {response.status_code}: {response.text[:200]}"
                )

            data = response.json()
            log.info("Received %d records from API.", len(data))
            return data

        except (requests.ConnectionError, requests.Timeout, requests.HTTPError) as exc:
            log.error("Request failed on attempt %d: %s", attempt, exc)
            if attempt < retries:
                wait = backoff_seconds[attempt - 1]
                log.info("Retrying in %ds…", wait)
                time.sleep(wait)
            else:
                log.critical("All %d attempts failed. Exiting.", retries)
                sys.exit(1)


def filter_nsw(records: list) -> tuple[list, int]:
    """
    Keep only records whose AddressInfo.StateOrProvince is NSW or New South Wales.
    Returns (filtered_records, dropped_count).
    """
    kept = []
    dropped = 0

    for rec in records:
        address = rec.get("AddressInfo") or {}
        raw = address.get("StateOrProvince") or ""
        # Strip invisible Unicode formatting chars (e.g. U+200E LTR mark) then normalise
        state = re.sub(r"[^\w\s]", "", raw).strip().lower()
        if state in NSW_NAMES:
            kept.append(rec)
        else:
            dropped += 1

    if dropped:
        log.info(
            "State filter: kept %d NSW records, dropped %d non-NSW records.",
            len(kept),
            dropped,
        )
    else:
        log.info("State filter: all %d records are within NSW.", len(kept))

    return kept, dropped


def save_raw(records: list, timestamp: str) -> Path:
    """Write records to a timestamped JSON file under data/raw/."""
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    filename = RAW_DIR / f"ocm_NSW_{timestamp}.json"
    filename.write_text(json.dumps(records, indent=2, ensure_ascii=False), encoding="utf-8")
    log.info("Saved %d records to %s", len(records), filename)
    return filename


def log_extraction(
    timestamp: str,
    maxresults: int,
    raw_count: int,
    nsw_count: int,
    dropped: int,
    filename: Path,
) -> None:
    """Append a row to data/raw/extraction_log.csv and echo it to the log."""
    log_file = RAW_DIR / "extraction_log.csv"
    write_header = not log_file.exists()

    row = {
        "timestamp": timestamp,
        "maxresults": maxresults,
        "raw_record_count": raw_count,
        "nsw_record_count": nsw_count,
        "dropped_non_nsw": dropped,
        "filename": str(filename),
    }

    with log_file.open("a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(row.keys()))
        if write_header:
            writer.writeheader()
        writer.writerow(row)

    log.info(
        "Extraction log — timestamp=%s | raw=%d | nsw=%d | dropped=%d | file=%s",
        row["timestamp"],
        raw_count,
        nsw_count,
        dropped,
        filename.name,
    )


def main():
    parser = argparse.ArgumentParser(
        description="Extract NSW EV charging station data from Open Charge Map."
    )
    parser.add_argument(
        "--maxresults",
        type=int,
        default=5000,
        help="Maximum number of POI records to request (default: 5000).",
    )
    args = parser.parse_args()

    api_key = os.getenv("OCM_API_KEY")
    if not api_key:
        log.critical("OCM_API_KEY is not set. Add it to your .env file.")
        sys.exit(1)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    params = build_params(api_key, args.maxresults)
    raw_records = fetch_pois(params)
    nsw_records, dropped = filter_nsw(raw_records)
    output_path = save_raw(nsw_records, timestamp)
    log_extraction(
        timestamp=timestamp,
        maxresults=args.maxresults,
        raw_count=len(raw_records),
        nsw_count=len(nsw_records),
        dropped=dropped,
        filename=output_path,
    )


if __name__ == "__main__":
    main()
