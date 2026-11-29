# Indian Nifty market research

Educational market research only. This project does not place trades or make personalized buy/sell recommendations.

## Current design

```text
Official Nifty Indices (primary PR/TRI) ─┐
                                         ├─> immutable CSV archive ─> Neon Postgres canonical store ─> Parquet + reports ─> Notion snapshots
Yahoo Finance (secondary PR check) ──────┘
```

- The selected scope includes NIFTY 50, NIFTY 500, NIFTY NEXT 50, NIFTY MIDCAP 150, NIFTY SMALLCAP 250, NIFTY BANK, NIFTY IT, NIFTY AUTO, NIFTY PHARMA, and NIFTY FMCG, plus NIFTY 50 TRI.
- Historical coverage starts at **2016-11-28**. This is a minimum collection target; the pipeline never deletes older observations. Each series' actual first and last available date is reported separately.
- Official Nifty price-return history is primary. NIFTY 50 Total Return Index is collected as a separate series because it includes reinvested dividends; do not treat it as the same series as NIFTY 50 PR. [Nifty Indices historical reports](https://www.niftyindices.com/reports/historical-data), [TRI explanation](https://www.niftyindices.com/resources/index-concepts/total-return-index)
- Yahoo is stored separately and used only as a cross-check. It is never substituted for an unavailable official observation.

The Nifty historical-data page exposes the official data used here, but the website's JSON endpoints are undocumented implementation details and can change. The downloader retries temporary failures, validates rows, retains every nonempty response, and reports provenance. Check [NSE Indices' data terms](https://www.niftyindices.com/offerings/data-subscription) before redistributing downloaded data or using it commercially.

## Folder map

| Path | Purpose |
|---|---|
| `src/sources/` | Official Nifty history and Yahoo cross-check clients |
| `src/storage/` | Postgres schema, Neon connection and idempotent UPSERT |
| `src/migrate_sqlite_to_postgres.py` | One-time, repeatable SQLite-to-Postgres migration |
| `data/raw/archive/` | Immutable source snapshots, separated by source; filenames include index, series, date range and retrieval time |
| `data/raw/nifty_*.csv` | Original Yahoo CSVs retained as legacy inputs |
| `data/market_research.sqlite` | Preserved SQLite migration source; no longer used by the running app or pipeline |
| `data/processed/` | Regenerable Parquet and daily indicator CSV exports |
| `data/reports/` | Latest summary, coverage, source comparison, quality and correlation CSVs, plus automation log |
| `.env` | Neon URLs and Notion credentials; ignored by Git and never print/commit it |
| `data/calendar/` | NSE equity market holiday calendar used by the schedule guard |

Neon Postgres includes both provider records so differences remain inspectable. Reports use `nifty_indices` as the primary source and compare it to `yahoo_finance` only where dates overlap. `DATABASE_URL` is the pooled URL for normal Python app traffic; `DATABASE_URL_UNPOOLED` is reserved for schema migration and bulk transfer. The project uses the pure-Python `pg8000` driver.

## Neon setup and SQLite migration

Neon is linked to the `production` branch. Install Python dependencies, apply the Neon configuration, then copy the existing backfill into Postgres. The migration reads SQLite in read-only mode, uses conflict-safe upserts, verifies counts, and can be safely repeated.

```powershell
python -m pip install -r requirements.txt
neon deploy
python -m src.migrate_sqlite_to_postgres
python -m src.analyze_indices
```

The existing `data/market_research.sqlite` remains unchanged as a rollback/archive copy. New collection, analysis and dashboard queries use Neon Postgres. Do not run another ten-year source backfill just to move the existing data.

For a later data refresh or analysis rebuild:

```powershell
python -m src.run_daily --backfill
```

For the normal scheduled incremental run:

```powershell
python -m src.run_daily
```

## Outputs and how to read them

- `data/processed/index_observations.parquet`: all stored source observations.
- `data/processed/index_indicators.parquet` and `.csv`: daily official series with daily, 1-month, 3-month and 1-year price/total returns; annualized realized volatility; 50/200-session averages; and drawdown.
- `data/reports/latest_index_summary.csv`: one current row per index and series type, with source attribution.
- `data/reports/data_coverage.csv`: first and last available dates, observation count, actual elapsed coverage, actual-coverage CAGR, and whether the 10-year date target is met. CAGR uses exact first/last observations; shorter launched indices are labeled with their actual period.
- `data/reports/source_comparison.csv`: same-date official versus Yahoo PR closes and differences. `REVIEW` means the difference is over 0.10%; it is a data-quality flag, not a trading signal.
- `data/reports/data_quality_report.csv`: row counts, invalid/duplicate checks, observation bounds, retrieval time, and unusually long date gaps for each source series.
- `data/reports/index_return_correlation.csv`: official PR daily-return correlations on common dates.

Returns are historical changes, not forecasts. Volatility describes variability. Drawdown measures declines from previous highs. Moving averages describe recent trend. High correlation means two series moved together during the measured period; it does not guarantee future behavior. Use TRI for dividend-inclusive long-term benchmarking and PR for price-only analysis. [Nifty Indices on Total Return Index](https://www.niftyindices.com/resources/index-concepts/total-return-index)

## Local Streamlit dashboard

The first interactive dashboard reads from Neon Postgres in read-only mode and reuses the index analysis functions. It does not write or alter market observations. It includes Market Overview, Index Explorer, Index Comparison, Technical Analysis and Data Quality Centre pages. The app displays historical data and explanations; it does not generate buy/sell signals.

Install the dashboard dependencies (or install all project dependencies) and launch it from the project root:

```powershell
python -m pip install -r requirements.txt
python -m streamlit run dashboard/app.py
```

Open the local URL printed by Streamlit, usually `http://localhost:8501`. The dashboard connects to Neon using `DATABASE_URL` from the project `.env` locally, or Streamlit secrets when hosted. After scheduled collection, use **Refresh** or wait for the cache (up to three minutes) to expire. A local app link can be placed on the Notion research home page for use on the same computer. Embedding remotely requires HTTPS, access controls and an embed check; never expose database credentials.

To add the newly configured NIFTY 500, NIFTY MIDCAP 150 and NIFTY SMALLCAP 250 histories, run `python -m src.download_indices --backfill` once, then `python -m src.analyze_indices` and `python -m src.notion_sync`. This fetches official Nifty history from the configured history start date, upserts it to Neon, rebuilds reports, and updates the latest Notion snapshots. Regular `python -m src.run_daily` collection will include these series from then on. New series currently use Nifty Indices as the source of record; Yahoo validation is only run for configured tickers.

The custom app is the interactive charting layer; Notion remains the research workspace and continues receiving selected daily snapshots through `src/notion_sync.py`. Full daily history remains in Neon Postgres and regenerable Parquet exports. For framework architecture, see [Streamlit multipage apps](https://docs.streamlit.io/develop/concepts/multipage-apps/overview); for external content behavior, see [Notion embeds](https://www.notion.com/help/embed-and-connect-other-apps).

## Index guide

| Index | Beginner's use |
|---|---|
| [NIFTY 50](https://niftyindices.com/indices/equity/broad-based-indices/NIFTY--50) | Main large-company market benchmark; compare sector performance against this. The price index excludes ordinary dividends. |
| [NIFTY 50 TRI](https://www.niftyindices.com/resources/index-concepts/total-return-index) | NIFTY 50 plus dividends reinvested; a more suitable total-return benchmark for investments that receive dividends. |
| [NIFTY 500](https://www.niftyindices.com/indices/equity/broad-based-indices/nifty-500) | Broad view of 500 eligible companies selected using market capitalization and turnover; use it to broaden the market benchmark beyond NIFTY 50. |
| [NIFTY NEXT 50](https://www.niftyindices.com/indices/equity/broad-based-indices/nifty-next-50) | NIFTY 100 constituents outside NIFTY 50; a separate large-company segment. |
| [NIFTY MIDCAP 150](https://www.niftyindices.com/indices/equity/broad-based-indices/nifty-midcap-150) | Companies ranked 101–250 within NIFTY 500 by full market capitalization; tracks the mid-cap segment. |
| [NIFTY SMALLCAP 250](https://www.niftyindices.com/indices/equity/broad-based-indices/niftysmallcap250) | Companies ranked 251–500 within NIFTY 500; tracks the small-cap segment, which can have greater volatility and liquidity risk. |
| [NIFTY BANK](https://www.niftyindices.com/indices/equity/sectoral-indices/nifty-bank) | Behavior of large, liquid banks; concentrated and not a whole-market proxy. |
| [NIFTY IT](https://www.niftyindices.com/indices/equity/sectoral-indices/nifty-it) | Indian IT-services, software, hardware and related businesses. |
| [NIFTY AUTO](https://www.niftyindices.com/indices/equity/sectoral-indices/nifty-auto) | Automobile manufacturers and related businesses; a sector view. |
| [NIFTY PHARMA](https://www.niftyindices.com/indices/equity/sectoral-indices/nifty-pharma) | Pharmaceutical-sector behavior, not every healthcare business. |
| [NIFTY FMCG](https://www.niftyindices.com/indices/equity/sectoral-indices/nifty-fmcg) | Everyday, non-durable consumer goods companies. |

For rules and current constituent definitions, use the [Nifty equity methodology](https://www.niftyindices.com/Methodology/Method_NIFTY_Equity_Indices.pdf). Index memberships change over time; today's constituents alone introduce survivorship bias in stock-level backtests.

## Fundamental research

`data/universe/watchlist.csv` is a manually maintained starter list. `collect_fundamentals.py` and `analyze_fundamentals.py` remain exploratory Yahoo-based tools; their annual statement labels and ratios must be reconciled with official company filings. For dependable fundamental records use [NSE company filings](https://www.nseindia.com/companies-listing/corporate-filings-announcements), issuer annual reports and investor-relations materials. Keep fiscal period, consolidated/standalone basis, unit, publication date and source link with each value. Read audit opinions and statement notes; a ratio alone is not a conclusion.

## Daily Windows automation

Set Windows Task Scheduler to run on weekdays at **6:30 PM Asia/Kolkata**, after the regular NSE equity session:

- Program: `E:\stock_research\.venv\Scripts\python.exe`
- Arguments: `-m src.run_daily`
- Start in: `E:\stock_research`
- Enable **Run task as soon as possible after a scheduled start is missed**.
- Configure retries for nonzero exits. Logs are in `data/reports/automation.log`.

The runner skips weekends, listed market holidays and already-complete market dates. It checks that every official series has today's observation before analysis or Notion writes; stale primary data fails the run and is retried with backoff. It does not add a daily snapshot on a non-session or stale-data run.

The holiday file is intentionally year-scoped. Add each new year's official trading holidays and special sessions from the [Nifty Indices holiday calendar](https://www.niftyindices.com/resources/holiday-calendar) to `data/calendar/nse_equity_holidays.csv`. The runner fails clearly if the scheduled year is missing, instead of mistaking an unknown holiday for a failed provider.

Run history is stored in Neon Postgres. The SQLite file is retained as a pre-migration archive; the pipeline no longer writes SQLite backups. Confirm the restore/PITR retention on your Neon plan and periodically verify a restore path before relying on it as the only backup.

## Notion reporting

The **Daily Index Snapshots** database in the connected workspace is the reporting layer, not the history store. Its schema now distinguishes `PR` and `TRI` and includes coverage start/end, observation count, actual-coverage CAGR and source link. The sync upserts by index, series and date, so reruns update the same row. Keep the integration secret in the project-root `.env`; the `.env` file takes precedence over inherited shell variables.

The local automation still requires the Notion internal integration to have access to that database. Never commit the secret. The [Notion authorization guide](https://developers.notion.com/guides/authorization/overview) explains API token and page-sharing requirements.
