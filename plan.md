# Indian Nifty Research Dashboard: Updated Plan

This plan reflects the infrastructure that is already in `E:\stock_research`. The next milestone is a beginner-friendly **Streamlit market dashboard**, with Notion as the central research workspace and integration point. The historical backfill has been run; normal scheduled collection can continue while dashboard work proceeds.

The dashboard is an educational research aid. It should explain what each measure means and show its source and date. It must not present indicators as automatic buy/sell signals or personalized investment advice.

## 1. Current project: built and in use

| Area | Current implementation | Dashboard implication |
|---|---|---|
| Market universe | NIFTY 50, NIFTY 500, NIFTY NEXT 50, NIFTY MIDCAP 150, NIFTY SMALLCAP 250, NIFTY BANK, NIFTY IT, NIFTY AUTO, NIFTY PHARMA, NIFTY FMCG, plus NIFTY 50 TRI | The three new official PR series are configured but still need their initial backfill into Neon. NIFTY 50 also has TRI. Yahoo checks remain limited to indexes with configured Yahoo tickers. |
| Collection | `src/download_indices.py`; official Nifty Indices history is primary, Yahoo Finance is a separate PR cross-check | Preserve primary-source labels and show cross-check warnings as data-quality information. |
| Historical coverage | Backfill target begins 2016-11-28; each series reports its actual coverage | Use real start/end dates; do not imply every index has a full ten years if it did not exist or lacks data. |
| Storage | Immutable source CSV archives plus canonical Neon Postgres on the `production` branch; the migrated SQLite file remains locally as a read-only rollback copy | Neon Postgres is now the source of truth. `DATABASE_URL` (pooled) serves normal app traffic; `DATABASE_URL_UNPOOLED` is used for schema changes and migration. |
| Neon setup and migration | Neon CLI config is linked to `production`; deploy completed and pulled variables into the ignored local `.env`. The initial schema and existing SQLite backfill have been migrated. | Migration copied 37,083 observations and 2 run records. SQLite remains unchanged locally as a rollback copy. |
| Analysis and exports | `src/analyze_indices.py` writes `index_observations.parquet`, `index_indicators.parquet`/CSV, latest summary, coverage, source comparison, quality report and return correlation under `data/` | Reuse these outputs and calculations. Avoid duplicate calculations inside Notion. |
| Existing indicators | Daily, 1-month, 3-month and 1-year return; 1-year realized volatility; 50/200-session averages; price vs averages; drawdown; coverage CAGR | These are the initial dashboard measures. RSI, valuation, market breadth and rolling-return distributions are not yet implemented. |
| Notion | `src/notion_sync.py` upserts the latest row per index/series/date to the existing **Daily Index Snapshots** database, including indicators, coverage and official source link | Extend this integration for dashboard-friendly rollups only after preserving the existing snapshot workflow. The current sync does not backfill all ten years into Notion. |
| Streamlit dashboard | `dashboard/` provides Market Overview, Index Explorer, Index Comparison, Technical Analysis and Data Quality Centre. It reads Neon Postgres and reuses current analysis functions. | Python driver is pure-Python `pg8000`; the app reads with the pooled Neon URL. Python compilation, AppTest and a loopback health check passed before this index-universe extension. |
| Automation | `src/run_daily.py` is intended for Windows Task Scheduler at 6:30 PM IST; it checks sessions/freshness, runs collection and analysis, and syncs Notion when configured. | Keep this schedule. Pipeline data and run history now go to Neon Postgres; the old SQLite backup step has been retired. Confirm Neon restore/PITR availability for the account plan. |
| Fundamentals | Watchlist-based Yahoo Finance collection and ratio report exist as exploratory utilities | Treat these as secondary and unverified. Validate financial figures against company filings before showing them as conclusions. |

### Existing important paths

- `src/config.py`: index universe, history target, source and output paths.
- `src/download_indices.py`, `src/sources/`: data collection.
- `src/storage/`: raw archive helpers, Postgres schema and Neon data access.
- `src/migrate_sqlite_to_postgres.py`: repeatable read-only SQLite-to-Postgres migration.
- `src/analyze_indices.py`: reproducible index analysis and exports.
- `src/notion_sync.py`: current Notion snapshot upsert.
- `src/run_daily.py`: scheduled orchestration.
- `data/reports/latest_index_summary.csv`: one latest row per index/series.
- `data/reports/data_coverage.csv`: source coverage dates, years and CAGR.
- `data/reports/source_comparison.csv`: official vs Yahoo PR comparison.
- `data/reports/data_quality_report.csv`: row/validity/gap summary.
- `data/processed/index_indicators.parquet`: daily official indicator history.

## 2. Beginner guide: what the existing indices are for

| Series | What it represents | Useful question | Caution |
|---|---|---|---|
| NIFTY 50 PR | Price movement of the NIFTY 50 basket, excluding ordinary dividends | How has the headline large-company market price index moved? | Price-only returns understate an investor's dividend-inclusive return. |
| NIFTY 50 TRI | NIFTY 50 total-return series with dividends reinvested | What does a dividend-inclusive NIFTY 50 benchmark history look like? | It is a benchmark series, not the return of a particular fund after its fees/tracking difference. |
| NIFTY 500 PR | Broad 500-company index selected from the eligible universe using full market capitalization and average daily turnover | How does a much broader slice of eligible listed companies compare with NIFTY 50? | It is still an index, and constituents/weights change under methodology. |
| NIFTY NEXT 50 PR | NIFTY 100 companies outside NIFTY 50 | How has the next large-company segment behaved? | It is not simply a safer or guaranteed future version of NIFTY 50. |
| NIFTY MIDCAP 150 PR | Companies ranked 101–250 by full market capitalization within NIFTY 500 | Are mid-cap companies participating in market moves? | Mid-cap does not mean low risk; returns can differ sharply from large caps. |
| NIFTY SMALLCAP 250 PR | Companies ranked 251–500 within NIFTY 500 | How are smaller listed companies behaving relative to large and mid caps? | Small-cap investments can carry higher volatility and liquidity risk. |
| NIFTY BANK PR | Banking-sector index | How has the bank sector behaved relative to the broad benchmark? | Sector concentration makes it unsuitable as a whole-market proxy. |
| NIFTY IT PR | Information-technology sector index | How has the IT sector behaved relative to the broad benchmark? | Sector results can differ substantially from the overall market. |
| NIFTY AUTO PR | Automobile and related companies in the index methodology | How has the auto sector behaved? | It represents an index-defined sector basket, not every auto company. |
| NIFTY PHARMA PR | Pharmaceutical-sector index | How has the pharma sector behaved? | It does not represent all healthcare businesses. |
| NIFTY FMCG PR | Fast-moving consumer goods index | How has the FMCG sector behaved? | Sector concentration; not a whole-market proxy. |

For comparing index performance across different starting values, plot **rebased growth** (first shared date = 100) or cumulative total returns. Keep PR and TRI labels visible. Prefer TRI for dividend-inclusive benchmark comparisons when an appropriate TRI is available. Sector indexes help describe sector-relative behavior; they are not recommendations to buy that sector.

Sources for index definitions and methodology: [Nifty Indices historical data](https://www.niftyindices.com/reports/historical-data), [Nifty total-return explanation](https://www.niftyindices.com/resources/index-concepts/total-return-index), [Nifty equity methodology](https://www.niftyindices.com/Methodology/Method_NIFTY_Equity_Indices.pdf), [Nifty holiday calendar](https://www.niftyindices.com/resources/holiday-calendar). Review [Nifty Indices data terms](https://www.niftyindices.com/offerings/data-subscription) before redistribution or commercial use.

## 3. Dashboard objective and first release

Build a custom **Python Streamlit application** as the interactive analytics dashboard, and use Notion as the **central workspace** for research notes, the investment journal, selected snapshots, system notes and a link to (or, later, an embed of) the app. The first release answers:

1. What is the latest available date, and is the data current?
2. What happened to NIFTY 50 PR and TRI over recent periods?
3. How did the selected sectors and NIFTY NEXT 50 compare with NIFTY 50?
4. What do volatility, drawdown and moving averages mean, and what are their limits?
5. Is there a source disagreement or coverage gap that should make me cautious about reading the chart?

### First application navigation

These are pages in one application, not separate applications. Release only the first market pages initially; the other entries are future modules.

| Navigation group | Page | Release |
|---|---|---|
| Home | Market overview, latest date, primary KPIs and data status | MVP |
| Market Intelligence | Index Explorer | MVP |
| Market Intelligence | Sector Comparison | MVP |
| Market Intelligence | Technical Analysis | MVP, limited to existing indicators at first |
| System | Data Quality Centre | MVP |
| Research | Company Research, Funds/ETFs, Macro Analysis | Later, after trusted source coverage exists |
| Personal | Portfolio, Risk, Goals, Dividend Tracker | Later, only after reconciled personal data is available |
| Research | Screener or options analysis | Not planned for the first release |

### Market Dashboard sections

1. **Data status** — last observation date, data source, last successful run, coverage start/end and any `REVIEW` or stale-data flags.
2. **Headline benchmark** — NIFTY 50 PR and TRI latest close, daily/1M/3M/1Y returns, 1Y volatility, 1Y drawdown and distance from 50/200-session averages.
3. **Relative performance** — rebased NIFTY 50 TRI, NIFTY NEXT 50 and sector indexes over common selected periods. Explain the selected start date and whether values are PR or TRI.
4. **Risk and trend** — drawdown and volatility charts, with plain-language definitions and no directional signal labels.
5. **Coverage and data quality** — actual history span, missing/short-history caveats, and latest official/Yahoo comparison status.
6. **Learning notes** — short definitions and examples for return, CAGR, volatility, drawdown, moving average, PR and TRI.

### Initial application charts and tables

- A latest-snapshot table filtered to the most recent date.
- A line chart of NIFTY 50 TRI and PR, clearly labeled; choose one normalized scale if plotting both together.
- A relative-performance line chart with series rebased to 100 on a common date.
- Sector return comparison for 1M, 3M and 1Y, labeled as historical returns.
- A drawdown chart for the selected benchmark.
- A coverage/data-quality table.

The Streamlit app can display the full daily history from Neon Postgres/Parquet in interactive charts. Notion native charts remain optional for small summary datasets; Notion currently limits charts to 200 groups per axis, so a ten-year daily series should not be pushed there. A monthly Notion rollup (about 120 points over ten years) is a possible complement, not a prerequisite for the app. Confirm current chart availability and workspace plan before relying on native Notion charts. See [Notion chart views](https://www.notion.com/help/charts).

## 4. Application, data and Notion design

### Keep the existing source-of-truth boundary

```text
Official Nifty history + Yahoo PR cross-check
                 -> immutable raw CSV archives
                 -> Neon Postgres canonical data
                 -> Python indicators and monthly rollups
                 -> Parquet/CSV reports
                 -> Streamlit application (interactive analytics)
                 -> selected daily/monthly Notion reporting and links
```

- Continue storing all historical observations in Neon Postgres and preserving source responses in the archive.
- Do not copy the complete daily ten-year time series into Notion. The existing sync publishes current snapshots and is not a historical importer.
- Add a deterministic monthly summary export from canonical official observations. Keep both the source date and aggregation rule (for example, month-end observation) in the output.
- Keep each index and series type distinct. Never merge PR and TRI into one value series.
- Keep source, observation date, retrieval time, and coverage metadata accessible from the dashboard.
- Preserve idempotent upserts: re-running a market date updates that date's pages instead of creating duplicates.

### Streamlit application structure

The app is a presentation layer in the same repository, separate from the scheduled collection pipeline. Keep `src/run_daily.py`, data collectors, and analysis exports working independently so an app redesign cannot break collection. Start with a small structure and extract shared code as needed; do not create empty folders for future modules before there is code to put in them.

```text
dashboard/
  app.py                 # entry point, shared navigation and page frame
  pages/                 # market overview, index explorer, sectors, technicals, quality
  components/            # reusable KPI cards, charts, filters and tables
src/
  analytics/             # shared calculation functions, extracted incrementally
  data_access/           # read-only Neon Postgres/Parquet access for the app
  ...                    # existing collection, storage and orchestration modules
data/                    # existing raw, processed, reports and local SQLite migration archive
```

- Use Streamlit's recommended `st.Page` and `st.navigation` multipage pattern; keep page rendering separate from calculations and database queries. See [Streamlit multipage apps](https://docs.streamlit.io/develop/concepts/multipage-apps/overview).
- Build read-only repositories for Neon Postgres/Parquet access. Do not let UI callbacks write market observations or mutate the canonical database.
- Move or wrap calculations into reusable analytics functions only when the app needs them. The application and batch reports should call the same calculation functions to prevent two definitions of volatility, returns or drawdown.
- Make common components reusable: index/series selectors, date filters, KPI cards with explanations, charts, quality badges and CSV downloads.
- Start with simple filters and the seven official index names plus PR/TRI. Derive selectable options from configuration/data, not duplicated hardcoded lists across pages.
- Cache expensive read/transform steps with an explicit refresh mechanism. Show the data's observation date separately from the app refresh time.
- Keep app configuration and secrets out of source control. Local development may read the existing project environment for data paths; dashboard sign-in credentials must use Streamlit secrets/environment configuration, not be mixed with the Notion integration token.

### Local use, Notion link and eventual embed

- First run Streamlit locally on the Windows machine using the local Neon connection settings. Notion can host a normal link to the local app for the same machine; a local URL is not a dependable remote embed for other devices/users.
- To embed the interactive app in Notion or access it remotely, deploy it to a private HTTPS-accessible host and test that Notion's embed supports the actual URL. Notion supports many external embeds but some sites refuse embedding, and login-required embeds may not work in Notion desktop/mobile. See [Notion embeds](https://www.notion.com/help/embed-and-connect-other-apps).
- Before remote hosting, define authentication, authorization, network access and data exposure. Streamlit's OIDC support identifies/authenticates users but is not by itself an authorization policy; restrict access to this private app and its data. See [Streamlit authentication](https://docs.streamlit.io/develop/concepts/connections/authentication).
- The Notion API sync remains separate from Streamlit rendering. Continue to publish selected daily snapshots; add monthly summaries only if they are useful in Notion's own databases/charts. The app reads canonical Neon data and does not rely on Notion sync success to render.

### Notion structure

Retain the existing **Daily Index Snapshots** database. Use it for current daily records and recent history. Keep the current properties that `notion_sync.py` writes: Name, Date, Index, Series Type, Close, return/volatility/drawdown/moving-average metrics, coverage dates/count/CAGR, and Source URL. Before adding or renaming properties, reconcile the database schema with `notion_properties()` so API writes remain compatible.

For dashboard charts over longer periods, add one **Monthly Index Summaries** database only when the monthly rollup implementation is ready. Suggested fields: Name, Month, Index, Series Type, Month-End Close, Monthly Return, Cumulative Return/Rebased Value, Source, and Observation Date. The Python export remains authoritative; the Notion database is a presentation copy.

Add a **Market Dashboard** page with linked views of the databases and brief metric explanations. Keep research assessments and a watchlist as separate future databases. Do not add portfolio transactions, balances or goals until you choose to track those data; there is no portfolio ledger or personal financial input in the current project.

Notion API integration guidance: [Authorization](https://developers.notion.com/guides/authorization/overview), [database/data source API](https://developers.notion.com/reference/database), [query a data source](https://developers.notion.com/reference/query-a-data-source), [create a page](https://developers.notion.com/reference/post-page). Keep the integration token in the local `.env`, grant the integration access to the target database, and do not commit the secret.

## 5. Implementation sequence

### Phase 0 — Confirm the backfill and baseline (original universe complete; new indexes pending)

- Confirm `data/reports/data_coverage.csv` for all eleven official series after the new-index backfill; review actual start/end dates rather than relying only on the target flag.
- Confirm latest summary date, source comparison and quality report exist.
- Migrate the local SQLite observations to Neon Postgres; verify row counts and retain SQLite unchanged as a rollback copy.
- Keep the normal scheduled collection running; do not repeat the ten-year backfill just to build a dashboard.
- Write down any coverage gaps or source disagreements to expose in the dashboard.

### Phase 1 — Prepare dashboard-ready data

- Review current report columns and agree on display names, date and units.
- Add a generated monthly rollup from official Neon Postgres observations only if you want longer-term summaries in Notion; document the month-end rule and keep PR/TRI separate.
- Add a normalized-to-100 comparison series for selected indexes over common date ranges.
- Preserve current indicator calculations; add RSI or rolling-return distributions only if there is a clear dashboard question they answer.
- Produce an export manifest or small status report listing generation time, latest observation date and source for each output.

**Deliverable:** reproducible daily and monthly dashboard inputs with explicit provenance.

### Phase 2 — Build the Streamlit application foundation (started)

- Add Streamlit and Plotly as dashboard dependencies without changing the daily runner.
- Create a single app entry point with `st.Page`/`st.navigation`, a consistent page frame and minimal theme.
- Add read-only repository functions for the Neon Postgres/Parquet data and summary outputs.
- Implement reusable index/series/date filters, KPI explanation cards, chart/table helpers and download controls.
- Make the app usable locally before considering any hosting or embed work.

**Progress:** the local app entry point, navigation, shared components and read-only Neon Postgres data access are implemented under `dashboard/`. Compilation, default-page AppTest, database read/upsert check and loopback server health check passed.

**Deliverable:** a maintainable local app shell with shared data access and navigation.

### Phase 3 — Deliver the first market pages

- Market Overview: latest NIFTY 50 PR/TRI, broad-market segment and sector performance, risk measures, data timestamp and source health.
- Index Explorer: select any official series, inspect history, choose date range, view/download filtered data.
- Index Comparison: compare NIFTY 500, NIFTY NEXT 50, NIFTY MIDCAP 150, NIFTY SMALLCAP 250 and sectors against NIFTY 50 on shared dates using rebased-to-100 values.
- Technical Analysis: plot close, 50/200-session averages, volatility and drawdown. Add RSI only after defining and validating its calculation.
- Data Quality Centre: coverage, long date gaps, Yahoo comparisons, and last successful pipeline run.
- Explain units, windows and limitations in the page. Do not label indicator states as buy/sell recommendations.

**Progress:** the first versions of these pages are now in `dashboard/pages/`; they still need a local launch and visual/data review.

**Deliverable:** working interactive market dashboard using the backfilled data.

### Phase 4 — Connect the app to Notion

- Keep and verify the existing Daily Index Snapshots database and sync.
- Create/update the Notion home page with project notes, learning glossary, research journal links, the daily snapshot view and the Streamlit app link.
- Add an embed only after deployment and a real embed test; do not expose the local database or publish portfolio data to make an embed work.
- Optionally add monthly rollups to a dedicated Notion database if native Notion charts or a static summary are useful.
- Keep API synchronization idempotent and validate that re-running the same market date does not duplicate records.

**Deliverable:** Notion is the research home and links to (or safely embeds) the interactive application.

### Phase 5 — Improve market research depth

Only add measures with reliable sourced data and a clear explanation:

- RSI and rolling returns, with calculation definitions and caveats.
- Valuation history (such as index P/E/PB/dividend yield) from a permitted, reliable source; identify whether values are point-in-time and preserve retrieval/source metadata.
- Market breadth only after historical constituent-level price data and membership history are available. Current index close data cannot calculate breadth.
- Alerts for stale data, failed collection, source mismatches or incomplete coverage; alerts report data conditions, not investment instructions.

**Deliverable:** expanded research context without representing unavailable data as known.

### Phase 6 — Fundamental research workspace (later)

- Keep current Yahoo-based company collection labeled exploratory/secondary.
- For any research scorecard, record fiscal period, consolidated/standalone basis, units, filing/source link and retrieval/publication date.
- Reconcile values to [NSE corporate filings](https://www.nseindia.com/companies-listing/corporate-filings-announcements), issuer filings and annual reports before using them in conclusions.
- Add sector-specific comparison logic; do not apply one set of ratios to banks and non-financial companies.

**Deliverable:** evidence-backed company research records, separate from the index market dashboard.

### Phase 7 — Portfolio tracking (only after there is portfolio data)

- Decide what account/transaction data to maintain and how to protect it.
- Build and reconcile a transaction ledger before reporting portfolio value, XIRR, TWRR, allocation or concentration.
- Choose benchmarks appropriate to asset allocation and use TRI benchmarks for dividend-inclusive equity comparisons where suitable.
- Do not display example balances as if they were actual user portfolio values.

**Deliverable:** a portfolio view based on reconciled inputs, not inferred data.

## 6. Out of scope for the first dashboard

- Broker connection or order placement.
- Automated buy/sell recommendations, stock scores or price predictions.
- Portfolio optimization before reliable holdings and cash-flow data exist.
- Treating Yahoo Finance as the source of record.
- Copying ten years of daily observations into Notion.
- Market breadth without constituent history.
- Valuation dashboards until a reliable, licensed historical valuation source is selected.

## 7. Learning and interpretation rules

- Returns describe a past interval; they do not forecast the next one.
- CAGR smooths a start-to-end result and hides the path and volatility.
- Volatility measures variability, not the probability or size of a future loss.
- Drawdown measures a fall from a prior high over the chosen window; distinguish 1-year from since-start drawdown.
- Moving averages summarize past prices and lag changes; they are not standalone decision rules.
- Correlation is historical co-movement over common dates, not causation or guaranteed diversification.
- Sector indices represent concentrated segments and can behave very differently from a broad-market index.
- Index backtests can be affected by methodology and constituent changes; current constituents alone create survivorship bias in stock-level research.
- The NIFTY 50 PR and TRI series answer different questions. For long-term investment comparison, ordinary dividends matter; a fund's actual return also reflects fees and tracking difference.

For general investor education, see [SEBI Investor](https://investor.sebi.gov.in/). This project is for research and learning, not individualized financial advice.

## 8. Immediate next milestone

1. Add the pooled Neon `DATABASE_URL` to Streamlit deployment secrets; never commit or paste the connection string into source control.
2. Redeploy and confirm the Streamlit host can reach Neon; it must not depend on the local `.env` or SQLite archive.
3. Review backfill coverage and compare visible values against the reports generated from Postgres.
4. Refine app layout, filters and beginner explanations based on a visual review.
5. Link the deployed app from the Notion home page and retain the existing Daily Index Snapshots sync.
6. Decide whether monthly Notion rollups are useful after interactive charts are available.
7. Test embedding only if the app is deployed privately over HTTPS and the chosen host permits protected embedding.

This sequence uses the completed historical data and existing automation, keeps Notion as the central workspace, and puts interactive charting in the custom app where it can use the full time series.
