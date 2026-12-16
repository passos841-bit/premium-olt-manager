CREATE TABLE maint_ops (
    op_id TEXT PRIMARY KEY,
    olt_id TEXT NOT NULL REFERENCES olts(id),
    serial TEXT NOT NULL,
    pon TEXT NOT NULL,
    onu_id INTEGER NOT NULL,
    state TEXT NOT NULL CHECK (state IN ('preview','approved','executing','completed','failed','partial','uncertain','recovery','rejected','cancelled','expired','resolved')),
    backup TEXT NOT NULL,
    commands_hash TEXT NOT NULL,
    actor TEXT NOT NULL,
    approver TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    expires_at BIGINT NOT NULL,
    result TEXT NOT NULL DEFAULT '{}'
);
CREATE UNIQUE INDEX maint_single_idx ON maint_ops(olt_id) WHERE state IN ('preview','approved','executing','partial','uncertain','recovery');
CREATE INDEX maint_time_idx ON maint_ops(olt_id,created_at);
CREATE TABLE maint_events (
    op_id TEXT NOT NULL REFERENCES maint_ops(op_id),
    seq INTEGER NOT NULL,
    at TEXT NOT NULL,
    actor TEXT NOT NULL,
    step TEXT NOT NULL,
    outcome TEXT NOT NULL,
    detail TEXT NOT NULL,
    PRIMARY KEY (op_id,seq)
);
CREATE TABLE maint_release (
    slot INTEGER PRIMARY KEY CHECK (slot=1),
    op_id TEXT NOT NULL REFERENCES maint_ops(op_id),
    serial TEXT NOT NULL,
    pon TEXT NOT NULL,
    onu_id INTEGER NOT NULL,
    commands_hash TEXT NOT NULL,
    actor TEXT NOT NULL,
    expires_at BIGINT NOT NULL,
    used_at TEXT
)
