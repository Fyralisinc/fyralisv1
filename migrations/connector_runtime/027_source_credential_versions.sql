CREATE TABLE connector_runtime.source_credential_versions (
    tenant_id text NOT NULL,
    source_key text NOT NULL CHECK (source_key ~ '^[a-z][a-z0-9_]{0,63}$'),
    connector_installation_id text NOT NULL CHECK (btrim(connector_installation_id) <> ''),
    installation_generation bigint NOT NULL CHECK (installation_generation >= 1),
    credential_version bigint NOT NULL CHECK (credential_version >= 1),
    credential_digest char(64) NOT NULL CHECK (credential_digest ~ '^[a-f0-9]{64}$'),
    state text NOT NULL CHECK (
        state IN ('pending_projection', 'active', 'superseded', 'reconnect_required')
    ),
    provider_expires_at timestamptz,
    refresh_lease_owner text CHECK (
        refresh_lease_owner IS NULL OR btrim(refresh_lease_owner) <> ''
    ),
    refresh_lease_expires_at timestamptz,
    created_at timestamptz NOT NULL,
    activated_at timestamptz,
    terminal_at timestamptz,
    PRIMARY KEY (
        tenant_id,
        source_key,
        connector_installation_id,
        installation_generation,
        credential_version
    ),
    CHECK (
        (refresh_lease_owner IS NULL) = (refresh_lease_expires_at IS NULL)
    ),
    CHECK (
        (state = 'active' AND activated_at IS NOT NULL AND terminal_at IS NULL)
        OR (state = 'pending_projection' AND activated_at IS NULL AND terminal_at IS NULL)
        OR (state IN ('superseded', 'reconnect_required') AND terminal_at IS NOT NULL)
    ),
    CHECK (provider_expires_at IS NULL OR provider_expires_at > created_at)
);

CREATE UNIQUE INDEX source_credential_versions_one_active_idx
    ON connector_runtime.source_credential_versions (
        tenant_id,
        source_key,
        connector_installation_id,
        installation_generation
    )
    WHERE state = 'active';

CREATE UNIQUE INDEX source_credential_versions_one_pending_idx
    ON connector_runtime.source_credential_versions (
        tenant_id,
        source_key,
        connector_installation_id,
        installation_generation
    )
    WHERE state = 'pending_projection';

CREATE INDEX source_credential_versions_refresh_due_idx
    ON connector_runtime.source_credential_versions (provider_expires_at)
    WHERE state = 'active';

COMMENT ON TABLE connector_runtime.source_credential_versions IS
    'Digest-only credential projection generations and refresh leases; provider secret bytes remain external';
