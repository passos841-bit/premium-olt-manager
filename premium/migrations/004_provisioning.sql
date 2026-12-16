CREATE TABLE pending_seen (
    olt_id TEXT NOT NULL REFERENCES olts(id),
    serial TEXT NOT NULL,
    pon TEXT NOT NULL,
    first_seen TEXT NOT NULL,
    last_seen TEXT NOT NULL,
    PRIMARY KEY (olt_id,serial)
);
CREATE TABLE provision_ops (
    op_id TEXT PRIMARY KEY,
    olt_id TEXT NOT NULL REFERENCES olts(id),
    serial TEXT NOT NULL,
    pon TEXT NOT NULL,
    onu_id INTEGER NOT NULL,
    state TEXT NOT NULL CHECK (state IN ('preview','approved','executing','authorized','failed','partial','uncertain','rejected','cancelled','expired','resolved')),
    plan TEXT NOT NULL,
    commands_hash TEXT NOT NULL,
    warnings TEXT NOT NULL,
    actor TEXT NOT NULL,
    approver TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    expires_at BIGINT NOT NULL,
    result TEXT NOT NULL DEFAULT '{}'
);
CREATE UNIQUE INDEX provision_open_serial_idx ON provision_ops(olt_id,serial) WHERE state IN ('preview','approved','executing','partial','uncertain');
CREATE UNIQUE INDEX provision_open_place_idx ON provision_ops(olt_id,pon,onu_id) WHERE state IN ('preview','approved','executing','partial','uncertain');
CREATE UNIQUE INDEX provision_running_idx ON provision_ops(olt_id) WHERE state='executing';
CREATE INDEX provision_time_idx ON provision_ops(olt_id,created_at);
CREATE TABLE provision_events (
    op_id TEXT NOT NULL REFERENCES provision_ops(op_id),
    seq INTEGER NOT NULL,
    at TEXT NOT NULL,
    actor TEXT NOT NULL,
    step TEXT NOT NULL,
    outcome TEXT NOT NULL,
    detail TEXT NOT NULL,
    PRIMARY KEY (op_id,seq)
)
