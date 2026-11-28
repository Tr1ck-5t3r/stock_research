"""Upsert the latest per-index snapshot into a user-created Notion database."""

import os
import time
from typing import Any

import pandas as pd
import requests
from dotenv import load_dotenv

from src.config import BASE_DIR, OFFICIAL_HISTORY_URL, REPORT_DIR

NOTION_BASE = "https://api.notion.com/v1"
NOTION_VERSION = "2026-03-11"


class NotionAPI:
    def __init__(self, token: str) -> None:
        # .env should normally contain only the secret, but accept an optional
        # pasted "Bearer " prefix and normalize whitespace to avoid sending
        # "Bearer Bearer ..." or a malformed Authorization header.
        token = token.strip().strip('"').strip("'").strip()
        if token[:7].lower() == "bearer ":
            token = token[7:].strip()
        if not token or any(character.isspace() for character in token):
            raise SystemExit(
                "NOTION_TOKEN must be the Notion API token, with or without one leading 'Bearer ' prefix."
            )
        self.session = requests.Session()
        self.session.headers.update({
            "Authorization": f"Bearer {token}",
            "Notion-Version": NOTION_VERSION,
            "Content-Type": "application/json",
        })

    def request(self, method: str, path: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        url = f"{NOTION_BASE}{path}"
        for attempt in range(5):
            response = self.session.request(method, url, json=payload, timeout=30)
            if response.status_code == 429 and attempt < 4:
                time.sleep(float(response.headers.get("Retry-After", "1")))
                continue
            if response.status_code == 401:
                try:
                    api_message = response.json().get("message", "")
                except ValueError:
                    api_message = ""
                raise RuntimeError(
                    "Notion rejected NOTION_TOKEN (HTTP 401). Check that it is a current Notion API token "
                    "and that it belongs to the workspace containing the target database. "
                    f"Notion said: {api_message or response.text}"
                )
            response.raise_for_status()
            return response.json()
        raise RuntimeError("Notion API rate limit persisted after retries")


def notion_properties(row: pd.Series, coverage: pd.Series) -> dict[str, Any]:
    date_text = pd.Timestamp(row["Date"]).strftime("%Y-%m-%d")
    index_name = str(row["Index"])
    series_type = str(row["Series Type"])
    props: dict[str, Any] = {
        "Name": {"title": [{"text": {"content": f"{index_name} - {series_type} - {date_text}"}}]},
        "Date": {"date": {"start": date_text}},
        "Index": {"select": {"name": index_name}},
        "Series Type": {"select": {"name": series_type}},
        "Close": {"number": float(row["Close"])},
        "Coverage Start": {"date": {"start": str(coverage["First Available Date"])}},
        "Coverage End": {"date": {"start": str(coverage["Last Available Date"])}},
        "Observation Count": {"number": int(coverage["Observation Count"])},
        "CAGR Actual Coverage": {
            "number": float(coverage["CAGR Actual Coverage"])
            if pd.notna(coverage["CAGR Actual Coverage"]) else None
        },
        "Source": {"url": OFFICIAL_HISTORY_URL},
    }
    for column in (
        "Daily Return", "Return 1M", "Return 3M", "Return 1Y",
        "Volatility 1Y", "Max Drawdown 1Y", "SMA 50", "SMA 200",
        "Price vs SMA 50", "Price vs SMA 200",
    ):
        value = row.get(column)
        props[column] = {"number": float(value) if pd.notna(value) else None}
    return props


def main() -> None:
    # Resolve .env relative to the project, not the caller's current directory.
    # This local project uses its own .env as the source of truth, even if an
    # older NOTION_TOKEN was inherited from a PowerShell session.
    load_dotenv(BASE_DIR / ".env", override=True)
    token = os.getenv("NOTION_TOKEN")
    database_id = os.getenv("NOTION_DATABASE_ID")
    if not token or not database_id:
        raise SystemExit("Set NOTION_TOKEN and NOTION_DATABASE_ID in your .env file first.")

    csv_path = REPORT_DIR / "latest_index_summary.csv"
    if not csv_path.exists():
        raise SystemExit("Missing latest summary. Run python -m src.analyze_indices first.")
    frame = pd.read_csv(csv_path, parse_dates=["Date"])
    coverage_path = REPORT_DIR / "data_coverage.csv"
    if not coverage_path.exists():
        raise SystemExit("Missing coverage report. Run python -m src.analyze_indices first.")
    coverage_frame = pd.read_csv(coverage_path)
    api = NotionAPI(token)

    # Current Notion API models a database and its data sources separately.
    database = api.request("GET", f"/databases/{database_id}")
    data_sources = database.get("data_sources", [])
    if not data_sources:
        raise RuntimeError("No data source found for this database. Check database access and ID.")
    data_source_id = data_sources[0]["id"]

    created = updated = 0
    for _, row in frame.iterrows():
        mask = (
            coverage_frame["Index"].eq(row["Index"])
            & coverage_frame["Series Type"].eq(row["Series Type"])
        )
        matches = coverage_frame[mask]
        if matches.empty:
            raise RuntimeError(f"Coverage report is missing {row['Index']} / {row['Series Type']}.")
        properties = notion_properties(row, matches.iloc[0])
        title = properties["Name"]["title"][0]["text"]["content"]
        found = api.request("POST", f"/data_sources/{data_source_id}/query", {
            "filter": {"property": "Name", "title": {"equals": title}},
            "page_size": 1,
        }).get("results", [])
        # Migrate the older pre-series PR title if a previous version already
        # created one. Updating it in place avoids a duplicate daily record.
        if not found and row["Series Type"] == "PR":
            legacy_title = f"{row['Index']} - {pd.Timestamp(row['Date']).strftime('%Y-%m-%d')}"
            legacy = api.request("POST", f"/data_sources/{data_source_id}/query", {
                "filter": {"property": "Name", "title": {"equals": legacy_title}},
                "page_size": 1,
            }).get("results", [])
            if legacy:
                found = legacy
        if found:
            api.request("PATCH", f"/pages/{found[0]['id']}", {"properties": properties})
            updated += 1
        else:
            api.request("POST", "/pages", {
                "parent": {"data_source_id": data_source_id},
                "properties": properties,
            })
            created += 1
        # Notion's published average limit is 3 requests/second.
        time.sleep(0.35)
    print(f"Notion sync finished: {created} rows created, {updated} rows updated.")


if __name__ == "__main__":
    main()
