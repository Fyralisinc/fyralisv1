-- Immutable frozen views share repeated pieces within one tenant. Logical State,
-- semantic contracts, request digests, accounting and authority are unchanged.
CREATE TABLE semantic_runs.frozen_run_blocks (
    tenant_id text NOT NULL,
    block_id bigint GENERATED ALWAYS AS IDENTITY,
    digest bytea NOT NULL CHECK (octet_length(digest) = 32),
    payload jsonb NOT NULL,
    PRIMARY KEY (tenant_id, block_id),
    UNIQUE (tenant_id, digest)
);
ALTER TABLE semantic_runs.frozen_run_blocks ALTER COLUMN payload SET COMPRESSION lz4;
COMMENT ON TABLE semantic_runs.frozen_run_blocks IS
    'Exact tenant-scoped frozen journal blocks; retain for the lifetime of referencing history.';
