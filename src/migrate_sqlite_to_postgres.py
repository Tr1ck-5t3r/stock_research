"""Copy the existing SQLite research store into Neon Postgres, idempotently."""

import argparse
import sqlite3
from pathlib import Path
from typing import Any

import pandas as pd
from dotenv import load_dotenv

from src.config import BASE_DIR, LEGACY_SQLITE_PATH
from src.storage.postgres_store import connect, ensure_schema, upsert_records


def _batches(cursor: sqlite3.Cursor, size: int):
    while batch := cursor.fetchmany(size):
        yield batch


def migrate(source: Path, *, batch_size: int = 1000) -> tuple[int, int]:
    if not source.exists():
        raise FileNotFoundError(f"SQLite migration source not found: {source}")
    load_dotenv(BASE_DIR / ".env", override=False)
    ensure_schema()

    sqlite_uri = f"file:{source.resolve().as_posix()}?mode=ro"
    source_connection = sqlite3.connect(sqlite_uri, uri=True)
    source_connection.row_factory = sqlite3.Row
    observation_count = run_count = 0
    try:
        observation_cursor = source_connection.execute(
            "SELECT index_name, observation_date, series_type, source, open, high, low, close, "
            "volume, source_url, retrieved_at_utc, raw_archive_path "
            "FROM index_observations ORDER BY index_name, observation_date, series_type, source"
        )
        columns = [description[0] for description in observation_cursor.description]
        with connect(unpooled=True) as target:
            for batch in _batches(observation_cursor, batch_size):
                records: list[dict[str, Any]] = []
                for row in batch:
                    record = dict(zip(columns, row))
                    record["observation_date"] = pd.Timestamp(record["observation_date"]).date()
                    record["retrieved_at_utc"] = pd.Timestamp(record["retrieved_at_utc"]).to_pydatetime()
                    records.append(record)
                observation_count += upsert_records(target, records)

            run_cursor = source_connection.execute(
                "SELECT run_id, started_at_utc, finished_at_utc, status, message FROM run_log"
            )
            run_rows = run_cursor.fetchall()
            for row in run_rows:
                target.run(
                    "INSERT INTO run_log(run_id, started_at_utc, finished_at_utc, status, message) "
                    "VALUES (:run_id, CAST(:started AS timestamptz), CAST(:finished AS timestamptz), :status, :message) "
                    "ON CONFLICT (run_id) DO NOTHING",
                    run_id=row["run_id"],
                    started=row["started_at_utc"],
                    finished=row["finished_at_utc"],
                    status=row["status"],
                    message=row["message"],
                )
            run_count = len(run_rows)
    finally:
        source_connection.close()

    with connect(unpooled=True) as target:
        actual_observations = target.run("SELECT COUNT(*) FROM index_observations")[0][0]
        actual_runs = target.run("SELECT COUNT(*) FROM run_log")[0][0]
    if actual_observations < observation_count or actual_runs < run_count:
        raise RuntimeError("Post-migration row counts are inconsistent with the copied SQLite rows.")
    print(f"Copied/upserted {observation_count:,} SQLite observations and {run_count:,} run records.")
    print(f"Postgres now contains {actual_observations:,} observations and {actual_runs:,} run records.")
    return actual_observations, actual_runs


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=LEGACY_SQLITE_PATH, help="SQLite file to migrate (read-only).")
    parser.add_argument("--batch-size", type=int, default=1000)
    args = parser.parse_args()
    migrate(args.source, batch_size=args.batch_size)


if __name__ == "__main__":
    main()
