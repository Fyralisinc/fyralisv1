CREATE TABLE connector_runtime.source_connection_snapshots (
    tenant_id text NOT NULL,
    connector_installation_id text NOT NULL,
    installation_generation bigint NOT NULL CHECK (installation_generation >= 1),
    receipt_sequence bigint NOT NULL CHECK (receipt_sequence >= 0),
    snapshot jsonb NOT NULL,
    PRIMARY KEY (tenant_id, connector_installation_id, installation_generation)
);

CREATE TABLE connector_runtime.source_connection_transition_receipts (
    tenant_id text NOT NULL,
    connector_installation_id text NOT NULL,
    installation_generation bigint NOT NULL CHECK (installation_generation >= 1),
    sequence bigint NOT NULL CHECK (sequence >= 1),
    receipt jsonb NOT NULL,
    PRIMARY KEY (
        tenant_id,
        connector_installation_id,
        installation_generation,
        sequence
    ),
    FOREIGN KEY (tenant_id, connector_installation_id, installation_generation)
        REFERENCES connector_runtime.source_connection_snapshots (
            tenant_id,
            connector_installation_id,
            installation_generation
        )
        ON DELETE RESTRICT
);

CREATE TABLE connector_runtime.jira_source_onboarding_contexts (
    tenant_id text NOT NULL,
    connector_installation_id text NOT NULL,
    installation_generation bigint NOT NULL CHECK (installation_generation >= 1),
    site_url text NOT NULL CHECK (btrim(site_url) <> ''),
    account_email text NOT NULL CHECK (btrim(account_email) <> ''),
    PRIMARY KEY (tenant_id, connector_installation_id, installation_generation),
    FOREIGN KEY (tenant_id, connector_installation_id, installation_generation)
        REFERENCES connector_runtime.source_connection_snapshots (
            tenant_id,
            connector_installation_id,
            installation_generation
        )
        ON DELETE RESTRICT
);

COMMENT ON TABLE connector_runtime.source_connection_snapshots IS
    'Generation-fenced provider-neutral onboarding state; provider credentials remain external';

COMMENT ON TABLE connector_runtime.source_connection_transition_receipts IS
    'Immutable content-free source onboarding transition evidence';

COMMENT ON TABLE connector_runtime.jira_source_onboarding_contexts IS
    'Generation-fenced non-secret Jira setup context retained only until disabled scope exists';
