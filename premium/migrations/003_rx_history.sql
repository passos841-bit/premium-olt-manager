CREATE TABLE rx_samples (
    olt_id TEXT NOT NULL REFERENCES olts(id),
    serial TEXT NOT NULL,
    at TEXT NOT NULL,
    rx REAL NOT NULL,
    source TEXT NOT NULL CHECK (source IN ('batch','detail')),
    PRIMARY KEY (olt_id, serial, at)
);
CREATE INDEX rx_samples_at_idx ON rx_samples(at);
CREATE TABLE rx_hourly (
    olt_id TEXT NOT NULL REFERENCES olts(id),
    serial TEXT NOT NULL,
    hour TEXT NOT NULL,
    n INTEGER NOT NULL,
    rx_avg REAL NOT NULL,
    rx_min REAL NOT NULL,
    rx_max REAL NOT NULL,
    PRIMARY KEY (olt_id, serial, hour)
);
CREATE INDEX rx_hourly_hour_idx ON rx_hourly(hour);
CREATE TABLE rx_daily (
    olt_id TEXT NOT NULL REFERENCES olts(id),
    serial TEXT NOT NULL,
    day TEXT NOT NULL,
    n INTEGER NOT NULL,
    rx_avg REAL NOT NULL,
    rx_min REAL NOT NULL,
    rx_max REAL NOT NULL,
    PRIMARY KEY (olt_id, serial, day)
);
CREATE INDEX rx_daily_day_idx ON rx_daily(day);
CREATE TABLE rx_events (
    event_id TEXT PRIMARY KEY,
    olt_id TEXT NOT NULL REFERENCES olts(id),
    serial TEXT NOT NULL,
    pon TEXT,
    at TEXT NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN ('los','dying_gasp','offline','recovery','critical','critical_recovered','change')),
    rx REAL,
    prev REAL
);
CREATE INDEX rx_events_serial_idx ON rx_events(olt_id, serial, at);
CREATE INDEX rx_events_at_idx ON rx_events(at);
CREATE TABLE maintenance (
    name TEXT PRIMARY KEY,
    at TEXT NOT NULL,
    detail TEXT NOT NULL
);
CREATE TABLE storage_log (
    day TEXT NOT NULL,
    name TEXT NOT NULL,
    row_count BIGINT NOT NULL,
    bytes BIGINT,
    PRIMARY KEY (day, name)
)
