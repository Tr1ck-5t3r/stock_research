"""Yahoo Finance daily history used as a separate secondary-source cross-check."""

import pandas as pd
import yfinance as yf

from src.config import INDEX_SYMBOLS, YAHOO_HISTORY_URL

SOURCE = "yahoo_finance"


def history(index_name: str, start, end) -> pd.DataFrame:
    ticker = INDEX_SYMBOLS[index_name]
    frame = yf.download(
        ticker,
        start=pd.Timestamp(start).strftime("%Y-%m-%d"),
        end=(pd.Timestamp(end) + pd.Timedelta(days=1)).strftime("%Y-%m-%d"),
        interval="1d",
        auto_adjust=False,
        progress=False,
        threads=False,
        timeout=30,
    )
    if frame.empty:
        return pd.DataFrame()
    if isinstance(frame.columns, pd.MultiIndex):
        frame.columns = frame.columns.get_level_values(0)
    frame.index.name = "Date"
    frame = frame.reset_index()
    result = pd.DataFrame({
        "Date": pd.to_datetime(frame["Date"]).dt.tz_localize(None).dt.normalize(),
        "Open": pd.to_numeric(frame.get("Open"), errors="coerce"),
        "High": pd.to_numeric(frame.get("High"), errors="coerce"),
        "Low": pd.to_numeric(frame.get("Low"), errors="coerce"),
        "Close": pd.to_numeric(frame.get("Close"), errors="coerce"),
        "Volume": pd.to_numeric(frame.get("Volume"), errors="coerce"),
    })
    return result.dropna(subset=["Date", "Close"]).sort_values("Date").drop_duplicates("Date", keep="last")
