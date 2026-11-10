CREATE TABLE connector_runtime.notion_single_operator_authorizations (
    tenant_id text NOT NULL,
    source_instance_id text NOT NULL,
    connector_installation_id text NOT NULL,
    installation_generation bigint NOT NULL CHECK (installation_generation >= 1),
    authority_kind text NOT NULL CHECK (authority_kind IN ('pages', 'data_sources')),
    resource_id text NOT NULL CHECK (resource_id <> ''),
    principal_id text NOT NULL CHECK (principal_id <> ''),
    policy_version bigint NOT NULL CHECK (policy_version >= 1),
    observed_at timestamptz NOT NULL,
    authorization_digest text NOT NULL CHECK (authorization_digest ~ '^[a-f0-9]{64}$'),
    PRIMARY KEY (
        tenant_id, source_instance_id, connector_installation_id,
        installation_generation, authority_kind, resource_id
    ),
    FOREIGN KEY (
        tenant_id, source_instance_id, connector_installation_id, installation_generation
    ) REFERENCES connector_runtime.notion_installation_authorities (
        tenant_id, source_instance_id, connector_installation_id, installation_generation
    )
);

COMMENT ON TABLE connector_runtime.notion_single_operator_authorizations IS
    'Immutable local trusted-operator assignments for selected Notion resources; no sessions or credentials';
ALTER TABLE connector_runtime.notion_single_operator_authorizations ENABLE ROW LEVEL SECURITY;
