-- Recomputable results have a finite working set; immutable vectors are retained.
ALTER TABLE retrieval.state_discovery_results
    ADD COLUMN created_at timestamptz NOT NULL DEFAULT clock_timestamp();
CREATE INDEX state_discovery_cache_age
    ON retrieval.state_discovery_results (tenant_id, created_at DESC, request_digest);
ALTER TABLE retrieval.state_discovery_results SET (
    autovacuum_vacuum_scale_factor=0.01, autovacuum_vacuum_threshold=20,
    toast.autovacuum_vacuum_scale_factor=0.01, toast.autovacuum_vacuum_threshold=20
);
