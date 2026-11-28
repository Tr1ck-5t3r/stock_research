"""Collect exploratory company statements/metrics for manually selected NSE stocks.

Yahoo Finance is a secondary source. Verify every value against issuer filings
before using it in a research conclusion.
"""

from datetime import datetime, timezone

import pandas as pd
import yfinance as yf

from src.config import BASE_DIR, RAW_DIR

WATCHLIST = BASE_DIR / "data" / "universe" / "watchlist.csv"
FUNDAMENTALS_DIR = RAW_DIR / "fundamentals"
STATEMENT_TYPES = {
    "income_annual": "income_stmt",
    "income_quarterly": "quarterly_income_stmt",
    "balance_annual": "balance_sheet",
    "balance_quarterly": "quarterly_balance_sheet",
    "cashflow_annual": "cashflow",
    "cashflow_quarterly": "quarterly_cashflow",
}
INFO_FIELDS = [
    "marketCap", "trailingPE", "forwardPE", "priceToBook", "dividendYield",
    "returnOnEquity", "returnOnAssets", "debtToEquity", "currentRatio",
    "profitMargins", "operatingMargins", "revenueGrowth", "earningsGrowth",
    "freeCashflow", "operatingCashflow",
]


def main() -> None:
    if not WATCHLIST.exists():
        raise SystemExit(f"Create the watchlist first: {WATCHLIST}")
    universe = pd.read_csv(WATCHLIST).dropna(subset=["symbol"])
    needed = {"symbol", "company", "index"}
    if not needed.issubset(universe.columns):
        raise SystemExit(f"Watchlist needs columns: {', '.join(sorted(needed))}")
    if universe.empty:
        raise SystemExit("Watchlist is empty; add Yahoo symbols such as TCS.NS.")

    FUNDAMENTALS_DIR.mkdir(parents=True, exist_ok=True)
    retrieved_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    statement_rows = []
    metric_rows = []
    errors = []

    for _, company in universe.iterrows():
        symbol = str(company["symbol"]).strip()
        print(f"Collecting exploratory fundamentals for {symbol}...")
        try:
            ticker = yf.Ticker(symbol)
            for statement_name, attr in STATEMENT_TYPES.items():
                statement = getattr(ticker, attr)
                if statement is None or statement.empty:
                    continue
                for period in statement.columns:
                    for metric, value in statement[period].items():
                        statement_rows.append({
                            "Symbol": symbol,
                            "Company": company.get("company", ""),
                            "Index": company.get("index", ""),
                            "Statement": statement_name,
                            "Period": pd.Timestamp(period).date().isoformat(),
                            "Metric": str(metric),
                            "Value": pd.to_numeric(value, errors="coerce"),
                            "Unit": "as reported by provider; verify filing units",
                            "Source": "Yahoo Finance (secondary)",
                            "RetrievedAtUTC": retrieved_at,
                        })
            info = ticker.get_info()
            row = {
                "Symbol": symbol,
                "Company": company.get("company", ""),
                "Index": company.get("index", ""),
                "RetrievedAtUTC": retrieved_at,
                "Source": "Yahoo Finance (secondary)",
                "SourceURL": f"https://finance.yahoo.com/quote/{symbol}/",
            }
            row.update({field: info.get(field) for field in INFO_FIELDS})
            metric_rows.append(row)
        except Exception as exc:
            errors.append(f"{symbol}: {exc}")

    pd.DataFrame(statement_rows).to_csv(FUNDAMENTALS_DIR / "company_statements.csv", index=False)
    pd.DataFrame(metric_rows).to_csv(FUNDAMENTALS_DIR / "company_metrics_snapshot.csv", index=False)
    print(f"Wrote {len(statement_rows)} statement values and {len(metric_rows)} metric snapshots.")
    if errors:
        print("Some symbols failed (other symbols were saved):\n- " + "\n- ".join(errors))
        raise RuntimeError(f"Fundamentals collection had {len(errors)} failures")


if __name__ == "__main__":
    main()
