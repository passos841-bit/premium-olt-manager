CREATE TABLE accounts (
    username TEXT PRIMARY KEY,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('admin','operator','viewer')),
    active INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0,1))
);
CREATE TABLE sessions (
    digest TEXT PRIMARY KEY,
    username TEXT NOT NULL REFERENCES accounts(username),
    expires_at BIGINT NOT NULL,
    last_seen BIGINT NOT NULL
);
CREATE INDEX sessions_user_idx ON sessions(username);
CREATE TABLE attempts (
    attempt_id TEXT PRIMARY KEY,
    account_digest TEXT NOT NULL,
    peer_digest TEXT NOT NULL,
    at BIGINT NOT NULL
);
CREATE INDEX attempts_time_idx ON attempts(at);
CREATE INDEX attempts_account_idx ON attempts(account_digest);
CREATE INDEX attempts_peer_idx ON attempts(peer_digest);
CREATE TABLE audit (
    event_id TEXT PRIMARY KEY,
    at TEXT NOT NULL,
    actor TEXT NOT NULL,
    action TEXT NOT NULL,
    detail TEXT NOT NULL
);
CREATE INDEX audit_time_idx ON audit(at);
CREATE TABLE olts (
    id TEXT PRIMARY KEY,
    settings TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'unknown',
    last_sync TEXT,
    last_attempt TEXT,
    error TEXT,
    next_cursor INTEGER NOT NULL DEFAULT 0,
    catalog TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE onus (
    olt_id TEXT NOT NULL REFERENCES olts(id),
    serial TEXT NOT NULL,
    pon TEXT NOT NULL,
    onu_id INTEGER NOT NULL,
    seen INTEGER NOT NULL CHECK (seen IN (0,1)),
    sample TEXT NOT NULL,
    PRIMARY KEY (olt_id,serial)
);
CREATE UNIQUE INDEX active_location_idx ON onus(olt_id,pon,onu_id) WHERE seen=1;
CREATE INDEX onus_serial_idx ON onus(serial);
CREATE TABLE reservations (
    olt_id TEXT NOT NULL REFERENCES olts(id),
    pon TEXT NOT NULL,
    onu_id INTEGER NOT NULL,
    serial TEXT UNIQUE NOT NULL,
    actor TEXT NOT NULL,
    expires_at BIGINT NOT NULL,
    PRIMARY KEY (olt_id,pon,onu_id)
);
CREATE TABLE history (
    event_id TEXT PRIMARY KEY,
    olt_id TEXT NOT NULL REFERENCES olts(id),
    serial TEXT,
    kind TEXT NOT NULL,
    at TEXT NOT NULL,
    payload TEXT NOT NULL
);
CREATE INDEX history_serial_idx ON history(olt_id, serial, at);
CREATE INDEX history_kind_idx ON history(olt_id, kind, at);
CREATE TABLE alarms (
    event_id TEXT PRIMARY KEY,
    olt_id TEXT NOT NULL REFERENCES olts(id),
    serial TEXT,
    pon TEXT,
    kind TEXT NOT NULL,
    at TEXT NOT NULL,
    severity TEXT NOT NULL,
    message TEXT NOT NULL,
    resolved_at TEXT
);
CREATE INDEX alarms_status_idx ON alarms(olt_id,resolved_at,at);
