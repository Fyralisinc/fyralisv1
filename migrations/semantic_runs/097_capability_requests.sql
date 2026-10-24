-- Operational declarations/control receipts only. Company facts stay in Evidence/State.
CREATE TABLE semantic_runs.capability_request_versions (
    tenant_id text NOT NULL,
    request_id text NOT NULL,
    version bigint NOT NULL CHECK (version > 0),
    provider_object_id text NOT NULL,
    origin_principal jsonb NOT NULL,
    principal_id text NOT NULL,
    actor_object_id text NOT NULL,
    command_id text NOT NULL,
    command_digest text NOT NULL,
    action text NOT NULL,
    record jsonb NOT NULL,
    created_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, request_id, version),
    UNIQUE (tenant_id, principal_id, command_id)
);
CREATE INDEX capability_request_provider_heads ON semantic_runs.capability_request_versions
    (tenant_id, provider_object_id, request_id, version DESC);
