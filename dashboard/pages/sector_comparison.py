"""Compare broad-market segments and sector price indexes on common dates."""

import pandas as pd
import plotly.express as px
import streamlit as st

from dashboard.data_access import load_dashboard_data


COMPARISON_NAMES = [
    "NIFTY 500", "NIFTY NEXT 50", "NIFTY MIDCAP 150", "NIFTY SMALLCAP 250",
    "NIFTY BANK", "NIFTY IT", "NIFTY AUTO", "NIFTY PHARMA", "NIFTY FMCG",
]


def render() -> None:
    st.title("Index comparison")
    st.caption("Compare broad-market segments and sectors with NIFTY 50 over common dates.")
    try:
        data = load_dashboard_data()
    except (FileNotFoundError, RuntimeError, ValueError) as exc:
        st.error(str(exc))
        st.stop()

    segment_defaults = ["NIFTY 500", "NIFTY NEXT 50", "NIFTY MIDCAP 150", "NIFTY SMALLCAP 250"]
    names = st.multiselect("Indexes", COMPARISON_NAMES, default=segment_defaults)
    period = st.selectbox("Lookback", ["1 year", "3 years", "5 years", "All available"], index=1)
    days = {"1 year": 365, "3 years": 365 * 3, "5 years": 365 * 5, "All available": None}[period]
    daily = data["daily"]
    names = ["NIFTY 50", *names]
    frame = daily[daily["index_name"].isin(names) & daily["series_type"].eq("PR")].copy()
    latest_date = frame["observation_date"].max()
    start = frame["observation_date"].min() if days is None else latest_date - pd.Timedelta(days=days)
    frame = frame[frame["observation_date"].ge(start)]
    common_start = frame.groupby("index_name")["observation_date"].min().max()
    frame = frame[frame["observation_date"].ge(common_start)].sort_values("observation_date")
    frame["Rebased Value"] = frame.groupby("index_name")["close"].transform(lambda values: 100 * values / values.iloc[0])

    if frame.empty:
        st.info("There is not enough overlapping history for this comparison.")
        return

    fig = px.line(frame, x="observation_date", y="Rebased Value", color="index_name", title="Common-date comparison (start = 100)")
    fig.update_layout(xaxis_title="Date", yaxis_title="Rebased index level", hovermode="x unified", legend_title="Index")
    st.plotly_chart(fig, use_container_width=True)
    st.caption(f"All series are rebased to 100 from {common_start:%d %b %Y}, the first date shared by every selected index. These are PR series and exclude ordinary dividends.")

    end_rows = frame.sort_values("observation_date").groupby("index_name", as_index=False).tail(1).copy()
    end_rows["Change since common start"] = end_rows["Rebased Value"] / 100 - 1
    end_rows = end_rows.sort_values("Change since common start", ascending=False)
    st.dataframe(end_rows[["index_name", "observation_date", "Rebased Value", "Change since common start"]], hide_index=True, width="stretch", column_config={
        "index_name": "Index",
        "observation_date": st.column_config.DateColumn("Latest observation", format="YYYY-MM-DD"),
        "Rebased Value": st.column_config.NumberColumn(format="%.2f"),
        "Change since common start": st.column_config.NumberColumn(format="%.1%"),
    })
    st.info("Mid-cap and small-cap indexes represent different company-size segments; sector indexes are concentrated by industry. Smaller companies can be more volatile and less liquid. Past relative performance does not predict which segment will lead next.")
