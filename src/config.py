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

# Official-history universe. The new broad-market segments do not have a
# verified Yahoo symbol in this project, so they are collected from Nifty
# Indices only and are intentionally excluded from secondary-source checks.
INDEX_NAMES = [
    *INDEX_SYMBOLS,
    "NIFTY 500",
    "NIFTY MIDCAP 150",
    "NIFTY SMALLCAP 250",
]

SOURCE_URLS = {
    "NIFTY 50": "https://www.niftyindices.com/indices/equity/broad-based-indices/NIFTY--50",
    "NIFTY BANK": "https://www.niftyindices.com/indices/equity/sectoral-indices/nifty-bank",
    "NIFTY IT": "https://www.niftyindices.com/indices/equity/sectoral-indices/nifty-it",
    "NIFTY AUTO": "https://www.niftyindices.com/indices/equity/sectoral-indices/nifty-auto",
    "NIFTY PHARMA": "https://www.niftyindices.com/indices/equity/sectoral-indices/nifty-pharma",
    "NIFTY FMCG": "https://www.niftyindices.com/indices/equity/sectoral-indices/nifty-fmcg",
    "NIFTY NEXT 50": "https://www.niftyindices.com/indices/equity/broad-based-indices/nifty-next-50",
    "NIFTY 500": "https://www.niftyindices.com/indices/equity/broad-based-indices/nifty-500",
    "NIFTY MIDCAP 150": "https://www.niftyindices.com/indices/equity/broad-based-indices/nifty-midcap-150",
    "NIFTY SMALLCAP 250": "https://www.niftyindices.com/indices/equity/broad-based-indices/niftysmallcap250",
}

# Canonical names accepted by Nifty Indices' official historical-data page.
INDEX_SERIES = [
    {"index_name": name, "series_type": "PR", "official_name": name,
     "yahoo_ticker": INDEX_SYMBOLS.get(name)}
    for name in INDEX_NAMES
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

# Macro series are separate from index levels: frequency, units, and provider
# revision rules differ. A series is auto-collected only when mapped to FRED.
MACRO_INDICATORS = {
    "RBI_REPO_RATE": {"display_name": "RBI Policy Repo Rate", "category": "india_economy", "source": "RBI", "source_url": "https://data.rbi.org.in/DBIE/#/dbie/home", "frequency": "event_based", "unit": "percent", "data_type": "interest_rate", "download_method": "rbi_dbie_excel"},
    "INDIA_CPI_INFLATION": {"display_name": "India CPI Inflation", "category": "india_economy", "source": "MoSPI", "source_url": "https://esankhyiki.mospi.gov.in/macroindicators?product=cpi", "frequency": "monthly", "unit": "percent_yoy", "data_type": "inflation_rate", "download_method": "mospi_csv_or_api"},
    "INDIA_10Y_GSEC_YIELD": {"display_name": "India 10-Year G-Sec Yield", "category": "india_economy", "source": "FBIL", "source_url": "https://www.fbil.org.in/", "frequency": "daily", "unit": "percent", "data_type": "bond_yield", "download_method": "fbil_historical_archive"},
    "USD_INR": {"display_name": "USD / INR Reference Rate", "category": "india_economy", "source": "FBIL", "source_url": "https://www.fbil.org.in/", "frequency": "daily", "unit": "INR_per_USD", "data_type": "exchange_rate", "download_method": "fbil_reference_rate"},
    "BRENT_CRUDE": {"display_name": "Brent Crude Oil", "category": "commodities", "source": "EIA", "source_url": "https://www.eia.gov/dnav/pet/hist/RBRTED.htm", "frequency": "daily", "unit": "USD_per_barrel", "data_type": "commodity_price", "download_method": "eia_excel"},
    "US_10Y_TREASURY_YIELD": {"display_name": "US 10-Year Treasury Yield", "category": "global_economy", "source": "US Treasury", "source_url": "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/pages/xml?data=daily_treasury_yield_curve&field_tdr_date_value=all", "frequency": "daily", "unit": "percent", "data_type": "bond_yield", "download_method": "treasury_xml"},
    "SP500": {"display_name": "S&P 500", "category": "global_equity", "source": "Yahoo Finance", "source_url": "https://finance.yahoo.com/quote/%5EGSPC/history/", "frequency": "daily", "unit": "index_points", "data_type": "equity_index", "download_method": "yfinance", "ticker": "^GSPC"},
    "USD_INR": {"display_name": "USD / INR (RBI reference rate)", "category": "india_economy", "source": "RBI", "source_url": "https://www.rbi.org.in/Scripts/ReferenceRateArchive.aspx", "frequency": "daily", "unit": "INR_per_USD", "data_type": "exchange_rate", "download_method": "manual_excel"},
    "NASDAQ_100": {"display_name": "NASDAQ 100", "category": "global_equity", "source": "Nasdaq", "source_url": "https://indexes.nasdaq.com/Index/History/NDX", "frequency": "daily", "unit": "index_points", "data_type": "equity_index", "download_method": "nasdaq_historical_download"},
    "FII_DII_FLOWS": {"display_name": "FII/FPI and DII Trading Activity", "category": "institutional_activity", "source": "NSE", "source_url": "https://www.nseindia.com/reports/fii-dii/", "frequency": "daily", "unit": "INR_crore", "data_type": "institutional_flows", "measure_keys": ["buy_value", "sell_value", "net_value"], "categories": ["FII_FPI", "DII"], "download_method": "nse_csv"},
}

FRED_SERIES = {}
FRED_CSV_URL_TEMPLATE = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={series_id}"
