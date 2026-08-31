"""
clean.py — Flatten and clean raw OCM NSW JSON into two analysis-ready CSVs.

Produces:
  data/processed/stations.csv    (one row per charging station)
  data/processed/connections.csv (one row per connector, foreign-keyed to stations)

Usage:
  python clean.py
  python clean.py --input data/raw/ocm_NSW_20260620_143000.json
"""

import argparse
import json
import logging
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)s  %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
log = logging.getLogger(__name__)

RAW_DIR = Path("data/raw")
PROCESSED_DIR = Path("data/processed")

TODAY = datetime.now(timezone.utc).replace(tzinfo=None)

NSW_ALIASES = {"nsw", "new south wales"}


# ---------------------------------------------------------------------------
# Load
# ---------------------------------------------------------------------------

def load_raw(path: Path) -> list[dict]:
    log.info("Loading %s", path)
    with open(path, encoding="utf-8") as f:
        records = json.load(f)
    log.info("Loaded %d records", len(records))
    return records


def _latest_raw() -> Path:
    files = sorted(RAW_DIR.glob("ocm_NSW_*.json"))
    if not files:
        log.critical("No ocm_NSW_*.json files found in %s", RAW_DIR)
        sys.exit(1)
    return files[-1]


# ---------------------------------------------------------------------------
# Flatten
# ---------------------------------------------------------------------------

def flatten_stations(records: list[dict]) -> pd.DataFrame:
    """Extract one row per POI station from raw records."""
    rows = []
    for rec in records:
        addr = rec.get("AddressInfo") or {}
        country = addr.get("Country") or {}
        op = rec.get("OperatorInfo") or {}
        usage = rec.get("UsageType") or {}
        status = rec.get("StatusType") or {}
        conns = rec.get("Connections") or []

        power_values = [
            c["PowerKW"] for c in conns
            if c.get("PowerKW") is not None and c["PowerKW"] > 0
        ]

        rows.append({
            "station_id":          rec.get("ID"),
            "name":                addr.get("Title"),
            "address":             addr.get("AddressLine1"),
            "town":                addr.get("Town"),
            "state":               addr.get("StateOrProvince"),
            "postcode":            addr.get("Postcode"),
            "country":             country.get("ISOCode"),
            "latitude":            addr.get("Latitude"),
            "longitude":           addr.get("Longitude"),
            "operator_name":       op.get("Title"),
            "usage_type":          usage.get("Title"),
            "status_type":         status.get("Title"),
            "is_operational":      status.get("IsOperational"),
            "num_connectors":      len(conns),
            "max_power_kw":        max(power_values) if power_values else None,
            "date_created":        rec.get("DateCreated"),
            "date_last_verified":  rec.get("DateLastStatusUpdate"),
            "data_quality_level":  rec.get("DataQualityLevel"),
        })
    return pd.DataFrame(rows)


def flatten_connections(records: list[dict]) -> pd.DataFrame:
    """Explode Connections list — one row per connector."""
    rows = []
    for rec in records:
        station_id = rec.get("ID")
        for conn in rec.get("Connections") or []:
            ct = conn.get("ConnectionType") or {}
            cur = conn.get("CurrentType") or {}
            st = conn.get("StatusType") or {}
            power_kw = conn.get("PowerKW")
            if power_kw is not None and power_kw <= 0:
                power_kw = None

            rows.append({
                "station_id":         station_id,
                "connection_id":      conn.get("ID"),
                "connection_type":    ct.get("Title"),
                "power_kw":           power_kw,
                "current_type":       cur.get("Title"),
                "quantity":           conn.get("Quantity"),
                "connection_status":  st.get("Title"),
            })
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Derive
# ---------------------------------------------------------------------------

def derive_speed_tier(power_kw) -> str:
    """Bin power_kw into a human-readable speed tier."""
    try:
        kw = float(power_kw)
    except (TypeError, ValueError):
        return "Unknown"
    if pd.isna(kw):
        return "Unknown"
    if kw < 22:
        return "Slow"
    if kw < 50:
        return "Fast"
    if kw < 150:
        return "Rapid"
    return "Ultra-Rapid"


# ---------------------------------------------------------------------------
# Clean
# ---------------------------------------------------------------------------

def _strip_str_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Strip leading/trailing whitespace from all string-valued object columns."""
    for col in df.columns:
        if df[col].dtype == "object":
            try:
                df[col] = df[col].str.strip()
            except AttributeError:
                # Column is object dtype but holds non-string values (e.g. bool + None)
                pass
    return df


def _normalise_state(val) -> str:
    """Collapse all NSW variants to the canonical 'NSW'."""
    if pd.isna(val):
        return val
    cleaned = re.sub(r"[^\w\s]", "", str(val)).strip().lower()
    if cleaned in NSW_ALIASES:
        return "NSW"
    return val  # leave non-NSW values as-is (shouldn't reach here post-filter)


def clean_stations(df: pd.DataFrame) -> pd.DataFrame:
    raw_count = len(df)

    # --- duplicates ---
    dupes = df.duplicated(subset="station_id", keep="first").sum()
    if dupes:
        log.info("Dropping %d duplicate station_id rows", dupes)
    df = df.drop_duplicates(subset="station_id", keep="first")

    # --- missing coordinates ---
    missing_coords = df["latitude"].isna() | df["longitude"].isna()
    n_missing = missing_coords.sum()
    if n_missing:
        log.info("Dropping %d stations with missing lat/lon", n_missing)
    df = df[~missing_coords].copy()

    # --- string whitespace ---
    df = _strip_str_columns(df)

    # --- state normalisation ---
    df["state"] = df["state"].apply(_normalise_state)

    # --- postcode as string ---
    df["postcode"] = df["postcode"].astype("string")

    # --- null-fill categoricals ---
    for col in ("operator_name", "usage_type", "status_type"):
        df[col] = df[col].fillna("Unknown")

    # --- is_operational boolean ---
    df["is_operational"] = df["is_operational"].fillna(False).astype(bool)

    # --- max_power_kw: coerce numeric, zero/negative -> null ---
    df["max_power_kw"] = pd.to_numeric(df["max_power_kw"], errors="coerce")
    df.loc[df["max_power_kw"] <= 0, "max_power_kw"] = None

    # --- parse datetimes ---
    df["date_created"] = pd.to_datetime(df["date_created"], utc=True, errors="coerce").dt.tz_localize(None)
    df["date_last_verified"] = pd.to_datetime(df["date_last_verified"], utc=True, errors="coerce").dt.tz_localize(None)

    # --- days since update ---
    df["days_since_update"] = (TODAY - df["date_last_verified"]).dt.days
    df.loc[df["date_last_verified"].isna(), "days_since_update"] = None

    log.info("Stations: %d in -> %d out (%d dropped total)", raw_count, len(df), raw_count - len(df))
    return df


def clean_connections(df: pd.DataFrame) -> pd.DataFrame:
    df = _strip_str_columns(df)

    # --- null-fill categoricals ---
    for col in ("connection_type", "current_type", "connection_status"):
        df[col] = df[col].fillna("Unknown")

    # --- quantity default 1 ---
    df["quantity"] = pd.to_numeric(df["quantity"], errors="coerce").fillna(1).astype(int)

    # --- power_kw: already zeroes-cleaned in flatten; coerce to numeric ---
    df["power_kw"] = pd.to_numeric(df["power_kw"], errors="coerce")
    df.loc[df["power_kw"] <= 0, "power_kw"] = None

    # --- speed tier ---
    df["speed_tier"] = df["power_kw"].apply(derive_speed_tier)

    return df


# ---------------------------------------------------------------------------
# Summary
# ---------------------------------------------------------------------------

def print_summary(stations: pd.DataFrame, connections: pd.DataFrame) -> None:
    total_in = len(stations) + stations["station_id"].isna().sum()  # already filtered

    pct_missing_op = (stations["operator_name"] == "Unknown").mean() * 100
    pct_missing_power = stations["max_power_kw"].isna().mean() * 100
    pct_stale = (stations["days_since_update"] > 180).mean() * 100
    date_min = stations["date_created"].min()
    date_max = stations["date_created"].max()

    print("\n" + "=" * 55)
    print("  Data Quality Summary")
    print("=" * 55)
    print(f"  Stations in (post NSW filter):  {total_in}")
    print(f"  Stations out (clean):           {len(stations)}")
    print(f"  Connectors (connections.csv):   {len(connections)}")
    print(f"  % missing operator:             {pct_missing_op:.1f}%")
    print(f"  % missing max_power_kw:         {pct_missing_power:.1f}%")
    print(f"  % stale (>180 days):            {pct_stale:.1f}%")
    print(f"  date_created range:             {date_min:%Y-%m-%d} -> {date_max:%Y-%m-%d}")
    print("=" * 55 + "\n")


# ---------------------------------------------------------------------------
# Save
# ---------------------------------------------------------------------------

def save_outputs(stations: pd.DataFrame, connections: pd.DataFrame) -> None:
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

    stations_path = PROCESSED_DIR / "stations.csv"
    connections_path = PROCESSED_DIR / "connections.csv"

    stations.to_csv(stations_path, index=False)
    connections.to_csv(connections_path, index=False)

    log.info("Saved %d stations -> %s", len(stations), stations_path)
    log.info("Saved %d connections -> %s", len(connections), connections_path)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(
        description="Flatten and clean raw OCM NSW JSON into stations and connections CSVs."
    )
    parser.add_argument(
        "--input",
        type=Path,
        default=None,
        help="Path to a specific ocm_NSW_*.json file (default: latest in data/raw/).",
    )
    args = parser.parse_args()

    input_path = args.input if args.input else _latest_raw()
    records = load_raw(input_path)

    stations_raw = flatten_stations(records)
    connections_raw = flatten_connections(records)

    stations = clean_stations(stations_raw)
    connections = clean_connections(connections_raw)

    # Drop connections for stations that were removed during cleaning
    valid_ids = set(stations["station_id"])
    connections = connections[connections["station_id"].isin(valid_ids)].copy()

    print_summary(stations, connections)
    save_outputs(stations, connections)


if __name__ == "__main__":
    main()
