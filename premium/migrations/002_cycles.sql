ALTER TABLE olts ADD COLUMN last_optical TEXT;
CREATE TABLE runs (
    run_id TEXT PRIMARY KEY,
    olt_id TEXT NOT NULL REFERENCES olts(id),
    at TEXT NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN ('state','optical')),
    seconds REAL NOT NULL,
    commands INTEGER NOT NULL,
    onus INTEGER NOT NULL,
    ok INTEGER NOT NULL CHECK (ok IN (0,1))
);
CREATE INDEX runs_olt_idx ON runs(olt_id, at)
