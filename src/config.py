from pathlib import Path
from datetime import date

BASE_DIR = Path(__file__).resolve().parent.parent
RAW_DIR = BASE_DIR / "data" / "raw"
RAW_ARCHIVE_DIR = RAW_DIR / "archive"
PROCESSED_DIR = BASE_DIR / "data" / "processed"
REPORT_DIR = BASE_DIR / "data" / "reports"
LEGACY_SQLITE_PATH = BASE_DIR / "data" / "market_research.sqlite"
BACKUP_DIR = BASE_DIR / "data" / "backups"
CALENDAR_DIR = BASE_DIR / "data" / "calendar"
HOLIDAY_FILE = CALENDAR_DIR / "nse_equity_holidays.csv"

# Initial coverage target. This is a minimum start date, not a deletion boundary.
HISTORY_START_DATE = date(2016, 11, 28)
HISTORY_TARGET_YEARS = 10
OVERLAP_DAYS = 7  # re-fetch a small window so source corrections are captured
NIFTY_CHUNK_DAYS = 360
SOURCE_RETRIES = 5
SOURCE_BACKOFF_SECONDS = 2.0
YAHOO_MISMATCH_WARNING_PCT = 0.10

# Exploratory Yahoo Finance symbols. Yahoo is a convenient secondary source;
# use NSE/Nifty Indices data for source-of-record work and verify licensing.
INDEX_SYMBOLS = {
    "NIFTY 50": "^NSEI",
    "NIFTY BANK": "^NSEBANK",
    "NIFTY IT": "^CNXIT",
    "NIFTY AUTO": "^CNXAUTO",
    "NIFTY PHARMA": "^CNXPHARMA",
    "NIFTY FMCG": "^CNXFMCG",
    "NIFTY NEXT 50": "^NSMIDCP",
}

SOURCE_URLS = {
    "NIFTY 50": "https://www.niftyindices.com/indices/equity/broad-based-indices/NIFTY--50",
    "NIFTY BANK": "https://www.niftyindices.com/indices/equity/sectoral-indices/nifty-bank",
    "NIFTY IT": "https://www.niftyindices.com/indices/equity/sectoral-indices/nifty-it",
    "NIFTY AUTO": "https://www.niftyindices.com/indices/equity/sectoral-indices/nifty-auto",
    "NIFTY PHARMA": "https://www.niftyindices.com/indices/equity/sectoral-indices/nifty-pharma",
    "NIFTY FMCG": "https://www.niftyindices.com/indices/equity/sectoral-indices/nifty-fmcg",
    "NIFTY NEXT 50": "https://www.niftyindices.com/indices/equity/broad-based-indices/nifty-next-50",
}

# Canonical names accepted by Nifty Indices' official historical-data page.
INDEX_SERIES = [
    {"index_name": name, "series_type": "PR", "official_name": name, "yahoo_ticker": ticker}
    for name, ticker in INDEX_SYMBOLS.items()
]
INDEX_SERIES.append({
    "index_name": "NIFTY 50",
    "series_type": "TRI",
    "official_name": "NIFTY 50",
    "yahoo_ticker": None,
})

OFFICIAL_HISTORY_URL = "https://www.niftyindices.com/reports/historical-data"
OFFICIAL_PRICE_ENDPOINT = "https://www.niftyindices.com/BackPage/getHistoricaldatatabletoString"
OFFICIAL_TRI_ENDPOINT = "https://www.niftyindices.com/BackPage/getTotalReturnIndexString"
YAHOO_HISTORY_URL = "https://finance.yahoo.com/"
