"""Historical index explorer page."""

from datetime import date

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from dashboard.data_access import load_dashboard_data


def render() -> None:
    st.title("Index explorer")
    st.caption("Inspect one official index series over a selected period and download the visible data.")
    try:
        data = load_dashboard_data()
    except (FileNotFoundError, RuntimeError, ValueError) as exc:
        st.error(str(exc))
        st.stop()

    daily = data["daily"]
    available = daily[["index_name", "series_type"]].drop_duplicates().sort_values(["index_name", "series_type"])
    choices = [(row.index_name, row.series_type) for row in available.itertuples(index=False)]
    default = choices.index(("NIFTY 50", "TRI")) if ("NIFTY 50", "TRI") in choices else 0
    selected = st.selectbox("Index and series", choices, index=default, format_func=lambda item: f"{item[0]} · {item[1]}")
    series = daily[daily["index_name"].eq(selected[0]) & daily["series_type"].eq(selected[1])].sort_values("observation_date")
    first = pd.Timestamp(series["observation_date"].min()).date()
    last = pd.Timestamp(series["observation_date"].max()).date()
    period = st.selectbox("Period", ["1 year", "3 years", "5 years", "All available", "Custom"], key="explorer_period")
    if period == "Custom":
        dates = st.date_input("Date range", value=(max(first, last.replace(year=max(first.year, last.year - 1))), last), min_value=first, max_value=last)
        if isinstance(dates, tuple) and len(dates) == 2:
            start_date, end_date = dates
        else:
            start_date, end_date = first, last
    else:
        years = {"1 year": 1, "3 years": 3, "5 years": 5, "All available": None}[period]
        start_date = first if years is None else max(first, date(last.year - years, last.month, min(last.day, 28)))
        end_date = last

    selected_data = series[series["observation_date"].between(pd.Timestamp(start_date), pd.Timestamp(end_date))].copy()
    if selected_data.empty:
        st.info("No observations fall in this date range.")
        return

    first_close = float(selected_data.iloc[0]["close"])
    last_close = float(selected_data.iloc[-1]["close"])
    period_return = last_close / first_close - 1 if first_close else float("nan")
    cols = st.columns(4)
    cols[0].metric("Observations", f"{len(selected_data):,}")
    cols[1].metric("Change in selected period", f"{period_return:.1%}" if pd.notna(period_return) else "—")
    cols[2].metric("First close", f"{first_close:,.2f}")
    cols[3].metric("Latest close", f"{last_close:,.2f}")

    fig = go.Figure()
    fig.add_trace(go.Scatter(x=selected_data["observation_date"], y=selected_data["close"], name="Close", mode="lines"))
    fig.add_trace(go.Scatter(x=selected_data["observation_date"], y=selected_data["sma_50"], name="50-session average", mode="lines"))
    fig.add_trace(go.Scatter(x=selected_data["observation_date"], y=selected_data["sma_200"], name="200-session average", mode="lines"))
    fig.update_layout(title=f"{selected[0]} {selected[1]}", xaxis_title="Date", yaxis_title="Index level", hovermode="x unified", legend_title="Series")
    st.plotly_chart(fig, use_container_width=True)
    st.caption("The moving averages summarize past index levels and lag changes. They are descriptive measures, not standalone trading rules.")

    selected_data["Cumulative return"] = selected_data["close"] / first_close - 1
    st.download_button(
        "Download selected observations as CSV",
        data=selected_data.to_csv(index=False, date_format="%Y-%m-%d").encode("utf-8"),
        file_name=f"{selected[0].lower().replace(' ', '_')}_{selected[1].lower()}_observations.csv",
        mime="text/csv",
    )
    st.dataframe(selected_data[["observation_date", "close", "daily_return", "return_1m", "return_3m", "return_1y", "volatility_1y", "drawdown", "sma_50", "sma_200"]].tail(100), hide_index=True, width="stretch")
