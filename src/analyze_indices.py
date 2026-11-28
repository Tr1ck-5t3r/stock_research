"""Build analytical Parquet, comparison CSVs, coverage and latest snapshots."""

from datetime import date, timedelta

import numpy as np
import pandas as pd

from src.config import (
    HISTORY_START_DATE,
    HOLIDAY_FILE,
    PROCESSED_DIR,
    REPORT_DIR,
    YAHOO_MISMATCH_WARNING_PCT,
)
from src.storage.postgres_store import load_observations

TRADING_DAYS = 252
PRIMARY_SOURCE = "nifty_indices"


def indicators(observations: pd.DataFrame) -> pd.DataFrame:
    primary = observations[observations["source"] == PRIMARY_SOURCE].copy()
    parts = []
    for (index_name, series_type), group in primary.groupby(["index_name", "series_type"], sort=True):
        group = group.sort_values("observation_date").copy()
        close = group["close"].astype(float)
        group["daily_return"] = close.pct_change(fill_method=None)
        group["return_1m"] = close.pct_change(21, fill_method=None)
        group["return_3m"] = close.pct_change(63, fill_method=None)
        group["return_1y"] = close.pct_change(TRADING_DAYS, fill_method=None)
        group["volatility_1y"] = group["daily_return"].rolling(TRADING_DAYS).std() * np.sqrt(TRADING_DAYS)
        group["sma_50"] = close.rolling(50).mean()
        group["sma_200"] = close.rolling(200).mean()
        group["drawdown"] = close / close.cummax() - 1
        group["drawdown_1y"] = close / close.rolling(TRADING_DAYS, min_periods=1).max() - 1
        group["price_vs_sma_50"] = close / group["sma_50"] - 1
        group["price_vs_sma_200"] = close / group["sma_200"] - 1
        group["index_name"] = index_name
        group["series_type"] = series_type
        parts.append(group)
    if not parts:
        raise RuntimeError("No official Nifty observations in Postgres; run python -m src.migrate_sqlite_to_postgres first.")
    result = pd.concat(parts, ignore_index=True)
    return result.sort_values(["index_name", "series_type", "observation_date"])


def latest_summary(daily: pd.DataFrame) -> pd.DataFrame:
    summary_rows = []
    for (index_name, series_type), group in daily.groupby(["index_name", "series_type"], sort=True):
        group = group.sort_values("observation_date")
        latest = group.iloc[-1]
        window = group.tail(TRADING_DAYS + 1)
        summary_rows.append({
            "Date": latest["observation_date"],
            "Index": index_name,
            "Series Type": series_type,
            "Close": latest["close"],
            "Daily Return": latest["daily_return"],
            "Return 1M": latest["return_1m"],
            "Return 3M": latest["return_3m"],
            "Return 1Y": latest["return_1y"],
            "Volatility 1Y": latest["volatility_1y"],
            "Max Drawdown 1Y": window["drawdown_1y"].min(),
            "SMA 50": latest["sma_50"],
            "SMA 200": latest["sma_200"],
            "Price vs SMA 50": latest["price_vs_sma_50"],
            "Price vs SMA 200": latest["price_vs_sma_200"],
            "Source": PRIMARY_SOURCE,
            "Source URL": latest["source_url"],
        })
    return pd.DataFrame(summary_rows).sort_values(["Index", "Series Type"])


def coverage_report(observations: pd.DataFrame) -> pd.DataFrame:
    primary = observations[observations["source"] == PRIMARY_SOURCE]
    today = pd.Timestamp.now(tz="Asia/Kolkata").date()
    rows = []
    for (index_name, series_type), group in primary.groupby(["index_name", "series_type"], sort=True):
        dates = pd.to_datetime(group["observation_date"])
        first = dates.min()
        last = dates.max()
        years = (last - first).days / 365.2425 if pd.notna(first) and pd.notna(last) else 0
        ordered = group.sort_values("observation_date")
        first_close = float(ordered.iloc[0]["close"])
        last_close = float(ordered.iloc[-1]["close"])
        cagr = (last_close / first_close) ** (1 / years) - 1 if years > 0 and first_close > 0 else np.nan
        expected_end = today
        holidays = pd.DataFrame()
        if HOLIDAY_FILE.exists():
            holidays = pd.read_csv(HOLIDAY_FILE, parse_dates=["date"])
        while expected_end.weekday() >= 5:
            expected_end -= timedelta(days=1)
        if not holidays.empty:
            closed_dates = set(holidays.loc[~holidays["market_open"].astype(str).str.lower().isin(["true", "1", "yes"]), "date"].dt.date)
            while expected_end in closed_dates:
                expected_end -= timedelta(days=1)
        coverage_complete = (
            pd.notna(first) and pd.notna(last)
            and first.date() <= HISTORY_START_DATE
            and last.date() >= expected_end
        )
        rows.append({
            "Index": index_name,
            "Series Type": series_type,
            "Source": PRIMARY_SOURCE,
            "First Available Date": first.date().isoformat() if pd.notna(first) else "",
            "Last Available Date": last.date().isoformat() if pd.notna(last) else "",
            "Observation Count": int(group["observation_date"].nunique()),
            "Target Start Date": HISTORY_START_DATE.isoformat(),
            "Target End Date": today.isoformat(),
            "Actual Years Available": round(years, 3),
            "CAGR Actual Coverage": cagr,
            "Expected Last Trading Date": expected_end.isoformat(),
            "Meets 10Y Target": bool(coverage_complete),
        })
    return pd.DataFrame(rows)


def cross_source_comparison(observations: pd.DataFrame) -> pd.DataFrame:
    rows = observations[observations["series_type"].eq("PR")]
    official = rows[rows["source"].eq("nifty_indices")][["index_name", "observation_date", "close"]]
    yahoo = rows[rows["source"].eq("yahoo_finance")][["index_name", "observation_date", "close"]]
    merged = official.merge(yahoo, on=["index_name", "observation_date"], suffixes=("_official", "_yahoo"))
    if merged.empty:
        return pd.DataFrame(columns=["Index", "Date", "Official Close", "Yahoo Close", "Difference %", "Status"])
    merged["Difference %"] = (merged["close_yahoo"] / merged["close_official"] - 1) * 100
    merged["Status"] = np.where(merged["Difference %"].abs() <= YAHOO_MISMATCH_WARNING_PCT, "MATCH", "REVIEW")
    return merged.rename(columns={
        "index_name": "Index", "observation_date": "Date",
        "close_official": "Official Close", "close_yahoo": "Yahoo Close",
    })[["Index", "Date", "Official Close", "Yahoo Close", "Difference %", "Status"]].sort_values(["Index", "Date"])


def quality_report(observations: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for (name, series_type, source), group in observations.groupby(["index_name", "series_type", "source"], sort=True):
        dates = pd.to_datetime(group["observation_date"]).sort_values()
        gaps = dates.diff().dt.days
        rows.append({
            "Index": name,
            "Series Type": series_type,
            "Source": source,
            "Rows": int(len(group)),
            "Duplicate Keys": int(group.duplicated(["index_name", "observation_date", "series_type", "source"]).sum()),
            "Invalid Closes": int((pd.to_numeric(group["close"], errors="coerce").isna() | (group["close"] <= 0)).sum()),
            "First Date": dates.min().date().isoformat(),
            "Last Date": dates.max().date().isoformat(),
            "Gaps Over 5 Calendar Days": int((gaps > 5).sum()),
            "Last Retrieved UTC": group["retrieved_at_utc"].max(),
        })
    return pd.DataFrame(rows)


def main() -> None:
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    observations = load_observations()
    if observations.empty:
        raise RuntimeError("Postgres contains no observations. Run python -m src.migrate_sqlite_to_postgres first.")
    daily = indicators(observations)
    summary = latest_summary(daily)
    coverage = coverage_report(observations)
    source_check = cross_source_comparison(observations)
    quality = quality_report(observations)

    # Raw provider inputs are retained as immutable CSV snapshots. These
    # Parquet files are regenerable analytical exports from Postgres.
    observations.to_parquet(PROCESSED_DIR / "index_observations.parquet", index=False)
    daily.to_parquet(PROCESSED_DIR / "index_indicators.parquet", index=False)
    daily.to_csv(PROCESSED_DIR / "index_indicators.csv", index=False, date_format="%Y-%m-%d")
    summary.to_csv(REPORT_DIR / "latest_index_summary.csv", index=False, date_format="%Y-%m-%d")
    coverage.to_csv(REPORT_DIR / "data_coverage.csv", index=False)
    source_check.to_csv(REPORT_DIR / "source_comparison.csv", index=False, date_format="%Y-%m-%d")
    quality.to_csv(REPORT_DIR / "data_quality_report.csv", index=False)

    pr = daily[daily["series_type"].eq("PR")]
    returns = pr.pivot(index="observation_date", columns="index_name", values="daily_return")
    returns.corr(min_periods=60).to_csv(REPORT_DIR / "index_return_correlation.csv")
    if not source_check.empty:
        latest = source_check.sort_values("Date").groupby("Index", as_index=False).tail(1)
        reviewed = int(latest["Status"].eq("REVIEW").sum())
        print(f"Latest Yahoo cross-checks needing review: {reviewed} of {len(latest)}.")
    print(f"Wrote analytical Parquet and summary CSVs. Coverage rows: {len(coverage)}.")


if __name__ == "__main__":
    main()
