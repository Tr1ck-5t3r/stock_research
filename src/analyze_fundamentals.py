"""Derive simple, transparent ratios from Yahoo's annual statement labels."""

import re

import pandas as pd

from src.config import BASE_DIR, REPORT_DIR

STATEMENTS = BASE_DIR / "data" / "raw" / "fundamentals" / "company_statements.csv"
METRICS = BASE_DIR / "data" / "raw" / "fundamentals" / "company_metrics_snapshot.csv"


def key(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(text).lower())


def value_for(values: dict[str, float], *labels: str) -> float:
    for label in labels:
        if key(label) in values:
            return values[key(label)]
    return float("nan")


def main() -> None:
    if not STATEMENTS.exists():
        raise SystemExit("Missing company statements. Run python -m src.collect_fundamentals first.")
    raw = pd.read_csv(STATEMENTS, parse_dates=["Period"])
    annual = raw[raw["Statement"].isin(["income_annual", "balance_annual", "cashflow_annual"])]
    rows = []
    for symbol, company_rows in annual.groupby("Symbol"):
        period_maps: dict[str, dict[str, float]] = {}
        meta = company_rows.iloc[-1]
        for period, period_rows in company_rows.groupby(company_rows["Period"].dt.year):
            values = {}
            for _, item in period_rows.iterrows():
                values[key(item["Metric"])] = pd.to_numeric(item["Value"], errors="coerce")
            period_maps[str(period)] = values

        years = sorted(period_maps)
        previous = period_maps[years[-2]] if len(years) > 1 else {}
        current = period_maps[years[-1]] if years else {}
        revenue = value_for(current, "Total Revenue", "Operating Revenue")
        prior_revenue = value_for(previous, "Total Revenue", "Operating Revenue")
        net_income = value_for(current, "Net Income", "Net Income Common Stockholders", "Net Income Including Noncontrolling Interests")
        prior_net_income = value_for(previous, "Net Income", "Net Income Common Stockholders", "Net Income Including Noncontrolling Interests")
        operating_income = value_for(current, "Operating Income", "EBIT")
        total_debt = value_for(current, "Total Debt", "Long Term Debt And Capital Lease Obligation")
        equity = value_for(current, "Stockholders Equity", "Total Equity Gross Minority Interest", "Total Stockholder Equity")
        interest = value_for(current, "Interest Expense Non Operating", "Interest Expense")
        operating_cash = value_for(current, "Operating Cash Flow", "Cash Flow From Continuing Operating Activities")
        capex = value_for(current, "Capital Expenditure", "Capital Expenditures")

        def ratio(numerator: float, denominator: float) -> float:
            return numerator / denominator if pd.notna(numerator) and pd.notna(denominator) and denominator != 0 else float("nan")

        def growth(current_value: float, previous_value: float) -> float:
            # Growth from a zero/negative base is not a useful percentage signal.
            return ratio(current_value - previous_value, previous_value) if pd.notna(previous_value) and previous_value > 0 else float("nan")

        rows.append({
            "As Of Fiscal Year": years[-1] if years else None,
            "Symbol": symbol,
            "Company": meta.get("Company", ""),
            "Index": meta.get("Index", ""),
            "Revenue Growth YoY": growth(revenue, prior_revenue),
            "Net Income Growth YoY": growth(net_income, prior_net_income),
            "Net Margin": ratio(net_income, revenue),
            "Operating Margin": ratio(operating_income, revenue),
            "Debt / Equity": ratio(total_debt, equity),
            "Interest Coverage": ratio(operating_income, abs(interest) if pd.notna(interest) else interest),
            "Operating Cash Flow / Net Income": ratio(operating_cash, net_income),
            "Free Cash Flow": operating_cash + capex if pd.notna(operating_cash) and pd.notna(capex) else float("nan"),
            "Provider": "Yahoo Finance (secondary); verify from filings",
        })
    result = pd.DataFrame(rows)
    if METRICS.exists():
        provider_metrics = pd.read_csv(METRICS)
        keep = ["Symbol", "RetrievedAtUTC", "SourceURL", "marketCap", "trailingPE", "forwardPE", "priceToBook", "dividendYield", "returnOnEquity", "returnOnAssets", "debtToEquity", "currentRatio", "profitMargins", "operatingMargins"]
        result = result.merge(provider_metrics[[column for column in keep if column in provider_metrics.columns]], on="Symbol", how="left")
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    path = REPORT_DIR / "fundamental_ratio_snapshot.csv"
    result.to_csv(path, index=False)
    print(f"Wrote exploratory statement ratios for {len(result)} companies to {path}.")


if __name__ == "__main__":
    main()
