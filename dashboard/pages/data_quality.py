"""Data coverage, source comparisons and pipeline status."""

import pandas as pd
import streamlit as st

from dashboard.components import show_latest_comparison
from dashboard.data_access import format_timestamp, load_dashboard_data, latest_market_date


def render() -> None:
    st.title("Data quality centre")
    st.caption("Check dates, source differences and recent pipeline status before interpreting a chart.")
    try:
        data = load_dashboard_data()
    except (FileNotFoundError, RuntimeError, ValueError) as exc:
        st.error(str(exc))
        st.stop()

    primary = data["observations"].query("source == 'nifty_indices'")
    market_date = latest_market_date(data)
    st.metric("Latest official observation", market_date.strftime("%Y-%m-%d") if pd.notna(market_date) else "—")

    st.subheader("Historical coverage")
    coverage = data["coverage"].copy()
    st.dataframe(coverage, hide_index=True, width="stretch", column_config={
        "Actual Years Available": st.column_config.NumberColumn(format="%.3f"),
        "CAGR Actual Coverage": st.column_config.NumberColumn(format="%.1%"),
    })
    st.caption("Coverage reports the actual first and last observations. CAGR is calculated over that exact span and does not describe the path or future returns.")

    st.subheader("Latest Yahoo cross-checks")
    show_latest_comparison(data)
    st.caption("Yahoo is a secondary comparison source. A REVIEW status signals a difference over the project's threshold; it is a data-quality flag, not a market signal.")

    st.subheader("Long date gaps and row checks")
    quality = data["quality"].copy()
    st.dataframe(quality, hide_index=True, width="stretch")
    st.caption("Gaps over five calendar days are flagged for inspection. Weekends and exchange holidays are expected closures; this summary is not a complete missing-session audit.")

    st.subheader("Recent pipeline runs")
    runs = data["runs"].copy()
    if runs.empty:
        st.info("No pipeline run records are in the database yet.")
    else:
        runs["Finished (IST)"] = runs["finished_at_utc"].map(format_timestamp)
        st.dataframe(runs[["Finished (IST)", "status", "message"]], hide_index=True, width="stretch")

