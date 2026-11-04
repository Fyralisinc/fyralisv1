-- Recovery rewrites remain atomic. Vacuum their obsolete main/TOAST versions promptly.
ALTER TABLE workflow_assimilation.shared_identity_sessions SET (
    autovacuum_vacuum_scale_factor=0.01, autovacuum_vacuum_threshold=20,
    toast.autovacuum_vacuum_scale_factor=0.01, toast.autovacuum_vacuum_threshold=20
);
ALTER TABLE objects.identity_runs SET (
    autovacuum_vacuum_scale_factor=0.01, autovacuum_vacuum_threshold=20,
    toast.autovacuum_vacuum_scale_factor=0.01, toast.autovacuum_vacuum_threshold=20
);
