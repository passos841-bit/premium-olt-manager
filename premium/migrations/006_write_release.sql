CREATE TABLE write_release (
    slot INTEGER PRIMARY KEY CHECK (slot=1),
    kind TEXT NOT NULL CHECK (kind IN ('provision','replace')),
    op_id TEXT NOT NULL,
    olt_id TEXT NOT NULL REFERENCES olts(id),
    serial TEXT NOT NULL,
    pon TEXT NOT NULL,
    onu_id INTEGER NOT NULL,
    commands_hash TEXT NOT NULL,
    actor TEXT NOT NULL,
    expires_at BIGINT NOT NULL,
    used_at TEXT
)
