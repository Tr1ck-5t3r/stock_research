"""Postgres-backed canonical store used by collection, analysis and dashboard."""

from __future__ import annotations

from contextlib import contextmanager
from datetime import date
from typing import Any, Iterator
from urllib.parse import parse_qs, unquote, urlsplit
import os
import ssl

import pandas as pd
import pg8000.native
from dotenv import load_dotenv

from src.config import BASE_DIR


OBSERVATION_COLUMNS = (
    "index_name", "observation_date", "series_type", "source", "open", "high", "low",
    "close", "volume", "source_url", "retrieved_at_utc", "raw_archive_path",
)
UPSERT_SQL = """INSERT INTO index_observations (
    index_name, observation_date, series_type, source, open, high, low, close,
    volume, source_url, retrieved_at_utc, raw_archive_path
) VALUES (
    :index_name, :observation_date, :series_type, :source, :open, :high, :low,
    :close, :volume, :source_url, :retrieved_at_utc, :raw_archive_path
)
ON CONFLICT (index_name, observation_date, series_type, source) DO UPDATE SET
    open = EXCLUDED.open,
    high = EXCLUDED.high,
    low = EXCLUDED.low,
    close = EXCLUDED.close,
    volume = EXCLUDED.volume,
    source_url = EXCLUDED.source_url,
    retrieved_at_utc = EXCLUDED.retrieved_at_utc,
    raw_archive_path = EXCLUDED.raw_archive_path"""


def load_project_environment() -> None:
    """Load local config without overriding host-provided deployment variables."""
    load_dotenv(BASE_DIR / ".env", override=False)


def _connection_parameters(url: str) -> dict[str, Any]:
    parts = urlsplit(url)
    if parts.scheme not in {"postgres", "postgresql"}:
        raise ValueError("DATABASE_URL must be a PostgreSQL URI.")
    query = parse_qs(parts.query)
    sslmode = query.get("sslmode", ["require"])[0].lower()
    if sslmode not in {"require", "verify-ca", "verify-full"}:
        raise ValueError("Neon Postgres connections must require TLS (sslmode=require or stricter).")
    if not parts.hostname or not parts.username or not parts.path.strip("/"):
        raise ValueError("DATABASE_URL must include a host, username and database name.")
    return {
        "user": unquote(parts.username),
        "host": parts.hostname,
        "database": unquote(parts.path.lstrip("/")),
        "port": parts.port or 5432,
        "password": unquote(parts.password or ""),
        "ssl_context": ssl.create_default_context(),
        "timeout": 15,
        "application_name": "nifty-stock-research",
    }


@contextmanager
def connect(database_url: str | None = None, *, unpooled: bool = False) -> Iterator[pg8000.native.Connection]:
    """Open a short-lived Python connection; Neon pooler is used for normal traffic."""
    load_project_environment()
    env_key = "DATABASE_URL_UNPOOLED" if unpooled else "DATABASE_URL"
    url = database_url or os.getenv(env_key)
    if not url:
        raise RuntimeError(f"{env_key} is missing. Run `neon env pull` or set it in the deployment environment.")
    connection = pg8000.native.Connection(**_connection_parameters(url))
    try:
        yield connection
        connection.run("COMMIT")
    except Exception:
        connection.run("ROLLBACK")
        raise
    finally:
        connection.close()


def ensure_schema(database_url: str | None = None) -> None:
    """Apply the checked-in initial schema using the direct migration connection."""
    schema_path = BASE_DIR / "src" / "storage" / "schema.sql"
    statements = [part.strip() for part in schema_path.read_text(encoding="utf-8").split(";") if part.strip()]
    with connect(database_url, unpooled=database_url is None) as connection:
        for statement in statements:
            connection.run(statement)
        connection.run(
            "INSERT INTO schema_migrations(version) VALUES (:version) ON CONFLICT (version) DO NOTHING",
            version="001_initial",
        )


def _clean_value(value: Any) -> Any:
    if value is None or pd.isna(value):
        return None
    return value


def upsert_records(connection: pg8000.native.Connection, records: list[dict[str, Any]], batch_size: int = 500) -> int:
    """Write rows in bounded multi-value statements to reduce Neon round trips."""
    count = 0
    for offset in range(0, len(records), batch_size):
        batch = records[offset:offset + batch_size]
        parameters: dict[str, Any] = {}
        value_groups = []
        for row_number, record in enumerate(batch):
            placeholders = []
            for column in OBSERVATION_COLUMNS:
                parameter = f"r{row_number}_{column}"
                placeholders.append(f":{parameter}")
                parameters[parameter] = record.get(column)
            value_groups.append("(" + ", ".join(placeholders) + ")")
        sql = UPSERT_SQL.replace(
            "VALUES (\n    :index_name, :observation_date, :series_type, :source, :open, :high, :low,\n    :close, :volume, :source_url, :retrieved_at_utc, :raw_archive_path\n)",
            "VALUES " + ", ".join(value_groups),
        )
        connection.run(sql, **parameters)
        count += len(batch)
    return count


def upsert_observations(frame: pd.DataFrame, *, database_url: str | None = None) -> int:
    if frame.empty:
        return 0
    missing = set(OBSERVATION_COLUMNS) - set(frame.columns)
    if missing:
        raise ValueError(f"Observation frame is missing columns: {', '.join(sorted(missing))}")

    records = []
    for row in frame.to_dict("records"):
        record = {column: row.get(column) for column in OBSERVATION_COLUMNS}
        record["observation_date"] = pd.Timestamp(record["observation_date"]).date()
        if record["retrieved_at_utc"] is not None:
            record["retrieved_at_utc"] = pd.Timestamp(record["retrieved_at_utc"]).to_pydatetime()
        for column in ("open", "high", "low", "close", "volume", "source_url", "raw_archive_path"):
            record[column] = _clean_value(record[column])
        records.append(record)

    with connect(database_url) as connection:
        upsert_records(connection, records)
    return len(records)


def latest_observation_date(
    index_name: str,
    series_type: str,
    source: str = "nifty_indices",
    *,
    database_url: str | None = None,
) -> str | None:
    with connect(database_url) as connection:
        rows = connection.run(
            "SELECT MAX(observation_date) AS latest FROM index_observations "
            "WHERE index_name=:index_name AND series_type=:series_type AND source=:source",
            index_name=index_name,
            series_type=series_type,
            source=source,
        )
    latest = rows[0][0] if rows else None
    return latest.isoformat() if isinstance(latest, date) else (str(latest) if latest else None)


def database_has_observations(*, database_url: str | None = None) -> bool:
    with connect(database_url) as connection:
        rows = connection.run("SELECT EXISTS(SELECT 1 FROM index_observations)")
    return bool(rows and rows[0][0])


def load_observations(source: str | None = None, *, database_url: str | None = None) -> pd.DataFrame:
    query = "SELECT " + ", ".join(OBSERVATION_COLUMNS) + " FROM index_observations"
    params: dict[str, Any] = {}
    if source:
        query += " WHERE source=:source"
        params["source"] = source
    query += " ORDER BY index_name, series_type, observation_date, source"
    with connect(database_url) as connection:
        rows = connection.run(query, **params)
    frame = pd.DataFrame(rows, columns=OBSERVATION_COLUMNS)
    if not frame.empty:
        frame["observation_date"] = pd.to_datetime(frame["observation_date"])
        frame["retrieved_at_utc"] = pd.to_datetime(frame["retrieved_at_utc"], utc=True)
    return frame


def record_run(
    run_id: str,
    status: str,
    message: str = "",
    started_at: str | None = None,
    *,
    database_url: str | None = None,
) -> None:
    with connect(database_url) as connection:
        connection.run(
            "INSERT INTO run_log(run_id, started_at_utc, finished_at_utc, status, message) "
            "VALUES (:run_id, COALESCE(CAST(:started_at AS timestamptz), NOW()), NOW(), :status, :message) "
            "ON CONFLICT (run_id) DO UPDATE SET finished_at_utc=NOW(), status=EXCLUDED.status, message=EXCLUDED.message",
            run_id=run_id,
            started_at=started_at,
            status=status,
            message=message,
        )

