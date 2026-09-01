ALTER TABLE semantic_runs.runs
    ADD COLUMN lease_owner text,
    ADD COLUMN lease_generation bigint NOT NULL DEFAULT 0
        CHECK (lease_generation >= 0),
    ADD COLUMN lease_until timestamptz,
    ADD CONSTRAINT semantic_run_lease_shape
        CHECK ((lease_owner IS NULL) = (lease_until IS NULL));

CREATE INDEX semantic_run_expired_leases
    ON semantic_runs.runs (lease_until)
    WHERE lease_owner IS NOT NULL;

COMMENT ON COLUMN semantic_runs.runs.lease_generation IS
    'Monotonic fence rejecting writes from expired or superseded coordinators';
