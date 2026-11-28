"""Market overview page."""

import pandas as pd
import plotly.express as px
import streamlit as st

from dashboard.components import explain_metric, metric_card
from dashboard.data_access import (
    format_number,
    format_percent,
    freshness_label,
    latest_market_date,
    latest_run,
    load_dashboard_data,
)


def render() -> None:
    st.title("Market overview")
    st.caption("A dated summary of the Nifty market data collected by this project.")
    try:
        data = load_dashboard_data()
    except (FileNotFoundError, RuntimeError, ValueError) as exc:
        st.error(str(exc))
        st.stop()

    market_date = latest_market_date(data)
    freshness, freshness_state = freshness_label(market_date)
    latest = data["summary"].sort_values(["Index", "Series Type"])
    nifty = latest[latest["Index"].eq("NIFTY 50")].set_index("Series Type")

    status_col, date_col, run_col = st.columns(3)
    with status_col:
        st.metric("Data status", freshness)
    with date_col:
        st.metric("Latest market date", market_date.strftime("%d %b %Y") if pd.notna(market_date) else "—")
    with run_col:
        run = latest_run(data)
        st.metric("Last pipeline run", str(run["status"]).title() if run is not None else "No run record")

    if freshness_state == "warning":
        st.warning("The saved official data may be stale. Check the scheduled run and the Data Quality Centre.")

    if "PR" in nifty.index:
        pr = nifty.loc["PR"]
        tri = nifty.loc["TRI"] if "TRI" in nifty.index else None
        cols = st.columns(4)
        with cols[0]:
            metric_card("NIFTY 50 PR close", format_number(pr["Close"]), "Price index level; dividends are not included.")
        with cols[1]:
            metric_card("NIFTY 50 PR · 1Y", format_percent(pr["Return 1Y"]), "Change over roughly 252 market sessions; historical, not a forecast.")
        with cols[2]:
            metric_card("NIFTY 50 TRI close", format_number(tri["Close"]) if tri is not None else "—", "Total-return index level; includes reinvested dividends per index methodology.")
        with cols[3]:
            metric_card("NIFTY 50 TRI · 1Y", format_percent(tri["Return 1Y"]) if tri is not None else "—", "Dividend-inclusive historical change over roughly 252 market sessions.")

    explain_metric("PR and TRI", "PR (Price Return) tracks index price changes. TRI (Total Return Index) also accounts for dividends reinvested according to the index methodology. A fund's own return can still differ because of fees, tracking difference and other costs.")
    explain_metric("CAGR", "Compound annual growth rate is a smoothed start-to-end annualized rate. It does not show the path taken or the ups and downs along the way.")
    explain_metric("Volatility", "Annualized realized volatility describes how much past daily returns varied over the measured window. It is not a probability or prediction of future losses.")
    explain_metric("Drawdown", "Drawdown is the fall from a previous high. The one-year figure uses a rolling 252-session high; historical drawdown and one-year drawdown answer different questions.")

    st.subheader("Recent relative performance")
    window = st.selectbox("Lookback", ["1 year", "3 years", "5 years", "All available"], index=0, key="overview_lookback")
    days = {"1 year": 365, "3 years": 365 * 3, "5 years": 365 * 5, "All available": None}[window]
    daily = data["daily"]
    names = ["NIFTY 50", "NIFTY NEXT 50", "NIFTY BANK", "NIFTY IT", "NIFTY AUTO", "NIFTY PHARMA", "NIFTY FMCG"]
    chosen = daily[daily["index_name"].isin(names) & daily["series_type"].eq("PR")].copy()
    end = chosen["observation_date"].max()
    start = chosen["observation_date"].min() if days is None else end - pd.Timedelta(days=days)
    chosen = chosen[chosen["observation_date"].ge(start)]
    common_start = chosen.groupby("index_name")["observation_date"].min().max()
    chosen = chosen[chosen["observation_date"].ge(common_start)].sort_values("observation_date")
    chosen["Rebased Value"] = chosen.groupby("index_name")["close"].transform(lambda series: 100 * series / series.iloc[0])
    if not chosen.empty:
        fig = px.line(chosen, x="observation_date", y="Rebased Value", color="index_name", title="Price indexes rebased to 100 on a shared start date")
        fig.update_layout(xaxis_title="Date", yaxis_title="Index value (start = 100)", hovermode="x unified", legend_title="Index")
        st.plotly_chart(fig, use_container_width=True)
        st.caption(f"Common comparison starts {common_start:%d %b %Y}. These are price-return (PR) indexes; the sector indexes are not the whole market.")

    st.subheader("Latest official snapshots")
    display = latest[["Date", "Index", "Series Type", "Close", "Return 1M", "Return 3M", "Return 1Y", "Volatility 1Y", "Max Drawdown 1Y"]].copy()
    st.dataframe(display, hide_index=True, width="stretch", column_config={
        "Date": st.column_config.DateColumn(format="YYYY-MM-DD"),
        "Return 1M": st.column_config.NumberColumn(format="%.1%"),
        "Return 3M": st.column_config.NumberColumn(format="%.1%"),
        "Return 1Y": st.column_config.NumberColumn(format="%.1%"),
        "Volatility 1Y": st.column_config.NumberColumn(format="%.1%"),
        "Max Drawdown 1Y": st.column_config.NumberColumn(format="%.1%"),
    })
    st.caption("The table displays the latest available official observation for each index/series. Returns and risk measures describe historical data only.")

    run = latest_run(data)
    if run is not None:
        st.caption(f"Last pipeline run: {run['status']} · {run['finished_at_utc'] or run['started_at_utc']} UTC")
