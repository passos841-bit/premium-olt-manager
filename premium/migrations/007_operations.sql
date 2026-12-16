DROP INDEX maint_single_idx;
CREATE UNIQUE INDEX maint_serial_idx ON maint_ops(olt_id,serial) WHERE state IN ('preview','approved','executing','partial','uncertain','recovery');
CREATE UNIQUE INDEX maint_position_idx ON maint_ops(olt_id,pon,onu_id) WHERE state IN ('preview','approved','executing','partial','uncertain','recovery')
