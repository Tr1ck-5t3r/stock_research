"""Read-only data access and shared cached datasets for the dashboard."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import streamlit as st

from src.analyze_indices import (
    PRIMARY_SOURCE,
    cross_source_comparison,
    coverage_report,
    indicators,
    latest_summary,
    quality_report,
)
from src.config import DATABASE_PATH, REPORT_DIR


def _readonly_connection(database_path: Path) -> sqlite3.Connection:
    """Open SQLite in read-only mode so the app cannot mutate canonical data."""
    uri = f"file:{database_path.resolve().as_posix()}?mode=ro"
    return sqlite3.connect(uri, uri=True, timeout=10)


@st.cache_data(ttl=180, show_spinner=False)
def load_dashboard_data(database_path: str | None = None) -> dict[str, pd.DataFrame]:
    """Load observations and derive the same metrics as the batch pipeline."""
    path = Path(database_path) if database_path else DATABASE_PATH
    if not path.exists():
        raise FileNotFoundError(
            f"Market database not found at {path}. Run `python -m src.run_daily --backfill` first."
        )
    try:
        with _readonly_connection(path) as connection:
            observations = pd.read_sql_query(
                "SELECT * FROM index_observations "
                "ORDER BY index_name, series_type, observation_date, source",
                connection,
                parse_dates=["observation_date"],
            )
            runs = pd.read_sql_query(
                "SELECT run_id, started_at_utc, finished_at_utc, status, message "
                "FROM run_log ORDER BY started_at_utc DESC LIMIT 20",
                connection,
            )
    except sqlite3.OperationalError as exc:
        raise RuntimeError(f"Could not read the research database: {exc}") from exc

    if observations.empty:
        raise ValueError("The market database has no observations yet. Run the collection pipeline first.")

    daily = indicators(observations)
    return {
        "observations": observations,
        "daily": daily,
        "summary": latest_summary(daily),
        "coverage": coverage_report(observations),
        "comparison": cross_source_comparison(observations),
        "quality": quality_report(observations),
        "runs": runs,
    }


def latest_market_date(data: dict[str, pd.DataFrame]) -> pd.Timestamp:
    primary = data["observations"].query("source == @PRIMARY_SOURCE")
    if primary.empty:
        return pd.NaT
    return pd.to_datetime(primary["observation_date"]).max()


def freshness_label(market_date: pd.Timestamp) -> tuple[str, str]:
    """Describe data age without treating weekends as stale market sessions."""
    if pd.isna(market_date):
        return "No official data", "error"
    today = pd.Timestamp.now(tz="Asia/Kolkata").date()
    observed = pd.Timestamp(market_date).date()
    if observed >= today:
        return "Current through latest available session", "success"
    age_days = (today - observed).days
    if age_days <= 4:
        return "Recent session data", "success"
    return f"Last official observation was {age_days} calendar days ago", "warning"


def latest_run(data: dict[str, pd.DataFrame]) -> pd.Series | None:
    runs = data["runs"]
    if runs.empty:
        return None
    return runs.iloc[0]


def format_percent(value: object, digits: int = 1) -> str:
    number = pd.to_numeric(value, errors="coerce")
    return "—" if pd.isna(number) else f"{number * 100:,.{digits}f}%"


def format_number(value: object, digits: int = 2) -> str:
    number = pd.to_numeric(value, errors="coerce")
    return "—" if pd.isna(number) else f"{number:,.{digits}f}"


def format_timestamp(value: object) -> str:
    parsed = pd.to_datetime(value, errors="coerce", utc=True)
    if pd.isna(parsed):
        return "—"
    return parsed.tz_convert("Asia/Kolkata").strftime("%d %b %Y, %I:%M %p IST")

