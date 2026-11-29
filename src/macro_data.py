"""Provider-specific macro collection into the separate Neon macro table."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import io
from pathlib import Path
import time
import xml.etree.ElementTree as ET

import pandas as pd
import requests
import yfinance as yf

from src.config import HISTORY_START_DATE, MACRO_INDICATORS, SOURCE_BACKOFF_SECONDS
from src.storage.postgres_store import connect, ensure_schema
from src.storage.raw_archive import archive_frame

RETRIES = 2
TIMEOUT = (8, 20)
EIA_XLS = "https://www.eia.gov/dnav/pet/hist_xls/RBRTEd.xls"
TREASURY_XML = "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/pages/xml"


def status(message: str) -> None:
    print(f"[{datetime.now(timezone.utc).isoformat(timespec='seconds')}] {message}", flush=True)


def fetch(url: str) -> requests.Response:
    for attempt in range(RETRIES):
        try:
            response = requests.get(url, timeout=TIMEOUT, headers={"User-Agent": "Mozilla/5.0 (compatible; StockResearch/1.0)"})
            response.raise_for_status()
            return response
        except requests.RequestException:
            if attempt + 1 == RETRIES:
                raise
            time.sleep(SOURCE_BACKOFF_SECONDS)
    raise RuntimeError("Unreachable retry state")


def normalized(indicator_id: str, dates, values, source: str, source_url: str) -> pd.DataFrame:
    meta = MACRO_INDICATORS[indicator_id]
    raw_dates = pd.Series(dates, dtype="object").astype(str).str.strip()
    epoch = raw_dates.str.extract(r"/Date\((-?\d+)\)/", expand=False)
    parsed_dates = pd.to_datetime(raw_dates, errors="coerce", format="mixed")
    mask = epoch.notna()
    parsed_dates.loc[mask] = pd.to_datetime(pd.to_numeric(epoch[mask]), unit="ms", errors="coerce")
    frame = pd.DataFrame({"observation_date": parsed_dates, "value": pd.to_numeric(values, errors="coerce")})
    frame = frame.dropna(subset=["observation_date", "value"])
    frame = frame[frame.observation_date >= pd.Timestamp(HISTORY_START_DATE)]
    if frame.empty:
        raise ValueError(f"{indicator_id}: no valid rows after date/value parsing; sample dates={raw_dates.head(5).tolist()}")
    frame["indicator_id"] = indicator_id
    frame["unit"] = meta["unit"]
    frame["source"] = source
    frame["source_url"] = source_url
    frame["retrieved_at_utc"] = datetime.now(timezone.utc)
    return frame.sort_values("observation_date").drop_duplicates("observation_date", keep="last").reset_index(drop=True)


def collect_eia_brent() -> pd.DataFrame:
    status("EIA: downloading Brent historical XLS")
    content = fetch(EIA_XLS).content
    book = pd.ExcelFile(io.BytesIO(content), engine="xlrd")
    for sheet in book.sheet_names:
        raw = pd.read_excel(book, sheet_name=sheet, header=None)
        for col in raw.columns:
            parsed = pd.to_datetime(raw[col], errors="coerce", format="mixed")
            if parsed.notna().sum() < 20:
                continue
            for value_col in raw.columns:
                if value_col == col:
                    continue
                values = pd.to_numeric(raw[value_col], errors="coerce")
                if values.notna().sum() >= 20:
                    frame = normalized("BRENT_CRUDE", parsed, values, "EIA", MACRO_INDICATORS["BRENT_CRUDE"]["source_url"])
                    if not frame.empty:
                        status(f"EIA: parsed {len(frame)} daily Brent rows")
                        return frame
    raise ValueError("Could not locate date and numeric value columns in EIA workbook")


def collect_treasury() -> pd.DataFrame:
    status("US Treasury: downloading yearly daily-yield XML pages")
    records = []
    for year in range(HISTORY_START_DATE.year, datetime.now().year + 1):
        status(f"US Treasury: fetching {year}")
        response = requests.get(TREASURY_XML, params={"data": "daily_treasury_yield_curve", "field_tdr_date_value": year}, timeout=TIMEOUT, headers={"User-Agent": "Mozilla/5.0 (compatible; StockResearch/1.0)"})
        response.raise_for_status()
        root = ET.fromstring(response.content)
        for entry in root.iter():
            if entry.tag.rsplit("}", 1)[-1].lower() != "entry":
                continue
            fields = {child.tag.rsplit("}", 1)[-1].upper(): (child.text or "").strip() for child in entry.iter()}
            day = fields.get("NEW_DATE") or fields.get("RECORD_DATE") or fields.get("DATE")
            value = fields.get("BC_10YEAR") or fields.get("TEN_YEAR") or fields.get("10YEAR")
            if day and value and value not in {"N/A", ""}:
                records.append((day, value))
    if not records:
        names = sorted({node.tag.rsplit("}", 1)[-1] for node in root.iter()})
        raise ValueError(f"Treasury XML contained no recognized 10-year rows; fields seen: {names[:50]}")
    frame = normalized("US_10Y_TREASURY_YIELD", [r[0] for r in records], [r[1] for r in records], "US Treasury", MACRO_INDICATORS["US_10Y_TREASURY_YIELD"]["source_url"])
    if frame.empty:
        raise ValueError(f"Treasury XML had {len(records)} rows, but none parsed; example={records[:3]}")
    return frame


def collect_sp500() -> pd.DataFrame:
    status("Yahoo Finance: downloading S&P 500 (^GSPC)")
    data = yf.download("^GSPC", start=str(HISTORY_START_DATE), auto_adjust=False, progress=False, threads=False, timeout=20)
    if data.empty:
        raise ValueError("Yahoo Finance returned no S&P 500 data")
    close = data["Close"]
    if isinstance(close, pd.DataFrame):
        close = close.iloc[:, 0]
    return normalized("SP500", data.index, close, "Yahoo Finance", MACRO_INDICATORS["SP500"]["source_url"])


def load_rbi_excel(path: Path) -> pd.DataFrame:
    status(f"RBI: importing workbook {path.name}")
    workbook = pd.ExcelFile(path, engine="xlrd" if path.suffix.lower() == ".xls" else None)
    for sheet in workbook.sheet_names:
        raw = pd.read_excel(workbook, sheet_name=sheet)
        date_col = next((c for c in raw if "date" in str(c).lower()), None)
        usd_col = next((c for c in raw if "usd" in str(c).lower()), None)
        if date_col is not None and usd_col is not None:
            return normalized("USD_INR", raw[date_col], raw[usd_col], "RBI", MACRO_INDICATORS["USD_INR"]["source_url"])
    raise ValueError("RBI workbook needs columns whose headings include Date and USD")


def save(indicator_id: str, frame: pd.DataFrame) -> int:
    if frame.empty:
        raise ValueError(f"{indicator_id}: provider returned no usable observations")
    archive = archive_frame(frame.iloc[0]["source"], indicator_id, "LEVEL", frame, frame.observation_date.min(), frame.observation_date.max())
    frame["raw_archive_path"] = archive or ""
    records = frame.to_dict("records")
    if not records:
        status(f"{indicator_id}: no observations")
        return 0
    with connect() as db:
        for offset in range(0, len(records), 200):
            batch = records[offset:offset + 200]
            groups, params = [], {}
            columns = ("indicator_id", "observation_date", "value", "unit", "source", "source_url", "retrieved_at_utc", "raw_archive_path")
            for i, row in enumerate(batch):
                slots = []
                for column in columns:
                    key = f"r{i}_{column}"
                    slots.append(f":{key}")
                    value = row.get(column)
                    if column == "observation_date":
                        value = pd.Timestamp(value).date()
                    elif column == "retrieved_at_utc":
                        value = pd.Timestamp(value).to_pydatetime()
                    params[key] = value
                groups.append("(" + ",".join(slots) + ")")
            db.run("""INSERT INTO macro_observations
                (indicator_id, observation_date, value, unit, source, source_url, retrieved_at_utc, raw_archive_path)
                VALUES """ + ",".join(groups) + """
                ON CONFLICT (indicator_id,observation_date,source) DO UPDATE SET value=EXCLUDED.value,
                unit=EXCLUDED.unit,source_url=EXCLUDED.source_url,retrieved_at_utc=EXCLUDED.retrieved_at_utc,
                raw_archive_path=EXCLUDED.raw_archive_path""", **params)
    status(f"{indicator_id}: upserted {len(records)} rows into Neon")
    return len(records)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rbi-file", type=Path, help="Optional RBI reference-rate Excel workbook")
    parser.add_argument("--force", action="store_true", help="Re-download and upsert series that already have rows in Neon")
    args = parser.parse_args()
    status("Applying macro schema to Neon")
    ensure_schema()
    jobs = [("BRENT_CRUDE", collect_eia_brent, "EIA"), ("US_10Y_TREASURY_YIELD", collect_treasury, "US Treasury"), ("SP500", collect_sp500, "Yahoo Finance")]
    errors = []
    total = 0
    for indicator, collector, source in jobs:
        try:
            if not args.force:
                with connect() as db:
                    prior = db.run("SELECT COUNT(*) FROM macro_observations WHERE indicator_id=:i AND source=:s", i=indicator, s=source)
                if prior and prior[0][0]:
                    status(f"{indicator}: skipping; {prior[0][0]} rows already exist in Neon (use --force to refresh)")
                    continue
            total += save(indicator, collector())
        except Exception as exc:
            errors.append(f"{indicator}: {type(exc).__name__}: {exc}")
            status(f"{indicator}: FAILED: {type(exc).__name__}: {exc}")
    if args.rbi_file:
        try:
            if not args.force:
                with connect() as db:
                    prior = db.run("SELECT COUNT(*) FROM macro_observations WHERE indicator_id='USD_INR' AND source='RBI'")
                if prior and prior[0][0]:
                    status(f"USD_INR: skipping; {prior[0][0]} rows already exist in Neon (use --force to refresh)")
                    prior = None
                else:
                    prior = []
            else:
                prior = []
            if prior is not None:
                total += save("USD_INR", load_rbi_excel(args.rbi_file))
        except Exception as exc:
            errors.append(f"USD_INR: {type(exc).__name__}: {exc}")
            status(f"USD_INR: FAILED: {type(exc).__name__}: {exc}")
    else:
        errors.append("USD_INR: RBI workbook not provided; download the archive Excel file and rerun with --rbi-file <path>")
        status("USD_INR: pending RBI Excel workbook (see --rbi-file)")
    status(f"Backfill ended: {total} rows stored; {len(errors)} source issue(s)")
    if errors:
        raise SystemExit("\n".join(errors))


if __name__ == "__main__":
    main()
