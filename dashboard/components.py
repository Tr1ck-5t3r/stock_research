"""Shared visual components and plotting helpers."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from dashboard.data_access import format_percent


def metric_card(label: str, value: str, help_text: str) -> None:
    st.metric(label=label, value=value, help=help_text)


def explain_metric(title: str, text: str) -> None:
    with st.expander(f"What does {title} mean?"):
        st.write(text)


def plot_line(
    frame: pd.DataFrame,
    *,
    x: str,
    y: str,
    color: str | None = None,
    title: str,
    y_title: str | None = None,
    percent_axis: bool = False,
) -> go.Figure:
    fig = px.line(frame, x=x, y=y, color=color, title=title)
    fig.update_layout(
        xaxis_title="Date",
        yaxis_title=y_title or y,
        legend_title_text="Series" if color else None,
        hovermode="x unified",
        margin=dict(l=12, r=12, t=60, b=12),
    )
    if percent_axis:
        fig.update_yaxes(tickformat=".0%")
    return fig


def show_latest_comparison(data: dict[str, pd.DataFrame]) -> None:
    comparison = data["comparison"]
    if comparison.empty:
        st.info("No overlapping official and Yahoo price-index observations to compare yet.")
        return
    latest = comparison.sort_values("Date").groupby("Index", as_index=False).tail(1)
    latest = latest.sort_values("Index")
    latest["Difference %"] = pd.to_numeric(latest["Difference %"], errors="coerce")
    display = latest[["Index", "Date", "Difference %", "Status"]].copy()
    display["Difference %"] = display["Difference %"].map(lambda value: format_percent(value / 100))
    st.dataframe(display, hide_index=True, width="stretch")

