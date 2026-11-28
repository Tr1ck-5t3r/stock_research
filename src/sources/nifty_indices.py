"""Client for the historical reports published on the official Nifty Indices site.

The report page is official; the JSON endpoints behind its form are undocumented
and may change. Requests are kept slow, retried, and archived for reproducibility.
"""

from datetime import date, timedelta
import ast
import json
import random
import time

import pandas as pd
import requests

from src.config import (
    NIFTY_CHUNK_DAYS,
    OFFICIAL_HISTORY_URL,
    OFFICIAL_PRICE_ENDPOINT,
    OFFICIAL_TRI_ENDPOINT,
    SOURCE_BACKOFF_SECONDS,
    SOURCE_RETRIES,
)

SOURCE = "nifty_indices"


class NiftyIndicesClient:
    def __init__(self) -> None:
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": "IndianStockResearch/1.0 (personal educational research)",
            "Referer": OFFICIAL_HISTORY_URL,
            "Origin": "https://www.niftyindices.com",
            "X-Requested-With": "XMLHttpRequest",
            "Content-Type": "application/json; charset=UTF-8",
            "Accept": "application/json, text/plain, */*",
        })
        self._page_initialized = False

    def _request(self, endpoint: str, payload: dict | None = None) -> dict:
        if not self._page_initialized:
            try:
                self.session.get(OFFICIAL_HISTORY_URL, timeout=(8, 20))
            except requests.RequestException:
                # The backend may still be available when the report HTML times out.
                pass
            self._page_initialized = True
        for attempt in range(SOURCE_RETRIES):
            try:
                response = self.session.post(endpoint, json=payload, timeout=(10, 45))
                if response.status_code == 429 or response.status_code >= 500:
                    raise requests.HTTPError(f"Nifty Indices HTTP {response.status_code}", response=response)
                response.raise_for_status()
                try:
                    data = response.json()
                except ValueError as exc:
                    raise RuntimeError(
                        f"Nifty Indices returned HTTP {response.status_code} with a non-JSON body: "
                        f"{response.text[:300]!r}"
                    ) from exc
                if isinstance(data, list):
                    return data
                if not isinstance(data, dict) or "d" not in data:
                    raise RuntimeError(f"Unexpected Nifty Indices response: {str(data)[:300]}")
                body = data["d"]
                if not isinstance(body, str):
                    return body
                try:
                    return json.loads(body)
                except json.JSONDecodeError:
                    return ast.literal_eval(body)
            except RuntimeError:
                raise
            except (requests.RequestException, ValueError, json.JSONDecodeError) as exc:
                if attempt + 1 == SOURCE_RETRIES:
                    raise RuntimeError(f"Nifty Indices request failed after {SOURCE_RETRIES} attempts: {exc}") from exc
                delay = SOURCE_BACKOFF_SECONDS * (2 ** attempt) + random.uniform(0, 0.4)
                time.sleep(delay)
        return []

    @staticmethod
    def _cinfo(index_name: str, start: date, end: date) -> str:
        # The current official page JavaScript sends cinfo as a string containing
        # this single-quoted object, wrapped in an outer JSON request.
        return (
            f"{{'name':'{index_name}','startDate':'{start.strftime('%d-%b-%Y')}',"
            f"'endDate':'{end.strftime('%d-%b-%Y')}','indexName':'{index_name}'}}"
        )

    def _fetch_chunk(self, index_name: str, series_type: str, start: date, end: date) -> pd.DataFrame:
        if series_type == "TRI":
            endpoint = OFFICIAL_TRI_ENDPOINT
            payload = {"cinfo": self._cinfo(index_name, start, end)}
        else:
            endpoint = OFFICIAL_PRICE_ENDPOINT
            payload = {"cinfo": self._cinfo(index_name, start, end)}
        records = self._request(endpoint, payload)
        if not records or records is False:
            return pd.DataFrame()
        frame = pd.DataFrame(records)
        if series_type == "TRI":
            date_col = "Date" if "Date" in frame else "HistoricalDate"
            close_col = "TotalReturnsIndex" if "TotalReturnsIndex" in frame else "Total Return Index"
            if close_col not in frame:
                raise ValueError(f"TRI response for {index_name} lacks a total-return value column: {list(frame.columns)}")
            result = pd.DataFrame({"Date": frame[date_col], "Close": frame[close_col]})
            for col in ("NTR_Value", "Net Total Return Index"):
                if col in frame:
                    result["Net Total Return Index"] = frame[col]
                    break
        else:
            date_col = "HistoricalDate" if "HistoricalDate" in frame else "Date"
            result = pd.DataFrame({
                "Date": frame[date_col],
                "Open": frame.get("OPEN", frame.get("Open")),
                "High": frame.get("HIGH", frame.get("High")),
                "Low": frame.get("LOW", frame.get("Low")),
                "Close": frame.get("CLOSE", frame.get("Close")),
            })
        result["Date"] = pd.to_datetime(result["Date"], format="%d %b %Y", errors="coerce")
        result["Close"] = pd.to_numeric(result["Close"], errors="coerce")
        for column in ("Open", "High", "Low", "Net Total Return Index"):
            if column in result:
                result[column] = pd.to_numeric(result[column].replace("-", pd.NA), errors="coerce")
        result = result.dropna(subset=["Date", "Close"])
        result = result[(result["Date"].dt.date >= start) & (result["Date"].dt.date <= end)]
        return result.sort_values("Date").drop_duplicates("Date", keep="last").reset_index(drop=True)

    def history(self, index_name: str, series_type: str, start: date, end: date) -> pd.DataFrame:
        chunks = []
        chunk_start = start
        while chunk_start <= end:
            chunk_end = min(end, chunk_start + timedelta(days=NIFTY_CHUNK_DAYS - 1))
            part = self._fetch_chunk(index_name, series_type, chunk_start, chunk_end)
            if not part.empty:
                chunks.append(part)
            chunk_start = chunk_end + timedelta(days=1)
            time.sleep(0.5)
        if not chunks:
            return pd.DataFrame()
        result = pd.concat(chunks, ignore_index=True)
        return result.sort_values("Date").drop_duplicates("Date", keep="last").reset_index(drop=True)
