"""Daily Windows-scheduled workflow with market-session and freshness guards."""

import argparse
import os
import subprocess
import sys
import time
from datetime import date, datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
from dotenv import load_dotenv

from src.config import (
    BACKUP_DIR,
    BASE_DIR,
    DATABASE_PATH,
    HISTORY_START_DATE,
    HOLIDAY_FILE,
    INDEX_SERIES,
    REPORT_DIR,
)
from src.storage.sqlite_store import backup_database, latest_observation_date, record_run

IST = ZoneInfo("Asia/Kolkata")
DATA_RETRIES = 3
DATA_RETRY_SECONDS = 20


def expected_market_day(day: date) -> bool:
    """Use the official local holiday calendar; unknown calendar years fail closed."""
    if not HOLIDAY_FILE.exists():
        raise RuntimeError(f"Missing NSE holiday calendar: {HOLIDAY_FILE}")
    holidays = pd.read_csv(HOLIDAY_FILE, parse_dates=["date"])
    row = holidays[holidays["date"].dt.date.eq(day)]
    if not row.empty:
        return str(row.iloc[-1]["market_open"]).strip().lower() in {"true", "1", "yes"}
    if day.weekday() >= 5:
        return False
    covered_years = set(holidays["date"].dt.year)
    if day.year not in covered_years:
        raise RuntimeError(
            f"NSE holiday calendar does not include {day.year}. Update {HOLIDAY_FILE} from "
            "https://www.niftyindices.com/resources/holiday-calendar before scheduling this year."
        )
    return True


def official_latest_dates() -> dict[tuple[str, str], str | None]:
    return {
        (item["index_name"], item["series_type"]): latest_observation_date(
            item["index_name"], item["series_type"], "nifty_indices"
        )
        for item in INDEX_SERIES
    }


def log_message(log, message: str) -> None:
    stamp = datetime.now(IST).isoformat(timespec="seconds")
    log.write(f"[{stamp}] {message}\n")
    log.flush()
    print(message)


def run_command(command: list[str], log, log_path: Path) -> None:
    log.write(f"\n$ {' '.join(command)}\n")
    log.flush()
    try:
        subprocess.run(command, cwd=BASE_DIR, stdout=log, stderr=subprocess.STDOUT, check=True)
    except subprocess.CalledProcessError as exc:
        log.flush()
        with log_path.open("r", encoding="utf-8") as saved_log:
            tail = "".join(saved_log.readlines()[-50:])
        print(f"Pipeline step failed (exit code {exc.returncode}): {' '.join(command)}", file=sys.stderr)
        print(f"\nLast log lines from {log_path}:\n{tail}", file=sys.stderr)
        raise RuntimeError(f"Pipeline command exited with code {exc.returncode}: {' '.join(command)}") from None


def ensure_fresh_market_date(day: date, latest: dict[tuple[str, str], str | None]) -> None:
    stale = [f"{name}/{series}: {value or 'no rows'}" for (name, series), value in latest.items()
             if value != day.isoformat()]
    if stale:
        raise RuntimeError(
            f"Expected new Nifty data for {day}, but these official series are stale: " + "; ".join(stale)
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backfill", action="store_true", help="Fetch from the 10-year target start and rebuild reports.")
    args = parser.parse_args()

    load_dotenv(BASE_DIR / ".env", override=True)
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    log_path = REPORT_DIR / "automation.log"
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
    day = datetime.now(IST).date()
    started_at = datetime.now(timezone.utc).isoformat(timespec="seconds")

    with log_path.open("a", encoding="utf-8") as log:
        log_message(log, f"Starting pipeline run {run_id}; market date {day}.")
        if not args.backfill:
            if not expected_market_day(day):
                log_message(log, "No NSE equity session today (weekend or listed holiday); skipped without creating a snapshot.")
                return
            if DATABASE_PATH.exists():
                latest = official_latest_dates()
                if all(value == day.isoformat() for value in latest.values()):
                    log_message(log, f"All official series already contain {day}; duplicate daily run skipped.")
                    return

        commands = [[sys.executable, "-m", "src.download_indices"]]
        if args.backfill:
            commands[0].append("--backfill")

        try:
            for attempt in range(DATA_RETRIES):
                try:
                    run_command(commands[0], log, log_path)
                    break
                except RuntimeError:
                    if attempt + 1 == DATA_RETRIES:
                        raise
                    delay = DATA_RETRY_SECONDS * (2 ** attempt)
                    log_message(log, f"Collection failed; retrying in {delay} seconds (attempt {attempt + 2}/{DATA_RETRIES}).")
                    time.sleep(delay)

            latest = official_latest_dates()
            if not args.backfill:
                ensure_fresh_market_date(day, latest)
            all_dates = [date.fromisoformat(value) for value in latest.values() if value]
            if not all_dates:
                raise RuntimeError("No official Nifty observations are available after collection.")
            snapshot_date = min(all_dates)
            if len(set(all_dates)) != 1:
                raise RuntimeError(f"Official series are not aligned on one latest date: {latest}.")

            run_command([sys.executable, "-m", "src.analyze_indices"], log, log_path)
            watchlist = BASE_DIR / "data" / "universe" / "watchlist.csv"
            if watchlist.exists() and not pd.read_csv(watchlist).empty:
                run_command([sys.executable, "-m", "src.collect_fundamentals"], log, log_path)
                run_command([sys.executable, "-m", "src.analyze_fundamentals"], log, log_path)
            if os.getenv("NOTION_TOKEN") and os.getenv("NOTION_DATABASE_ID"):
                run_command([sys.executable, "-m", "src.notion_sync"], log, log_path)

            backup_path = BACKUP_DIR / f"market_research_{datetime.now(IST).strftime('%Y%m%dT%H%M%S')}.sqlite"
            backup_database(backup_path)
            record_run(run_id, "success", f"Snapshot date {snapshot_date}; backup {backup_path.name}", started_at)
            log_message(log, f"Pipeline succeeded for market data date {snapshot_date}; SQLite backup: {backup_path}.")
        except Exception as exc:
            try:
                record_run(run_id, "failed", str(exc), started_at)
            except Exception:
                pass
            log_message(log, f"Pipeline failed: {exc}")
            raise


if __name__ == "__main__":
    main()
