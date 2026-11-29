"""History and metadata for an individual macro observation series."""
import pandas as pd
import plotly.express as px
import streamlit as st

from dashboard.data_access import load_dashboard_data


def render() -> None:
    st.title("Macro detail")
    st.caption("Explore one macro series, its history, units and source.")
    try:
        macro = load_dashboard_data()["macro"]
    except (FileNotFoundError, RuntimeError, ValueError) as exc:
        st.error(str(exc))
        st.stop()
    if macro.empty:
        st.info("No macro observations are stored yet.")
        return

    series = sorted(set(zip(macro["indicator_id"], macro["source"])))
    selected = st.selectbox("Indicator and source", series, format_func=lambda x: f"{x[0].replace('_', ' ').title()} · {x[1]}")
    frame = macro[macro["indicator_id"].eq(selected[0]) & macro["source"].eq(selected[1])].sort_values("observation_date").copy()
    first, last = frame["observation_date"].min(), frame["observation_date"].max()
    col1, col2, col3 = st.columns(3)
    col1.metric("Latest value", f"{frame.iloc[-1]['value']:,.4f} {frame.iloc[-1]['unit']}")
    col2.metric("Latest observation", last.strftime("%d %b %Y"))
    col3.metric("Observations", f"{len(frame):,}")
    fig = px.line(frame, x="observation_date", y="value", title=f"{selected[0].replace('_', ' ').title()} · {selected[1]}")
    fig.update_layout(xaxis_title="Date", yaxis_title=frame.iloc[-1]["unit"], hovermode="x unified")
    st.plotly_chart(fig, use_container_width=True)
    st.caption(f"Source: {frame.iloc[-1]['source_url']} · Available history: {first:%Y-%m-%d} to {last:%Y-%m-%d}")
    st.download_button("Download this series as CSV", frame.to_csv(index=False, date_format="%Y-%m-%d").encode(), file_name=f"{selected[0].lower()}_history.csv", mime="text/csv")
    st.dataframe(frame.sort_values("observation_date", ascending=False), hide_index=True, width="stretch")
