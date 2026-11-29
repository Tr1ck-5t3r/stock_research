"""Read-only data access and shared cached datasets for the dashboard."""

from __future__ import annotations

import os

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
from src.config import BASE_DIR
from src.storage.postgres_store import connect, load_observations


@st.cache_data(ttl=180, show_spinner=False)
def load_dashboard_data() -> dict[str, pd.DataFrame]:
    """Load Neon/Postgres observations and derive the batch pipeline metrics."""
    from dotenv import load_dotenv

    load_dotenv(BASE_DIR / ".env", override=False)
    database_url = os.getenv("DATABASE_URL")
    try:
        database_url = st.secrets.get("DATABASE_URL") or database_url
    except Exception:
        # No Streamlit secrets file is expected during local development.
        pass
    if not database_url:
        raise RuntimeError("DATABASE_URL is missing. Set it in .env locally or in Streamlit secrets when hosted.")
    try:
        observations = load_observations(database_url=database_url)
        with connect(database_url) as connection:
            rows = connection.run(
                "SELECT run_id, started_at_utc, finished_at_utc, status, message "
                "FROM run_log ORDER BY started_at_utc DESC LIMIT 20"
            )
            macro_rows = connection.run(
                "SELECT indicator_id, observation_date, value, unit, source, source_url, "
                "retrieved_at_utc, raw_archive_path FROM macro_observations "
                "ORDER BY indicator_id, source, observation_date"
            )
        runs = pd.DataFrame.from_records(
            rows,
            columns=["run_id", "started_at_utc", "finished_at_utc", "status", "message"],
        )
        macro = pd.DataFrame.from_records(macro_rows, columns=[
            "indicator_id", "observation_date", "value", "unit", "source", "source_url",
            "retrieved_at_utc", "raw_archive_path",
        ])
        if not macro.empty:
            macro["observation_date"] = pd.to_datetime(macro["observation_date"])
            macro["retrieved_at_utc"] = pd.to_datetime(macro["retrieved_at_utc"], utc=True)
    except Exception as exc:
        raise RuntimeError(f"Could not read the Neon Postgres research database: {exc}") from exc

    if observations.empty:
        raise ValueError("The Postgres database has no observations yet. Run the SQLite migration first.")

    daily = indicators(observations)
    return {
        "observations": observations,
        "daily": daily,
        "summary": latest_summary(daily),
        "coverage": coverage_report(observations),
        "comparison": cross_source_comparison(observations),
        "quality": quality_report(observations),
        "runs": runs,
        "macro": macro,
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

