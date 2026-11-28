CREATE TABLE IF NOT EXISTS schema_migrations (
    version TEXT PRIMARY KEY,
    applied_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS index_observations (
    index_name TEXT NOT NULL,
    observation_date DATE NOT NULL,
    series_type TEXT NOT NULL CHECK (series_type IN ('PR', 'TRI')),
    source TEXT NOT NULL,
    open DOUBLE PRECISION,
    high DOUBLE PRECISION,
    low DOUBLE PRECISION,
    close DOUBLE PRECISION NOT NULL CHECK (close > 0),
    volume DOUBLE PRECISION,
    source_url TEXT NOT NULL,
    retrieved_at_utc TIMESTAMPTZ NOT NULL,
    raw_archive_path TEXT,
    PRIMARY KEY (index_name, observation_date, series_type, source)
);

CREATE INDEX IF NOT EXISTS idx_observations_date
    ON index_observations (observation_date, index_name, series_type);

CREATE TABLE IF NOT EXISTS run_log (
    run_id TEXT PRIMARY KEY,
    started_at_utc TIMESTAMPTZ NOT NULL,
    finished_at_utc TIMESTAMPTZ,
    status TEXT NOT NULL,
    message TEXT
);
