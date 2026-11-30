"""Analytics, SQLite snapshot persistence, and illustrative delay-risk calculation."""

import sqlite3
from pathlib import Path
from datetime import datetime, timezone
import pandas as pd

DB_PATH = Path(__file__).parent / "data" / "aviation_history.sqlite3"

EXPECTED_COLUMNS = [
    "icao24",
    "callsign",
    "origin_country",
    "latitude",
    "longitude",
    "altitude_m",
    "speed_kmh",
    "heading",
    "source",
]


def enrich_flights(df):
    """Add demonstration anomaly flags without inventing missing flight telemetry."""
    if df is None or df.empty:
        return pd.DataFrame(columns=EXPECTED_COLUMNS + ["anomaly_flag", "anomaly_reason"])

    df = df.copy()
    for col in EXPECTED_COLUMNS:
        if col not in df:
            df[col] = None

    df["anomaly_reason"] = ""
    alt_num = pd.to_numeric(df["altitude_m"], errors="coerce")
    spd_num = pd.to_numeric(df["speed_kmh"], errors="coerce")
    lat_num = pd.to_numeric(df["latitude"], errors="coerce")
    lon_num = pd.to_numeric(df["longitude"], errors="coerce")

    # Basic demonstration rules only; these flags are not safety judgments.
    low_alt_fast = (alt_num < 300) & (spd_num > 250)
    if "on_ground" in df:
        # Fast movement on the runway is normal, so skip grounded aircraft.
        low_alt_fast &= ~df["on_ground"].fillna(False).astype(bool)

    missing_coords = lat_num.isna() | lon_num.isna()
    df.loc[low_alt_fast, "anomaly_reason"] = "Low altitude + high speed (review data)"
    df.loc[~low_alt_fast & missing_coords, "anomaly_reason"] = "Missing coordinates"
    df["anomaly_flag"] = low_alt_fast | missing_coords
    return df


def airport_summary(df):
    """Return high-level traffic data quality and coverage counts."""
    if df is None or df.empty:
        return {"countries": 0, "with_coordinates": 0, "missing_updates": 0, "anomalies": 0}

    coord_cols = [c for c in ["latitude", "longitude"] if c in df]
    with_coords = int(df[coord_cols].dropna().shape[0]) if len(coord_cols) == 2 else 0
    check_cols = [c for c in ["latitude", "longitude", "altitude_m", "speed_kmh", "heading"] if c in df]
    missing_updates = int(df[check_cols].isna().any(axis=1).sum()) if check_cols else 0
    return {
        "countries": int(df["origin_country"].dropna().nunique()) if "origin_country" in df else 0,
        "with_coordinates": with_coords,
        "missing_updates": missing_updates,
        "anomalies": int(df["anomaly_flag"].sum()) if "anomaly_flag" in df else 0,
    }


def _sync_sqlite_columns(conn, table_name, columns):
    """Add any new DataFrame columns to an existing SQLite table without losing rows."""
    existing_info = conn.execute(f"PRAGMA table_info({table_name})").fetchall()
    if not existing_info:
        return
    existing_cols = {row[1] for row in existing_info}
    for col in columns:
        if col not in existing_cols:
            safe_col = str(col).replace('"', '""')
            conn.execute(f'ALTER TABLE {table_name} ADD COLUMN "{safe_col}" TEXT')


def save_snapshot(df, db_path=None):
    """Append a flight snapshot to SQLite. Returns True on success; never raises."""
    if df is None or df.empty:
        return False
    path = Path(db_path) if db_path else DB_PATH
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        out = df.copy()
        out["snapshot_time_utc"] = datetime.now(timezone.utc).isoformat()
        conn = sqlite3.connect(path)
        try:
            with conn:
                _sync_sqlite_columns(conn, "flight_snapshots", out.columns)
                out.to_sql("flight_snapshots", conn, if_exists="append", index=False)
        finally:
            conn.close()
        return True
    except Exception:
        return False


def load_history(limit=1000, db_path=None):
    """Load recent snapshot history, newest first."""
    path = Path(db_path) if db_path else DB_PATH
    if not path.exists():
        return pd.DataFrame()
    try:
        conn = sqlite3.connect(path)
        try:
            return pd.read_sql_query(
                "SELECT * FROM flight_snapshots ORDER BY snapshot_time_utc DESC LIMIT ?",
                conn,
                params=(int(limit),),
            )
        finally:
            conn.close()
    except Exception:
        return pd.DataFrame()


def simple_delay_risk(weather, congestion, schedule_pressure):
    """Illustrative heuristic, not a trained model or calibrated probability."""
    score = (0.4 * weather + 0.4 * congestion + 0.2 * schedule_pressure) / 10
    return max(0.0, min(1.0, score))
