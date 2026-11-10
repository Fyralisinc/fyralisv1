CREATE TABLE connector_runtime.telegram_lifecycle_revisions (
    tenant_id text NOT NULL,
    source_instance_id text NOT NULL,
    connector_installation_id text NOT NULL,
    installation_generation bigint NOT NULL CHECK (installation_generation >= 1),
    account_user_id bigint NOT NULL CHECK (account_user_id >= 1),
    resource_kind text NOT NULL CHECK (resource_kind IN ('dialog', 'message', 'topic')),
    chat_id bigint NOT NULL CHECK (chat_id <> 0),
    resource_id bigint NOT NULL CHECK (resource_id <> 0),
    dimension text NOT NULL CHECK (
        dimension IN (
            'existence', 'content', 'relationship', 'interaction', 'media',
            'access', 'migration', 'alias', 'state'
        )
    ),
    collection_version bigint NOT NULL CHECK (collection_version >= 0),
    lifecycle_state text NOT NULL CHECK (
        lifecycle_state IN (
            'active', 'deleted', 'current', 'available', 'unavailable',
            'protected', 'revoked', 'migrated', 'closed'
        )
    ),
    basis text NOT NULL CHECK (basis IN ('custodied_message', 'exact_update')),
    fact_digest text NOT NULL CHECK (fact_digest ~ '^[a-f0-9]{64}$'),
    related_chat_id bigint CHECK (related_chat_id <> 0),
    revision_digest text NOT NULL CHECK (revision_digest ~ '^[a-f0-9]{64}$'),
    observed_at timestamptz NOT NULL,
    PRIMARY KEY (
        tenant_id, source_instance_id, connector_installation_id,
        installation_generation, account_user_id, resource_kind, chat_id,
        resource_id, dimension, collection_version
    ),
    UNIQUE (
        tenant_id, source_instance_id, connector_installation_id,
        installation_generation, account_user_id, resource_kind, chat_id,
        resource_id, dimension, revision_digest
    ),
    UNIQUE (
        tenant_id, source_instance_id, connector_installation_id,
        installation_generation, account_user_id, resource_kind, chat_id,
        resource_id, dimension, collection_version, revision_digest
    ),
    CHECK (
        (resource_kind = 'message' AND resource_id > 0 AND (
            (dimension = 'existence' AND lifecycle_state IN ('active', 'deleted'))
            OR (dimension IN ('content', 'relationship', 'interaction')
                AND lifecycle_state = 'current')
            OR (dimension = 'media'
                AND lifecycle_state IN ('available', 'unavailable', 'protected'))
        ))
        OR (resource_kind = 'dialog' AND resource_id = chat_id AND (
            (dimension = 'access' AND lifecycle_state IN ('active', 'revoked'))
            OR (dimension = 'migration' AND lifecycle_state = 'migrated'
                AND related_chat_id IS NOT NULL AND related_chat_id <> chat_id)
            OR (dimension = 'alias' AND lifecycle_state = 'current')
        ))
        OR (resource_kind = 'topic' AND resource_id > 0
            AND dimension = 'state'
            AND lifecycle_state IN ('active', 'closed', 'deleted'))
    ),
    CHECK ((dimension = 'migration') = (related_chat_id IS NOT NULL))
);

CREATE TABLE connector_runtime.current_telegram_lifecycle (
    tenant_id text NOT NULL,
    source_instance_id text NOT NULL,
    connector_installation_id text NOT NULL,
    installation_generation bigint NOT NULL CHECK (installation_generation >= 1),
    account_user_id bigint NOT NULL CHECK (account_user_id >= 1),
    resource_kind text NOT NULL CHECK (resource_kind IN ('dialog', 'message', 'topic')),
    chat_id bigint NOT NULL CHECK (chat_id <> 0),
    resource_id bigint NOT NULL CHECK (resource_id <> 0),
    dimension text NOT NULL CHECK (
        dimension IN (
            'existence', 'content', 'relationship', 'interaction', 'media',
            'access', 'migration', 'alias', 'state'
        )
    ),
    collection_version bigint NOT NULL CHECK (collection_version >= 0),
    revision_digest text NOT NULL CHECK (revision_digest ~ '^[a-f0-9]{64}$'),
    updated_at timestamptz NOT NULL,
    PRIMARY KEY (
        tenant_id, source_instance_id, connector_installation_id,
        installation_generation, account_user_id, resource_kind, chat_id,
        resource_id, dimension
    ),
    FOREIGN KEY (
        tenant_id, source_instance_id, connector_installation_id,
        installation_generation, account_user_id, resource_kind, chat_id,
        resource_id, dimension, collection_version, revision_digest
    ) REFERENCES connector_runtime.telegram_lifecycle_revisions (
        tenant_id, source_instance_id, connector_installation_id,
        installation_generation, account_user_id, resource_kind, chat_id,
        resource_id, dimension, collection_version, revision_digest
    )
);

COMMENT ON TABLE connector_runtime.telegram_lifecycle_revisions IS
    'Immutable exact Telegram lifecycle facts; absence and ambiguous errors create no row';
COMMENT ON TABLE connector_runtime.current_telegram_lifecycle IS
    'Current monotonic Telegram head independently keyed by lifecycle dimension';
