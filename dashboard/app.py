"""Entry point for the local Indian Stock Market Research Lab dashboard."""

import streamlit as st

from dashboard.pages.data_quality import render as data_quality
from dashboard.pages.index_explorer import render as index_explorer
from dashboard.pages.market_overview import render as market_overview
from dashboard.pages.sector_comparison import render as sector_comparison
from dashboard.pages.technical_analysis import render as technical_analysis


st.set_page_config(
    page_title="Indian Stock Market Research Lab",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="expanded",
)

market_pages = [
    st.Page(market_overview, title="Market Overview", url_path="market-overview", icon="🏠", default=True),
    st.Page(index_explorer, title="Index Explorer", url_path="index-explorer", icon="🔎"),
    st.Page(sector_comparison, title="Sector Comparison", url_path="sector-comparison", icon="📊"),
    st.Page(technical_analysis, title="Technical Analysis", url_path="technical-analysis", icon="📉"),
]
system_pages = [
    st.Page(data_quality, title="Data Quality Centre", url_path="data-quality", icon="🧭"),
]
page = st.navigation({"Market Intelligence": market_pages, "System": system_pages})
with st.sidebar:
    st.markdown("### Indian Stock Market Research Lab")
    st.caption("Educational research dashboard · NIFTY market scope")
    if st.button("Refresh data", use_container_width=True):
        st.cache_data.clear()
        st.rerun()
    st.divider()
    st.caption("Data from official Nifty Indices; Yahoo Finance is shown only as a secondary cross-check.")
page.run()
