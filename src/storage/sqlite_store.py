"""SQLite canonical store for official index observations and secondary checks."""

from datetime import datetime, timezone
import sqlite3
from typing import Iterable

import pandas as pd

from src.config import DATABASE_PATH

SCHEMA = """
CREATE TABLE IF NOT EXISTS index_observations (
    index_name TEXT NOT NULL,
    observation_date TEXT NOT NULL,
    series_type TEXT NOT NULL CHECK (series_type IN ('PR', 'TRI')),
    source TEXT NOT NULL,
    open REAL,
    high REAL,
    low REAL,
    close REAL NOT NULL,
    volume REAL,
    source_url TEXT NOT NULL,
    retrieved_at_utc TEXT NOT NULL,
    raw_archive_path TEXT,
    PRIMARY KEY (index_name, observation_date, series_type, source)
);
CREATE INDEX IF NOT EXISTS idx_observations_date
    ON index_observations (observation_date, index_name, series_type);
CREATE TABLE IF NOT EXISTS legacy_imports (
    file_path TEXT PRIMARY KEY,
    imported_at_utc TEXT NOT NULL,
    rows_imported INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS run_log (
    run_id TEXT PRIMARY KEY,
    started_at_utc TEXT NOT NULL,
    finished_at_utc TEXT,
    status TEXT NOT NULL,
    message TEXT
);
"""


def connect() -> sqlite3.Connection:
    DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DATABASE_PATH, timeout=30)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA journal_mode=WAL")
    connection.execute("PRAGMA foreign_keys=ON")
    connection.executescript(SCHEMA)
    return connection


def upsert_observations(frame: pd.DataFrame) -> int:
    if frame.empty:
        return 0
    columns = [
        "index_name", "observation_date", "series_type", "source", "open", "high",
        "low", "close", "volume", "source_url", "retrieved_at_utc", "raw_archive_path",
    ]
    records = []
    for row in frame.to_dict("records"):
        records.append(tuple(None if pd.isna(row.get(column)) else row.get(column) for column in columns))
    sql = f"""
        INSERT INTO index_observations ({', '.join(columns)})
        VALUES ({', '.join('?' for _ in columns)})
        ON CONFLICT(index_name, observation_date, series_type, source) DO UPDATE SET
            open=excluded.open, high=excluded.high, low=excluded.low, close=excluded.close,
            volume=excluded.volume, source_url=excluded.source_url,
            retrieved_at_utc=excluded.retrieved_at_utc, raw_archive_path=excluded.raw_archive_path
    """
    with connect() as connection:
        connection.executemany(sql, records)
    return len(records)


def latest_observation_date(index_name: str, series_type: str, source: str = "nifty_indices") -> str | None:
    with connect() as connection:
        row = connection.execute(
            "SELECT MAX(observation_date) AS latest FROM index_observations "
            "WHERE index_name=? AND series_type=? AND source=?",
            (index_name, series_type, source),
        ).fetchone()
    return row["latest"] if row else None


def load_observations(source: str | None = None) -> pd.DataFrame:
    sql = "SELECT * FROM index_observations"
    params: tuple = ()
    if source:
        sql += " WHERE source=?"
        params = (source,)
    sql += " ORDER BY index_name, series_type, observation_date, source"
    with connect() as connection:
        return pd.read_sql_query(sql, connection, params=params, parse_dates=["observation_date"])


def record_run(run_id: str, status: str, message: str = "", started_at: str | None = None) -> None:
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with connect() as connection:
        connection.execute(
            "INSERT OR REPLACE INTO run_log(run_id, started_at_utc, finished_at_utc, status, message) "
            "VALUES (?, ?, ?, ?, ?)",
            (run_id, started_at or now, now, status, message),
        )


def backup_database(destination) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(DATABASE_PATH, timeout=30) as source, sqlite3.connect(destination) as target:
        source.backup(target)


def import_legacy_csvs() -> int:
    """Import the original Yahoo CSVs once without modifying them."""
    from src.config import INDEX_SYMBOLS, RAW_DIR

    total = 0
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    for index_name in INDEX_SYMBOLS:
        path = RAW_DIR / f"{index_name.lower().replace(' ', '_')}.csv"
        if not path.exists():
            continue
        resolved = str(path.resolve())
        with connect() as connection:
            done = connection.execute("SELECT 1 FROM legacy_imports WHERE file_path=?", (resolved,)).fetchone()
        if done:
            continue
        old = pd.read_csv(path, parse_dates=["Date"])
        if old.empty:
            imported = 0
        else:
            ticker = INDEX_SYMBOLS[index_name]
            old["observation_date"] = pd.to_datetime(old["Date"]).dt.strftime("%Y-%m-%d")
            if "RetrievedAtUTC" in old:
                retrieved = old["RetrievedAtUTC"].fillna(
                    datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat(timespec="seconds")
                )
            else:
                # The legacy export had no per-row timestamp; retain its file
                # modification time as a clearly approximate retrieval time.
                retrieved = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat(timespec="seconds")
            frame = pd.DataFrame({
                "index_name": index_name,
                "observation_date": old["observation_date"],
                "series_type": "PR",
                "source": "yahoo_finance",
                "open": old.get("Open"),
                "high": old.get("High"),
                "low": old.get("Low"),
                "close": pd.to_numeric(old["Close"], errors="coerce"),
                "volume": pd.to_numeric(old.get("Volume"), errors="coerce"),
                "source_url": f"https://finance.yahoo.com/quote/{ticker}/",
                "retrieved_at_utc": retrieved,
                "raw_archive_path": str(path.relative_to(path.parents[1])),
            }).dropna(subset=["close"])
            imported = upsert_observations(frame)
        with connect() as connection:
            connection.execute(
                "INSERT OR REPLACE INTO legacy_imports(file_path, imported_at_utc, rows_imported) VALUES (?, ?, ?)",
                (resolved, now, imported),
            )
        total += imported
    return total
