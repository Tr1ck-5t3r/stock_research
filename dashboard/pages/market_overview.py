"""Low-clutter latest-value dashboard home."""
import pandas as pd
import plotly.express as px
import streamlit as st

from dashboard.data_access import load_dashboard_data


def _latest_trend(frame: pd.DataFrame, key: str, value: str, date: str) -> pd.DataFrame:
    if frame.empty:
        return pd.DataFrame()
    rows = frame.sort_values(date).groupby(key, sort=True).tail(2).copy()
    rows["Previous"] = rows.groupby(key)[value].shift(1)
    latest = rows.groupby(key, as_index=False).tail(1).copy()
    latest["Change %"] = latest[value].div(latest["Previous"]).sub(1)
    latest["Trend"] = latest["Change %"].apply(
        lambda x: "Up" if pd.notna(x) and x > 0 else ("Down" if pd.notna(x) and x < 0 else "Flat" if pd.notna(x) else "—")
    )
    return latest


def render() -> None:
    st.title("Market overview")
    st.caption("Latest values and direction versus the previous available observation. Open a detail page for history and context.")
    try:
        data = load_dashboard_data()
    except (FileNotFoundError, RuntimeError, ValueError) as exc:
        st.error(str(exc))
        st.stop()

    index_frame = data["observations"].query("source == 'nifty_indices'").copy()
    index_frame["Series"] = index_frame["index_name"] + " · " + index_frame["series_type"]
    index_latest = _latest_trend(index_frame, "Series", "close", "observation_date")
    macro_frame = data["macro"].copy()
    if not macro_frame.empty:
        macro_frame["Series"] = macro_frame["indicator_id"].str.replace("_", " ").str.title() + " · " + macro_frame["source"]
    macro_latest = _latest_trend(macro_frame, "Series", "value", "observation_date")
    view = st.radio("Overview display", ["Graphical", "Tabular"], horizontal=True, key="overview_display")

    st.subheader("NIFTY indexes")
    if index_latest.empty:
        st.info("No official index observations are available yet.")
    elif view == "Graphical":
        chart = index_latest.copy()
        chart["Change %"] *= 100
        fig = px.bar(chart.sort_values("Change %"), x="Change %", y="Series", color="Trend", orientation="h",
                     custom_data=["close", "observation_date"], color_discrete_map={"Up": "#16876b", "Down": "#cc5a52", "Flat": "#8a94a6"},
                     labels={"Change %": "Change vs previous observation (%)", "Series": "Index"})
        fig.update_traces(hovertemplate="%{y}<br>Latest: %{customdata[0]:,.2f}<br>Change: %{x:+.2f}%<br>Date: %{customdata[1]|%Y-%m-%d}<extra></extra>")
        fig.add_vline(x=0, line_color="#8a94a6", line_width=1)
        fig.update_layout(height=max(300, 34 * len(chart)), showlegend=False, margin=dict(l=8, r=8, t=10, b=10))
        st.plotly_chart(fig, use_container_width=True)
    else:
        show = index_latest.rename(columns={"Series": "Index / series", "observation_date": "Date", "close": "Latest value"})
        show["Change %"] *= 100
        st.dataframe(show[["Index / series", "Date", "Latest value", "Trend", "Change %"]], hide_index=True, width="stretch", column_config={
            "Date": st.column_config.DateColumn(format="YYYY-MM-DD"),
            "Latest value": st.column_config.NumberColumn(format="%,.2f"),
            "Change %": st.column_config.NumberColumn(format="%+.2f%%"),
        })

    st.subheader("Macro observations")
    if macro_latest.empty:
        st.info("No macro observations are stored yet. Run the macro collector to populate this table.")
    elif view == "Graphical":
        chart = macro_latest.copy()
        chart["Change %"] *= 100
        fig = px.bar(chart.sort_values("Change %"), x="Change %", y="Series", color="Trend", orientation="h",
                     custom_data=["value", "unit", "observation_date"], color_discrete_map={"Up": "#16876b", "Down": "#cc5a52", "Flat": "#8a94a6"},
                     labels={"Change %": "Change vs previous observation (%)", "Series": "Indicator"})
        fig.update_traces(hovertemplate="%{y}<br>Latest: %{customdata[0]:,.4f} %{customdata[1]}<br>Change: %{x:+.2f}%<br>Date: %{customdata[2]|%Y-%m-%d}<extra></extra>")
        fig.add_vline(x=0, line_color="#8a94a6", line_width=1)
        fig.update_layout(height=max(250, 34 * len(chart)), showlegend=False, margin=dict(l=8, r=8, t=10, b=10))
        st.plotly_chart(fig, use_container_width=True)
    else:
        show = macro_latest.rename(columns={"observation_date": "Date", "value": "Latest value", "unit": "Unit", "source": "Source"})
        show["Change %"] *= 100
        st.dataframe(show[["Series", "Date", "Latest value", "Unit", "Trend", "Change %", "Source"]], hide_index=True, width="stretch", column_config={
            "Date": st.column_config.DateColumn(format="YYYY-MM-DD"),
            "Latest value": st.column_config.NumberColumn(format="%,.4f"),
            "Change %": st.column_config.NumberColumn(format="%+.2f%%"),
        })
    st.caption("Trend compares each series with its previous stored observation. This is a historical direction indicator, not a forecast or investment recommendation.")
