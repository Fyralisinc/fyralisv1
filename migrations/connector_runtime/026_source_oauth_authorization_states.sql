CREATE TABLE connector_runtime.source_oauth_authorization_states (
    tenant_id text NOT NULL,
    source_key text NOT NULL CHECK (source_key ~ '^[a-z][a-z0-9_]{0,63}$'),
    connector_installation_id text NOT NULL CHECK (btrim(connector_installation_id) <> ''),
    installation_generation bigint NOT NULL CHECK (installation_generation >= 1),
    state_digest char(64) NOT NULL CHECK (state_digest ~ '^[a-f0-9]{64}$'),
    expires_at timestamptz NOT NULL,
    consumed_at timestamptz,
    PRIMARY KEY (
        tenant_id,
        source_key,
        connector_installation_id,
        installation_generation,
        state_digest
    ),
    CHECK (consumed_at IS NULL OR consumed_at < expires_at)
);

CREATE INDEX source_oauth_authorization_states_expiry_idx
    ON connector_runtime.source_oauth_authorization_states (expires_at)
    WHERE consumed_at IS NULL;

COMMENT ON TABLE connector_runtime.source_oauth_authorization_states IS
    'Digest-only, tenant- and generation-bound custody for one-use source OAuth state';
