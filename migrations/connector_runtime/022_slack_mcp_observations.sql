CREATE TABLE connector_runtime.slack_mcp_observations (
    tenant_id text NOT NULL,
    source_instance_id text NOT NULL,
    capture_id char(32) NOT NULL CHECK (capture_id ~ '^[a-f0-9]{32}$'),
    connector_installation_id text NOT NULL,
    installation_generation bigint NOT NULL CHECK (installation_generation >= 1),
    workspace_id text NOT NULL,
    resource_kind text NOT NULL,
    resource_id text NOT NULL,
    tool_name text NOT NULL,
    tool_catalog_digest char(64) NOT NULL CHECK (tool_catalog_digest ~ '^[a-f0-9]{64}$'),
    tool_profile_digest char(64) NOT NULL CHECK (tool_profile_digest ~ '^[a-f0-9]{64}$'),
    exchange_digest char(64) NOT NULL CHECK (exchange_digest ~ '^[a-f0-9]{64}$'),
    raw_object_key text NOT NULL CHECK (raw_object_key ~ '^raw/v3/[a-f0-9]{64}$'),
    observed_at timestamptz NOT NULL,
    normalization_status text NOT NULL CHECK (
        normalization_status IN ('custodied', 'normalized', 'unsupported_shape', 'rejected')
    ),
    normalization_detail text,
    updated_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, source_instance_id, capture_id),
    UNIQUE (tenant_id, raw_object_key)
);

CREATE INDEX slack_mcp_observations_resource_idx
    ON connector_runtime.slack_mcp_observations (
        tenant_id, source_instance_id, resource_kind, resource_id, observed_at DESC
    );
