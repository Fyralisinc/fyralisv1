CREATE TABLE connector_runtime.github_mcp_observations (
    tenant_id text NOT NULL,
    source_instance_id text NOT NULL,
    capture_id char(32) NOT NULL CHECK (capture_id ~ '^[a-f0-9]{32}$'),
    connector_installation_id text NOT NULL,
    installation_generation bigint NOT NULL CHECK (installation_generation >= 1),
    provider_repository_id bigint NOT NULL CHECK (provider_repository_id >= 1),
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

CREATE INDEX github_mcp_observations_resource_idx
    ON connector_runtime.github_mcp_observations (
        tenant_id, source_instance_id, provider_repository_id, resource_kind, observed_at DESC
    );

CREATE TABLE connector_runtime.github_mcp_cycles (
    tenant_id text NOT NULL,
    source_instance_id text NOT NULL,
    cycle_id char(64) NOT NULL CHECK (cycle_id ~ '^[a-f0-9]{64}$'),
    connector_installation_id text NOT NULL,
    installation_generation bigint NOT NULL CHECK (installation_generation >= 1),
    cycle_kind text NOT NULL CHECK (cycle_kind IN ('initial', 'incremental', 'open_inventory')),
    capture_started_at timestamptz NOT NULL,
    completed_at timestamptz,
    status text NOT NULL CHECK (status IN ('running', 'complete', 'failed', 'superseded')),
    expected_resource_count bigint NOT NULL CHECK (expected_resource_count >= 1),
    completed_resource_count bigint NOT NULL CHECK (
        completed_resource_count >= 0 AND completed_resource_count <= expected_resource_count
    ),
    manifest_digest char(64) CHECK (manifest_digest ~ '^[a-f0-9]{64}$'),
    failure_detail text,
    updated_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, source_instance_id, cycle_id),
    CHECK ((status = 'complete') = (completed_at IS NOT NULL)),
    CHECK (status <> 'complete' OR completed_resource_count = expected_resource_count),
    CHECK (status <> 'complete' OR manifest_digest IS NOT NULL)
);

CREATE TABLE connector_runtime.github_mcp_cycle_resources (
    tenant_id text NOT NULL,
    source_instance_id text NOT NULL,
    cycle_id char(64) NOT NULL,
    resource_id text NOT NULL,
    provider_repository_id bigint NOT NULL CHECK (provider_repository_id >= 1),
    resource_kind text NOT NULL,
    final_capture_id char(32) CHECK (final_capture_id ~ '^[a-f0-9]{32}$'),
    page_count bigint NOT NULL DEFAULT 0 CHECK (page_count >= 0),
    complete boolean NOT NULL DEFAULT false,
    updated_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, source_instance_id, cycle_id, resource_id),
    FOREIGN KEY (tenant_id, source_instance_id, cycle_id)
        REFERENCES connector_runtime.github_mcp_cycles (
            tenant_id, source_instance_id, cycle_id
        ) ON DELETE RESTRICT,
    CHECK (NOT complete OR final_capture_id IS NOT NULL)
);

CREATE TABLE connector_runtime.github_source_identity_aliases (
    tenant_id text NOT NULL,
    source_instance_id text NOT NULL,
    provider_repository_id bigint NOT NULL CHECK (provider_repository_id >= 1),
    resource_kind text NOT NULL CHECK (resource_kind IN ('issue', 'pull_request')),
    resource_number bigint NOT NULL CHECK (resource_number >= 1),
    native_provider_resource_id bigint NOT NULL CHECK (native_provider_resource_id >= 1),
    native_source_item_key text NOT NULL,
    created_at timestamptz NOT NULL,
    PRIMARY KEY (
        tenant_id, source_instance_id, provider_repository_id, resource_kind, resource_number
    ),
    UNIQUE (tenant_id, source_instance_id, resource_kind, native_provider_resource_id),
    UNIQUE (tenant_id, source_instance_id, native_source_item_key),
    CHECK (
        native_source_item_key = CASE resource_kind
            WHEN 'issue' THEN 'issue/' || native_provider_resource_id::text
            ELSE 'pull-request/' || native_provider_resource_id::text
        END
    )
);
