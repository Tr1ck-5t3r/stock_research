"""Collect official Nifty PR/TRI data plus a separate Yahoo cross-check."""

import argparse
from datetime import date, datetime, timezone
import time
from urllib.parse import quote

import pandas as pd

from src.config import (
    HISTORY_START_DATE,
    INDEX_SERIES,
    INDEX_SYMBOLS,
    OVERLAP_DAYS,
    RAW_DIR,
    SOURCE_RETRIES,
    SOURCE_BACKOFF_SECONDS,
    OFFICIAL_HISTORY_URL,
)
from src.sources import nifty_indices, yahoo_finance
from src.storage.raw_archive import archive_frame
from src.storage.sqlite_store import import_legacy_csvs, latest_observation_date, upsert_observations


def _last_date(index_name: str, series_type: str, source: str) -> date | None:
    value = latest_observation_date(index_name, series_type, source)
    return date.fromisoformat(value) if value else None


def _database_rows(index_name: str, series_type: str, source: str,
                    frame: pd.DataFrame, source_url: str, archive_path: str) -> pd.DataFrame:
    if frame.empty:
        return pd.DataFrame()
    retrieved = datetime.now(timezone.utc).isoformat(timespec="seconds")
    dates = pd.to_datetime(frame["Date"]).dt.strftime("%Y-%m-%d")
    rows = pd.DataFrame({
        "index_name": index_name,
        "observation_date": dates,
        "series_type": series_type,
        "source": source,
        "open": pd.to_numeric(frame["Open"], errors="coerce") if "Open" in frame else None,
        "high": pd.to_numeric(frame["High"], errors="coerce") if "High" in frame else None,
        "low": pd.to_numeric(frame["Low"], errors="coerce") if "Low" in frame else None,
        "close": pd.to_numeric(frame["Close"], errors="coerce"),
        "volume": pd.to_numeric(frame["Volume"], errors="coerce") if "Volume" in frame else None,
        "source_url": source_url,
        "retrieved_at_utc": retrieved,
        "raw_archive_path": archive_path,
    }).dropna(subset=["close"])
    invalid_close = rows[rows["close"] <= 0]
    if not invalid_close.empty:
        raise ValueError(f"{source} returned non-positive closes for {index_name}/{series_type}.")
    if {"high", "low"}.issubset(rows.columns):
        inconsistent = rows.dropna(subset=["high", "low"])
        inconsistent = inconsistent[inconsistent["high"] < inconsistent["low"]]
        if not inconsistent.empty:
            raise ValueError(f"{source} returned High < Low for {index_name}/{series_type}.")
    return rows


def _write_pull(index_name: str, series_type: str, source: str, frame: pd.DataFrame,
                start: date, end: date, source_url: str) -> int:
    if frame.empty:
        print(f"No {source} rows for {index_name} {series_type} in {start} to {end}.")
        return 0
    raw_path = archive_frame(source, index_name, series_type, frame, start, end)
    rows = _database_rows(index_name, series_type, source, frame, source_url, raw_path or "")
    count = upsert_observations(rows)
    print(f"Stored {count} rows: {source} / {index_name} / {series_type} -> {raw_path}")
    return count


def collect(backfill: bool = False, end_date: date | None = None) -> int:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    imported = import_legacy_csvs()
    if imported:
        print(f"Imported {imported} rows from the original CSVs; those files were left unchanged.")
    end = end_date or datetime.now().astimezone().date()
    client = nifty_indices.NiftyIndicesClient()
    errors = []
    total_official = 0

    for item in INDEX_SERIES:
        name = item["index_name"]
        series_type = item["series_type"]
        last = None if backfill else _last_date(name, series_type, "nifty_indices")
        start = HISTORY_START_DATE if last is None else max(HISTORY_START_DATE, last - pd.Timedelta(days=OVERLAP_DAYS))
        start = start.date() if isinstance(start, pd.Timestamp) else start
        if start > end:
            continue
        print(f"Official history: {name} {series_type} ({start} through {end})")
        try:
            frame = client.history(item["official_name"], series_type, start, end)
            frame["source_url"] = OFFICIAL_HISTORY_URL
            total_official += _write_pull(name, series_type, "nifty_indices", frame,
                                          start, end, OFFICIAL_HISTORY_URL)
        except Exception as exc:
            errors.append(f"Nifty {name}/{series_type}: {exc}")

    total_secondary = 0
    for name, ticker in INDEX_SYMBOLS.items():
        last = None if backfill else _last_date(name, "PR", "yahoo_finance")
        start = HISTORY_START_DATE if last is None else max(HISTORY_START_DATE, last - pd.Timedelta(days=OVERLAP_DAYS))
        start = start.date() if isinstance(start, pd.Timestamp) else start
        if start > end:
            continue
        frame = pd.DataFrame()
        for attempt in range(SOURCE_RETRIES):
            try:
                frame = yahoo_finance.history(name, start, end)
                break
            except Exception as exc:
                if attempt + 1 == SOURCE_RETRIES:
                    errors.append(f"Yahoo {name} ({ticker}): {exc}")
                else:
                    time.sleep(SOURCE_BACKOFF_SECONDS * (2 ** attempt))
        yahoo_url = f"https://finance.yahoo.com/quote/{quote(ticker, safe='')}/"
        if not frame.empty:
            frame["source_url"] = yahoo_url
        total_secondary += _write_pull(name, "PR", "yahoo_finance", frame, start, end, yahoo_url)

    print(f"Collection complete: {total_official} official observations and {total_secondary} Yahoo observations upserted.")
    if errors:
        raise RuntimeError("Some source pulls failed:\n- " + "\n- ".join(errors))
    return total_official + total_secondary


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--backfill", action="store_true", help="Re-fetch all data from the 10-year target start.")
    args = parser.parse_args()
    collect(backfill=args.backfill)


if __name__ == "__main__":
    main()
