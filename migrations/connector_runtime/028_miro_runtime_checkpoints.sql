CREATE TABLE connector_runtime.miro_runtime_checkpoints (
    tenant_id text NOT NULL,
    source_instance_id text NOT NULL,
    connector_installation_id text NOT NULL,
    installation_generation bigint NOT NULL CHECK (installation_generation >= 1),
    authority_digest char(64) NOT NULL CHECK (authority_digest ~ '^[a-f0-9]{64}$'),
    run_id text NOT NULL CHECK (run_id ~ '^[a-z0-9_-]{1,80}$'),
    checkpoint_payload jsonb NOT NULL,
    complete boolean NOT NULL,
    next_eligible_at timestamptz NOT NULL,
    updated_at timestamptz NOT NULL,
    PRIMARY KEY (
        tenant_id, source_instance_id, connector_installation_id,
        installation_generation, run_id
    )
);

CREATE TABLE connector_runtime.miro_capture_checkpoints (
    tenant_id text NOT NULL,
    source_instance_id text NOT NULL,
    connector_installation_id text NOT NULL,
    installation_generation bigint NOT NULL CHECK (installation_generation >= 1),
    authority_digest char(64) NOT NULL CHECK (authority_digest ~ '^[a-f0-9]{64}$'),
    resource_id char(64) NOT NULL CHECK (resource_id ~ '^[a-f0-9]{64}$'),
    checkpoint_payload jsonb NOT NULL,
    recorded_at timestamptz NOT NULL,
    PRIMARY KEY (
        tenant_id, source_instance_id, connector_installation_id,
        installation_generation, resource_id
    )
);

COMMENT ON TABLE connector_runtime.miro_runtime_checkpoints IS
    'Current restart-safe Miro REST run checkpoints; contains no credential or provider content';
COMMENT ON TABLE connector_runtime.miro_capture_checkpoints IS
    'Immutable Miro raw-capture to checkpoint bindings used for credential-free normalization';
