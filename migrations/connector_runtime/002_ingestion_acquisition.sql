CREATE TABLE connector_runtime.ingestion_installations (
    tenant_id text NOT NULL,
    source_instance_id text NOT NULL,
    connector_installation_id text NOT NULL,
    installation_generation bigint NOT NULL CHECK (installation_generation >= 1),
    source_type text NOT NULL CHECK (source_type ~ '^[a-z][a-z0-9_-]{0,63}$'),
    authority_digest text NOT NULL CHECK (authority_digest ~ '^[a-f0-9]{64}$'),
    credential_reference text NOT NULL CHECK (credential_reference ~ '^secret://[^[:space:]]+$'),
    enabled boolean NOT NULL,
    paused boolean NOT NULL DEFAULT false,
    max_concurrent_leases integer NOT NULL CHECK (
        max_concurrent_leases BETWEEN 1 AND 64
    ),
    rate_limited_until timestamptz,
    updated_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, source_instance_id, connector_installation_id)
);

CREATE TABLE connector_runtime.ingestion_resources (
    tenant_id text NOT NULL,
    source_instance_id text NOT NULL,
    connector_installation_id text NOT NULL,
    installation_generation bigint NOT NULL CHECK (installation_generation >= 1),
    resource_id text NOT NULL,
    lane text NOT NULL CHECK (lane IN ('live', 'backfill')),
    range_start timestamptz,
    range_end timestamptz,
    enabled boolean NOT NULL,
    cursor_value text,
    cursor_version bigint NOT NULL DEFAULT 0 CHECK (cursor_version >= 0),
    cycle_complete boolean NOT NULL DEFAULT false,
    next_eligible_at timestamptz NOT NULL,
    lease_owner_id text,
    lease_token_digest text CHECK (
        lease_token_digest IS NULL OR lease_token_digest ~ '^[a-f0-9]{64}$'
    ),
    lease_fencing_token bigint NOT NULL DEFAULT 0 CHECK (lease_fencing_token >= 0),
    lease_expires_at timestamptz,
    updated_at timestamptz NOT NULL,
    PRIMARY KEY (
        tenant_id, source_instance_id, connector_installation_id,
        installation_generation, resource_id, lane
    ),
    FOREIGN KEY (tenant_id, source_instance_id, connector_installation_id)
        REFERENCES connector_runtime.ingestion_installations (
            tenant_id, source_instance_id, connector_installation_id
        ),
    CONSTRAINT ingestion_resources_range_check CHECK (
        (lane = 'live' AND range_start IS NULL AND range_end IS NULL)
        OR
        (lane = 'backfill' AND range_start IS NOT NULL AND range_end IS NOT NULL
            AND range_start < range_end)
    ),
    CONSTRAINT ingestion_resources_lease_check CHECK (
        (lease_owner_id IS NULL AND lease_token_digest IS NULL AND lease_expires_at IS NULL)
        OR
        (lease_owner_id IS NOT NULL AND lease_token_digest IS NOT NULL
            AND lease_expires_at IS NOT NULL)
    )
);

CREATE INDEX ingestion_resources_ready_idx
    ON connector_runtime.ingestion_resources (
        tenant_id, source_instance_id, connector_installation_id,
        installation_generation, lane, next_eligible_at
    )
    WHERE enabled = true;

CREATE TABLE connector_runtime.raw_capture_attempts (
    tenant_id text NOT NULL,
    source_instance_id text NOT NULL,
    connector_installation_id text NOT NULL,
    installation_generation bigint NOT NULL CHECK (installation_generation >= 1),
    capture_id text NOT NULL CHECK (capture_id ~ '^[a-f0-9]{32}$'),
    resource_id text NOT NULL,
    lane text NOT NULL CHECK (lane IN ('live', 'backfill')),
    page_digest text NOT NULL CHECK (page_digest ~ '^[a-f0-9]{64}$'),
    cursor_before text,
    cursor_after text,
    cursor_version_before bigint NOT NULL CHECK (cursor_version_before >= 0),
    cycle_complete boolean NOT NULL,
    next_eligible_at timestamptz NOT NULL,
    command_digest text NOT NULL CHECK (command_digest ~ '^[a-f0-9]{64}$'),
    command_payload jsonb NOT NULL,
    status text NOT NULL CHECK (status IN ('prepared', 'custody_recorded', 'complete')),
    receipt_payload jsonb,
    receipt_digest text CHECK (
        receipt_digest IS NULL OR receipt_digest ~ '^[a-f0-9]{64}$'
    ),
    created_at timestamptz NOT NULL,
    updated_at timestamptz NOT NULL,
    PRIMARY KEY (
        tenant_id, source_instance_id, connector_installation_id,
        installation_generation, capture_id
    ),
    FOREIGN KEY (
        tenant_id, source_instance_id, connector_installation_id,
        installation_generation, resource_id, lane
    ) REFERENCES connector_runtime.ingestion_resources (
        tenant_id, source_instance_id, connector_installation_id,
        installation_generation, resource_id, lane
    ),
    CONSTRAINT raw_capture_attempt_receipt_check CHECK (
        (status = 'prepared' AND receipt_payload IS NULL AND receipt_digest IS NULL)
        OR
        (status IN ('custody_recorded', 'complete')
            AND receipt_payload IS NOT NULL AND receipt_digest IS NOT NULL)
    )
);

CREATE INDEX raw_capture_attempt_status_idx
    ON connector_runtime.raw_capture_attempts (
        tenant_id, source_instance_id, connector_installation_id,
        installation_generation, status, updated_at
    );

CREATE TABLE connector_runtime.ingestion_operator_events (
    event_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    tenant_id text NOT NULL,
    source_instance_id text NOT NULL,
    connector_installation_id text NOT NULL,
    installation_generation bigint NOT NULL CHECK (installation_generation >= 1),
    event_kind text NOT NULL CHECK (event_kind IN ('pause', 'resume', 'cursor_reset')),
    operator_id text NOT NULL,
    reason text NOT NULL,
    resource_id text,
    lane text CHECK (lane IS NULL OR lane IN ('live', 'backfill')),
    occurred_at timestamptz NOT NULL,
    FOREIGN KEY (tenant_id, source_instance_id, connector_installation_id)
        REFERENCES connector_runtime.ingestion_installations (
            tenant_id, source_instance_id, connector_installation_id
        ),
    CONSTRAINT ingestion_operator_resource_check CHECK (
        (event_kind IN ('pause', 'resume') AND resource_id IS NULL AND lane IS NULL)
        OR
        (event_kind = 'cursor_reset' AND resource_id IS NOT NULL AND lane IS NOT NULL)
    )
);

COMMENT ON TABLE connector_runtime.raw_capture_attempts IS
    'Recoverable cursor-last state machine: raw S3 and Kafka custody precede cursor CAS';
