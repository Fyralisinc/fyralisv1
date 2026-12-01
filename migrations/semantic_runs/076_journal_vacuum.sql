-- Large frozen contexts must not leave a growing backlog of obsolete TOAST tuples.
ALTER TABLE semantic_runs.runs SET (
    autovacuum_vacuum_scale_factor=0.01, autovacuum_vacuum_threshold=20,
    toast.autovacuum_vacuum_scale_factor=0.01, toast.autovacuum_vacuum_threshold=20
);
