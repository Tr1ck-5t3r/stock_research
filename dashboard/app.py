"""Entry point for the local Indian Stock Market Research Lab dashboard."""

import sys
from pathlib import Path

import streamlit as st

# Streamlit Cloud can execute this file with `dashboard/` as the script path,
# which does not always put the repository root on sys.path. Add it explicitly
# so both `dashboard.*` and the existing `src.*` project imports resolve.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from dashboard.pages.data_quality import render as data_quality
from dashboard.pages.index_explorer import render as index_explorer
from dashboard.pages.market_overview import render as market_overview
from dashboard.pages.macro_explorer import render as macro_explorer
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
    st.Page(macro_explorer, title="Macro Detail", url_path="macro-detail", icon="🌐"),
    st.Page(sector_comparison, title="Index Comparison", url_path="index-comparison", icon="📊"),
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
