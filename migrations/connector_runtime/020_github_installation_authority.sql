CREATE TABLE connector_runtime.github_installation_authorities (
    tenant_id text NOT NULL,
    source_instance_id text NOT NULL,
    connector_installation_id text NOT NULL,
    installation_generation bigint NOT NULL CHECK (installation_generation >= 1),
    authority_digest text NOT NULL CHECK (authority_digest ~ '^[a-f0-9]{64}$'),
    authority_payload jsonb NOT NULL,
    recorded_at timestamptz NOT NULL,
    PRIMARY KEY (
        tenant_id, source_instance_id, connector_installation_id, installation_generation
    ),
    FOREIGN KEY (tenant_id, source_instance_id, connector_installation_id)
        REFERENCES connector_runtime.ingestion_installations (
            tenant_id, source_instance_id, connector_installation_id
        )
);

COMMENT ON TABLE connector_runtime.github_installation_authorities IS
    'Immutable typed GitHub authority generations; contains references but no provider credentials';

