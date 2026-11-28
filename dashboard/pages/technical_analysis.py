"""Technical and historical risk measures for a selected index."""

import plotly.graph_objects as go
import streamlit as st

from dashboard.data_access import format_percent, load_dashboard_data


def render() -> None:
    st.title("Technical analysis")
    st.caption("Historical trend and risk measures. No signal here is a buy or sell recommendation.")
    try:
        data = load_dashboard_data()
    except (FileNotFoundError, RuntimeError, ValueError) as exc:
        st.error(str(exc))
        st.stop()

    daily = data["daily"]
    options = sorted({(row.index_name, row.series_type) for row in daily[["index_name", "series_type"]].drop_duplicates().itertuples(index=False)})
    default = options.index(("NIFTY 50", "TRI")) if ("NIFTY 50", "TRI") in options else 0
    selected = st.selectbox("Index and series", options, index=default, format_func=lambda item: f"{item[0]} · {item[1]}")
    frame = daily[daily["index_name"].eq(selected[0]) & daily["series_type"].eq(selected[1])].sort_values("observation_date")
    summary = data["summary"]
    summary = summary[summary["Index"].eq(selected[0]) & summary["Series Type"].eq(selected[1])]

    if not summary.empty:
        row = summary.iloc[0]
        columns = st.columns(4)
        columns[0].metric("1-year realized volatility", format_percent(row["Volatility 1Y"]))
        columns[1].metric("1-year maximum drawdown", format_percent(row["Max Drawdown 1Y"]))
        columns[2].metric("Price vs 50-session avg.", format_percent(row["Price vs SMA 50"]))
        columns[3].metric("Price vs 200-session avg.", format_percent(row["Price vs SMA 200"]))

    fig = go.Figure()
    fig.add_trace(go.Scatter(x=frame["observation_date"], y=frame["close"], name="Close", mode="lines"))
    fig.add_trace(go.Scatter(x=frame["observation_date"], y=frame["sma_50"], name="50-session average", mode="lines"))
    fig.add_trace(go.Scatter(x=frame["observation_date"], y=frame["sma_200"], name="200-session average", mode="lines"))
    fig.update_layout(title=f"{selected[0]} {selected[1]}: level and moving averages", xaxis_title="Date", yaxis_title="Index level", hovermode="x unified")
    st.plotly_chart(fig, use_container_width=True)

    risk = frame[["observation_date", "volatility_1y", "drawdown_1y", "drawdown"]].melt(
        id_vars="observation_date", var_name="Measure", value_name="Value"
    )
    risk = risk[risk["Measure"].isin(["volatility_1y", "drawdown_1y"])]
    risk["Measure"] = risk["Measure"].map({"volatility_1y": "1-year realized volatility", "drawdown_1y": "1-year drawdown"})
    risk_fig = go.Figure()
    for name, group in risk.groupby("Measure"):
        risk_fig.add_trace(go.Scatter(x=group["observation_date"], y=group["Value"], name=name, mode="lines"))
    risk_fig.update_layout(title="Rolling one-year risk measures", xaxis_title="Date", yaxis_title="Return fraction", yaxis_tickformat=".0%", hovermode="x unified")
    st.plotly_chart(risk_fig, use_container_width=True)

    st.markdown("**How to read these:** volatility describes past return variability; drawdown measures declines from a prior high; moving averages summarize earlier levels and lag changes. None predicts future returns.")
    st.info("RSI is not in the current research pipeline. It will be added only after its formula and warm-up period are documented and reconciled with the analysis calculations.")
