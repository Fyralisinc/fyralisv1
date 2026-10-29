CREATE TABLE connector_runtime.gmail_mailbox_state_revisions (
    tenant_id text NOT NULL,
    source_instance_id text NOT NULL,
    connector_installation_id text NOT NULL,
    installation_generation bigint NOT NULL CHECK (installation_generation >= 1),
    mailbox_address text NOT NULL,
    message_id text NOT NULL,
    thread_id text NOT NULL,
    history_id text NOT NULL CHECK (history_id ~ '^[0-9]+$'),
    basis text NOT NULL CHECK (
        basis IN ('full_hydration', 'history_hydration', 'history_delete')
    ),
    lifecycle_state text NOT NULL CHECK (lifecycle_state IN ('active', 'deleted')),
    label_ids jsonb NOT NULL CHECK (jsonb_typeof(label_ids) = 'array'),
    custody_digest text CHECK (custody_digest IS NULL OR custody_digest ~ '^[a-f0-9]{64}$'),
    revision_digest text NOT NULL CHECK (revision_digest ~ '^[a-f0-9]{64}$'),
    observed_at timestamptz NOT NULL,
    PRIMARY KEY (
        tenant_id, source_instance_id, connector_installation_id,
        installation_generation, mailbox_address, message_id, history_id
    ),
    UNIQUE (
        tenant_id, source_instance_id, connector_installation_id,
        installation_generation, mailbox_address, message_id, revision_digest
    ),
    CHECK (
        (
            lifecycle_state = 'active'
            AND basis IN ('full_hydration', 'history_hydration')
            AND custody_digest IS NOT NULL
        )
        OR (
            lifecycle_state = 'deleted'
            AND basis = 'history_delete'
            AND custody_digest IS NULL
            AND label_ids = '[]'::jsonb
        )
    )
);

CREATE TABLE connector_runtime.current_gmail_mailbox_state (
    tenant_id text NOT NULL,
    source_instance_id text NOT NULL,
    connector_installation_id text NOT NULL,
    installation_generation bigint NOT NULL CHECK (installation_generation >= 1),
    mailbox_address text NOT NULL,
    message_id text NOT NULL,
    history_id text NOT NULL CHECK (history_id ~ '^[0-9]+$'),
    revision_digest text NOT NULL CHECK (revision_digest ~ '^[a-f0-9]{64}$'),
    updated_at timestamptz NOT NULL,
    PRIMARY KEY (
        tenant_id, source_instance_id, connector_installation_id,
        installation_generation, mailbox_address, message_id
    ),
    FOREIGN KEY (
        tenant_id, source_instance_id, connector_installation_id,
        installation_generation, mailbox_address, message_id, history_id
    ) REFERENCES connector_runtime.gmail_mailbox_state_revisions (
        tenant_id, source_instance_id, connector_installation_id,
        installation_generation, mailbox_address, message_id, history_id
    )
);

COMMENT ON TABLE connector_runtime.gmail_mailbox_state_revisions IS
    'Immutable exact Gmail mailbox-state classifications; list absence never creates a row';
COMMENT ON TABLE connector_runtime.current_gmail_mailbox_state IS
    'Current monotonic Gmail mailbox occurrence state within one installation generation';
