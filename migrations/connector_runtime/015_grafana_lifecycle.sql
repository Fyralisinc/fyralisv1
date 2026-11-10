CREATE TABLE connector_runtime.grafana_lifecycle_revisions (
    tenant_id text NOT NULL,
    source_instance_id text NOT NULL,
    connector_installation_id text NOT NULL,
    installation_generation bigint NOT NULL CHECK (installation_generation >= 1),
    resource_kind text NOT NULL CHECK (
        resource_kind IN ('alert_occurrence', 'annotation', 'folder', 'dashboard', 'alert_rule')
    ),
    resource_id text NOT NULL,
    collection_version bigint NOT NULL CHECK (collection_version >= 1),
    lifecycle_state text NOT NULL CHECK (
        lifecycle_state IN ('firing', 'resolved', 'active', 'deleted')
    ),
    transition_kind text NOT NULL CHECK (transition_kind IN ('advanced', 'moved')),
    basis text NOT NULL CHECK (
        basis IN ('verified_webhook', 'custodied_poll', 'exact_provider_event')
    ),
    fact_digest text NOT NULL CHECK (fact_digest ~ '^[a-f0-9]{64}$'),
    parent_uid text,
    revision_digest text NOT NULL CHECK (revision_digest ~ '^[a-f0-9]{64}$'),
    observed_at timestamptz NOT NULL,
    PRIMARY KEY (
        tenant_id, source_instance_id, connector_installation_id, installation_generation,
        resource_kind, resource_id, collection_version
    ),
    UNIQUE (
        tenant_id, source_instance_id, connector_installation_id, installation_generation,
        resource_kind, resource_id, revision_digest
    ),
    UNIQUE (
        tenant_id, source_instance_id, connector_installation_id, installation_generation,
        resource_kind, resource_id, collection_version, revision_digest
    )
);

CREATE TABLE connector_runtime.current_grafana_lifecycle (
    tenant_id text NOT NULL,
    source_instance_id text NOT NULL,
    connector_installation_id text NOT NULL,
    installation_generation bigint NOT NULL CHECK (installation_generation >= 1),
    resource_kind text NOT NULL CHECK (
        resource_kind IN ('alert_occurrence', 'annotation', 'folder', 'dashboard', 'alert_rule')
    ),
    resource_id text NOT NULL,
    collection_version bigint NOT NULL CHECK (collection_version >= 1),
    revision_digest text NOT NULL CHECK (revision_digest ~ '^[a-f0-9]{64}$'),
    updated_at timestamptz NOT NULL,
    PRIMARY KEY (
        tenant_id, source_instance_id, connector_installation_id, installation_generation,
        resource_kind, resource_id
    ),
    FOREIGN KEY (
        tenant_id, source_instance_id, connector_installation_id, installation_generation,
        resource_kind, resource_id, collection_version, revision_digest
    ) REFERENCES connector_runtime.grafana_lifecycle_revisions (
        tenant_id, source_instance_id, connector_installation_id, installation_generation,
        resource_kind, resource_id, collection_version, revision_digest
    )
);

COMMENT ON TABLE connector_runtime.grafana_lifecycle_revisions IS
    'Immutable exact Grafana lifecycle facts; absence and ambiguous provider errors create no row';
COMMENT ON TABLE connector_runtime.current_grafana_lifecycle IS
    'Current monotonic Grafana resource head within one installation generation';
