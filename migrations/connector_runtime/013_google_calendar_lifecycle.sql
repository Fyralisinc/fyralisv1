CREATE TABLE connector_runtime.google_calendar_lifecycle_revisions (
    tenant_id text NOT NULL,
    source_instance_id text NOT NULL,
    connector_installation_id text NOT NULL,
    installation_generation bigint NOT NULL CHECK (installation_generation >= 1),
    credential_subject text NOT NULL,
    collection text NOT NULL CHECK (collection IN ('calendar_list', 'events', 'acl')),
    calendar_id text NOT NULL,
    item_id text NOT NULL,
    collection_version bigint NOT NULL CHECK (collection_version >= 0),
    lifecycle_state text NOT NULL CHECK (
        lifecycle_state IN ('active', 'cancelled', 'removed', 'unavailable')
    ),
    basis text NOT NULL CHECK (basis IN ('custodied_page', 'acl_unavailable')),
    content_digest text NOT NULL CHECK (content_digest ~ '^[a-f0-9]{64}$'),
    revision_digest text NOT NULL CHECK (revision_digest ~ '^[a-f0-9]{64}$'),
    observed_at timestamptz NOT NULL,
    PRIMARY KEY (
        tenant_id, source_instance_id, connector_installation_id,
        installation_generation, credential_subject, collection, calendar_id,
        item_id, collection_version
    ),
    UNIQUE (
        tenant_id, source_instance_id, connector_installation_id,
        installation_generation, credential_subject, collection, calendar_id,
        item_id, revision_digest
    ),
    UNIQUE (
        tenant_id, source_instance_id, connector_installation_id,
        installation_generation, credential_subject, collection, calendar_id,
        item_id, collection_version, revision_digest
    ),
    CHECK (
        (collection = 'calendar_list' AND calendar_id = item_id
            AND lifecycle_state IN ('active', 'removed') AND basis = 'custodied_page')
        OR (collection = 'events' AND item_id <> '@collection'
            AND lifecycle_state IN ('active', 'cancelled') AND basis = 'custodied_page')
        OR (collection = 'acl' AND lifecycle_state IN ('active', 'removed')
            AND basis = 'custodied_page')
        OR (collection = 'acl' AND item_id = '@collection'
            AND lifecycle_state = 'unavailable' AND basis = 'acl_unavailable')
    )
);

CREATE TABLE connector_runtime.current_google_calendar_lifecycle (
    tenant_id text NOT NULL,
    source_instance_id text NOT NULL,
    connector_installation_id text NOT NULL,
    installation_generation bigint NOT NULL CHECK (installation_generation >= 1),
    credential_subject text NOT NULL,
    collection text NOT NULL CHECK (collection IN ('calendar_list', 'events', 'acl')),
    calendar_id text NOT NULL,
    item_id text NOT NULL,
    collection_version bigint NOT NULL CHECK (collection_version >= 0),
    revision_digest text NOT NULL CHECK (revision_digest ~ '^[a-f0-9]{64}$'),
    updated_at timestamptz NOT NULL,
    PRIMARY KEY (
        tenant_id, source_instance_id, connector_installation_id,
        installation_generation, credential_subject, collection, calendar_id, item_id
    ),
    FOREIGN KEY (
        tenant_id, source_instance_id, connector_installation_id,
        installation_generation, credential_subject, collection, calendar_id,
        item_id, collection_version, revision_digest
    ) REFERENCES connector_runtime.google_calendar_lifecycle_revisions (
        tenant_id, source_instance_id, connector_installation_id,
        installation_generation, credential_subject, collection, calendar_id,
        item_id, collection_version, revision_digest
    )
);

COMMENT ON TABLE connector_runtime.google_calendar_lifecycle_revisions IS
    'Immutable exact Calendar lifecycle facts; collection absence and ambiguous errors create no row';
COMMENT ON TABLE connector_runtime.current_google_calendar_lifecycle IS
    'Current monotonic Calendar item head within one independent collection and installation generation';
