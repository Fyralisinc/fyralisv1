CREATE TABLE connector_runtime.mcp_cycles (
    tenant_id text NOT NULL,
    source_instance_id text NOT NULL,
    cycle_id char(64) NOT NULL CHECK (cycle_id ~ '^[a-f0-9]{64}$'),
    connector_installation_id text NOT NULL,
    installation_generation bigint NOT NULL CHECK (installation_generation >= 1),
    source_type text NOT NULL CHECK (
        source_type IN ('jira', 'notion', 'github', 'slack', 'aws', 'figma', 'miro')
    ),
    authority_digest char(64) NOT NULL CHECK (authority_digest ~ '^[a-f0-9]{64}$'),
    lane text NOT NULL CHECK (lane ~ '^[a-z][a-z0-9_-]{0,63}$'),
    plan_digest char(64) NOT NULL CHECK (plan_digest ~ '^[a-f0-9]{64}$'),
    plan_payload jsonb NOT NULL,
    opened_at timestamptz NOT NULL,
    reconciliation boolean NOT NULL,
    status text NOT NULL CHECK (status IN ('running', 'sealed')),
    next_eligible_at timestamptz NOT NULL,
    retry_count integer NOT NULL CHECK (retry_count >= 0),
    lease_owner_id text,
    lease_token_digest char(64) CHECK (
        lease_token_digest IS NULL OR lease_token_digest ~ '^[a-f0-9]{64}$'
    ),
    lease_fencing_token bigint NOT NULL CHECK (lease_fencing_token >= 0),
    lease_expires_at timestamptz,
    coverage_receipt jsonb,
    coverage_receipt_digest char(64) CHECK (
        coverage_receipt_digest IS NULL OR coverage_receipt_digest ~ '^[a-f0-9]{64}$'
    ),
    sealed_at timestamptz,
    updated_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, source_instance_id, cycle_id),
    CONSTRAINT mcp_cycles_lease_check CHECK (
        (lease_owner_id IS NULL AND lease_token_digest IS NULL AND lease_expires_at IS NULL)
        OR
        (lease_owner_id IS NOT NULL AND lease_token_digest IS NOT NULL
            AND lease_expires_at IS NOT NULL)
    ),
    CONSTRAINT mcp_cycles_seal_check CHECK (
        (status = 'running' AND coverage_receipt IS NULL
            AND coverage_receipt_digest IS NULL AND sealed_at IS NULL)
        OR
        (status = 'sealed' AND coverage_receipt IS NOT NULL
            AND coverage_receipt_digest IS NOT NULL AND sealed_at IS NOT NULL)
    )
);

CREATE INDEX mcp_cycles_eligible_idx
    ON connector_runtime.mcp_cycles (
        tenant_id, source_instance_id, source_type, lane, next_eligible_at
    )
    WHERE status = 'running';

CREATE UNIQUE INDEX mcp_cycles_one_running_lane_idx
    ON connector_runtime.mcp_cycles (
        tenant_id, source_instance_id, connector_installation_id,
        installation_generation, source_type, authority_digest, lane
    )
    WHERE status = 'running';

CREATE TABLE connector_runtime.mcp_cycle_resources (
    tenant_id text NOT NULL,
    source_instance_id text NOT NULL,
    cycle_id char(64) NOT NULL,
    resource_id text NOT NULL,
    cursor_value text,
    cursor_version bigint NOT NULL CHECK (cursor_version >= 0),
    page_count bigint NOT NULL CHECK (page_count >= 0),
    terminal_disposition text CHECK (
        terminal_disposition IS NULL
        OR terminal_disposition IN ('observed', 'capped', 'excluded', 'inaccessible', 'unsupported')
    ),
    disposition_detail text,
    last_page_digest char(64) CHECK (
        last_page_digest IS NULL OR last_page_digest ~ '^[a-f0-9]{64}$'
    ),
    updated_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, source_instance_id, cycle_id, resource_id),
    FOREIGN KEY (tenant_id, source_instance_id, cycle_id)
        REFERENCES connector_runtime.mcp_cycles (tenant_id, source_instance_id, cycle_id)
        ON DELETE RESTRICT,
    CONSTRAINT mcp_cycle_resources_terminal_detail_check CHECK (
        terminal_disposition IS NULL
        OR terminal_disposition = 'observed'
        OR disposition_detail IS NOT NULL
    )
);

CREATE TABLE connector_runtime.mcp_cycle_pages (
    tenant_id text NOT NULL,
    source_instance_id text NOT NULL,
    cycle_id char(64) NOT NULL,
    capture_id char(32) NOT NULL CHECK (capture_id ~ '^[a-f0-9]{32}$'),
    resource_id text NOT NULL,
    cursor_version_after bigint NOT NULL CHECK (cursor_version_after >= 1),
    page_digest char(64) NOT NULL CHECK (page_digest ~ '^[a-f0-9]{64}$'),
    custody_receipt_digest char(64) NOT NULL CHECK (
        custody_receipt_digest ~ '^[a-f0-9]{64}$'
    ),
    commit_digest char(64) NOT NULL CHECK (commit_digest ~ '^[a-f0-9]{64}$'),
    commit_payload jsonb NOT NULL,
    checkpoint_payload jsonb NOT NULL,
    recorded_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, source_instance_id, cycle_id, capture_id),
    UNIQUE (tenant_id, source_instance_id, cycle_id, resource_id, cursor_version_after),
    FOREIGN KEY (tenant_id, source_instance_id, cycle_id, resource_id)
        REFERENCES connector_runtime.mcp_cycle_resources (
            tenant_id, source_instance_id, cycle_id, resource_id
        ) ON DELETE RESTRICT
);

COMMENT ON TABLE connector_runtime.mcp_cycles IS
    'Durable fenced MCP backfill/near-live cycles with immutable exact coverage receipts';

COMMENT ON TABLE connector_runtime.mcp_cycle_pages IS
    'Cursor-last MCP pages: exact raw custody receipt is recorded before checkpoint advancement';
