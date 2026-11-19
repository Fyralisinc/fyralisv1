-- Durable WhatsApp edge custody.  Authentication/message replay material is encrypted by the
-- gateway before it crosses this boundary; the database never receives the encryption key.
CREATE TABLE connector_runtime.whatsapp_gateway_sessions (
    tenant_id text NOT NULL,
    installation_id text NOT NULL,
    installation_generation bigint NOT NULL CHECK (installation_generation >= 1),
    lifecycle_state text NOT NULL CHECK (lifecycle_state IN ('pairing','active','revoked')),
    auth_snapshot bytea,
    auth_revision bigint NOT NULL DEFAULT 0 CHECK (auth_revision >= 0),
    encryption_key_id text NOT NULL,
    owner_token text,
    lease_expires_at timestamptz,
    paired_account_digest text CHECK (
        paired_account_digest IS NULL OR paired_account_digest ~ '^[a-f0-9]{64}$'
    ),
    migration_receipt jsonb,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    revoked_at timestamptz,
    PRIMARY KEY (tenant_id, installation_id, installation_generation),
    CHECK ((owner_token IS NULL) = (lease_expires_at IS NULL)),
    CHECK (
        (lifecycle_state = 'revoked' AND auth_snapshot IS NULL AND owner_token IS NULL
            AND revoked_at IS NOT NULL)
        OR (lifecycle_state <> 'revoked' AND revoked_at IS NULL)
    )
);

CREATE TABLE connector_runtime.whatsapp_gateway_edge_inbox (
    tenant_id text NOT NULL,
    installation_id text NOT NULL,
    installation_generation bigint NOT NULL CHECK (installation_generation >= 1),
    event_id text NOT NULL CHECK (event_id ~ '^[a-f0-9]{64}$'),
    provider_message_id text NOT NULL,
    chat_jid text NOT NULL,
    sender_jid text NOT NULL,
    admission_mode text NOT NULL CHECK (admission_mode IN ('company','bot','self-chat')),
    from_me boolean NOT NULL,
    paired_account_digest text NOT NULL CHECK (paired_account_digest ~ '^[a-f0-9]{64}$'),
    sender_identity_digest text NOT NULL CHECK (sender_identity_digest ~ '^[a-f0-9]{64}$'),
    encrypted_provider_message bytea,
    inbound_payload jsonb,
    state text NOT NULL CHECK (state IN (
        'accepted','retry_wait','publish_pending','published','dlq_pending','dead_lettered'
    )),
    attempt_count integer NOT NULL DEFAULT 0 CHECK (attempt_count >= 0),
    next_attempt_at timestamptz,
    last_failure_code text,
    lease_owner text,
    lease_expires_at timestamptz,
    raw_topic text,
    raw_partition integer CHECK (raw_partition IS NULL OR raw_partition >= 0),
    raw_offset bigint CHECK (raw_offset IS NULL OR raw_offset >= 0),
    dlq_topic text,
    dlq_partition integer CHECK (dlq_partition IS NULL OR dlq_partition >= 0),
    dlq_offset bigint CHECK (dlq_offset IS NULL OR dlq_offset >= 0),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, installation_id, installation_generation, event_id),
    UNIQUE (tenant_id, installation_id, installation_generation, provider_message_id),
    FOREIGN KEY (tenant_id, installation_id, installation_generation)
        REFERENCES connector_runtime.whatsapp_gateway_sessions
            (tenant_id, installation_id, installation_generation),
    CHECK ((lease_owner IS NULL) = (lease_expires_at IS NULL)),
    CHECK ((state IN ('published','dead_lettered')) OR encrypted_provider_message IS NOT NULL),
    CHECK ((state NOT IN ('publish_pending','published')) OR inbound_payload IS NOT NULL),
    CHECK (
        (raw_topic IS NULL AND raw_partition IS NULL AND raw_offset IS NULL)
        OR (state = 'published' AND raw_topic = 'fyralis.v1.raw.whatsapp'
            AND raw_partition IS NOT NULL AND raw_offset IS NOT NULL)
    ),
    CHECK (
        (dlq_topic IS NULL AND dlq_partition IS NULL AND dlq_offset IS NULL)
        OR (state = 'dead_lettered' AND dlq_topic = 'fyralis.v1.dlq.whatsapp'
            AND dlq_partition IS NOT NULL AND dlq_offset IS NOT NULL)
    )
);

CREATE INDEX whatsapp_gateway_edge_inbox_pending_idx
    ON connector_runtime.whatsapp_gateway_edge_inbox (
        tenant_id, installation_id, installation_generation, state, next_attempt_at, created_at
    );

CREATE TABLE connector_runtime.whatsapp_gateway_ack_deliveries (
    tenant_id text NOT NULL,
    installation_id text NOT NULL,
    installation_generation bigint NOT NULL CHECK (installation_generation >= 1),
    acknowledgement_id text NOT NULL CHECK (acknowledgement_id ~ '^[a-f0-9]{64}$'),
    event_id text NOT NULL CHECK (event_id ~ '^[a-f0-9]{64}$'),
    payload_digest text NOT NULL CHECK (payload_digest ~ '^[a-f0-9]{64}$'),
    acknowledgement_payload jsonb NOT NULL,
    control_topic text NOT NULL CHECK (control_topic = 'fyralis.v1.control.whatsapp'),
    control_partition integer NOT NULL CHECK (control_partition >= 0),
    control_offset bigint NOT NULL CHECK (control_offset >= 0),
    state text NOT NULL CHECK (state IN (
        'pending','retry_wait','sending','sent','ambiguous','dead_lettered'
    )),
    attempt_count integer NOT NULL DEFAULT 0 CHECK (attempt_count >= 0),
    next_attempt_at timestamptz,
    last_failure_code text,
    provider_message_id text,
    lease_owner text,
    lease_expires_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    sent_at timestamptz,
    PRIMARY KEY (tenant_id, installation_id, installation_generation, acknowledgement_id),
    UNIQUE (tenant_id, installation_id, installation_generation, event_id),
    FOREIGN KEY (tenant_id, installation_id, installation_generation, event_id)
        REFERENCES connector_runtime.whatsapp_gateway_edge_inbox
            (tenant_id, installation_id, installation_generation, event_id),
    CHECK ((lease_owner IS NULL) = (lease_expires_at IS NULL)),
    CHECK (
        (state = 'sent' AND provider_message_id IS NOT NULL AND sent_at IS NOT NULL)
        OR (state <> 'sent' AND sent_at IS NULL)
    )
);

CREATE INDEX whatsapp_gateway_ack_deliveries_pending_idx
    ON connector_runtime.whatsapp_gateway_ack_deliveries (
        tenant_id, installation_id, installation_generation, state, next_attempt_at, created_at
    );

CREATE TABLE connector_runtime.whatsapp_gateway_sent_provider_ids (
    tenant_id text NOT NULL,
    installation_id text NOT NULL,
    installation_generation bigint NOT NULL CHECK (installation_generation >= 1),
    provider_message_id text NOT NULL,
    acknowledgement_id text,
    source text NOT NULL CHECK (source IN ('legacy','durable')),
    recorded_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, installation_id, installation_generation, provider_message_id),
    FOREIGN KEY (tenant_id, installation_id, installation_generation)
        REFERENCES connector_runtime.whatsapp_gateway_sessions
            (tenant_id, installation_id, installation_generation)
);

CREATE TABLE connector_runtime.whatsapp_gateway_legacy_acknowledgements (
    tenant_id text NOT NULL,
    installation_id text NOT NULL,
    installation_generation bigint NOT NULL CHECK (installation_generation >= 1),
    acknowledgement_id text NOT NULL CHECK (acknowledgement_id ~ '^[a-f0-9]{64}$'),
    state text NOT NULL CHECK (state IN ('sent','ambiguous')),
    provider_message_id text,
    imported_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, installation_id, installation_generation, acknowledgement_id),
    FOREIGN KEY (tenant_id, installation_id, installation_generation)
        REFERENCES connector_runtime.whatsapp_gateway_sessions
            (tenant_id, installation_id, installation_generation),
    CHECK ((state = 'sent') = (provider_message_id IS NOT NULL))
);

-- Migration 050 remains immutable.  Clarify that Kafka publication and provider delivery are
-- distinct facts, and make the deterministic control payload durable before publication.
ALTER TABLE connector_runtime.whatsapp_gateway_messages
    DROP CONSTRAINT whatsapp_gateway_messages_status_check;
ALTER TABLE connector_runtime.whatsapp_gateway_messages
    DROP CONSTRAINT whatsapp_gateway_messages_check;
ALTER TABLE connector_runtime.whatsapp_gateway_messages
    ADD COLUMN admission_mode text CHECK (admission_mode IN ('company','bot','self-chat')),
    ADD COLUMN from_me boolean,
    ADD COLUMN paired_account_digest text CHECK (
        paired_account_digest IS NULL OR paired_account_digest ~ '^[a-f0-9]{64}$'
    ),
    ADD COLUMN sender_identity_digest text CHECK (
        sender_identity_digest IS NULL OR sender_identity_digest ~ '^[a-f0-9]{64}$'
    );
UPDATE connector_runtime.whatsapp_gateway_messages
SET status = 'ack_published'
WHERE status = 'acknowledged';
ALTER TABLE connector_runtime.whatsapp_gateway_messages
    ADD CONSTRAINT whatsapp_gateway_messages_status_v2
    CHECK (status IN ('received','ack_pending','ack_published'));
ALTER TABLE connector_runtime.whatsapp_gateway_messages
    ADD CONSTRAINT whatsapp_gateway_messages_ack_state_v2
    CHECK (
        (status = 'received' AND acknowledgement_payload IS NULL
            AND acknowledgement_topic IS NULL AND acknowledgement_partition IS NULL
            AND acknowledgement_offset IS NULL AND acknowledged_at IS NULL)
        OR
        (status = 'ack_pending' AND acknowledgement_payload IS NOT NULL
            AND acknowledgement_topic IS NULL AND acknowledgement_partition IS NULL
            AND acknowledgement_offset IS NULL AND acknowledged_at IS NULL)
        OR
        (status = 'ack_published' AND acknowledgement_payload IS NOT NULL
            AND acknowledgement_topic = 'fyralis.v1.control.whatsapp'
            AND acknowledgement_partition IS NOT NULL AND acknowledgement_offset IS NOT NULL
            AND acknowledged_at IS NOT NULL)
    );

DO $rls$
DECLARE
    relation text;
BEGIN
    FOREACH relation IN ARRAY ARRAY[
        'whatsapp_gateway_sessions',
        'whatsapp_gateway_edge_inbox',
        'whatsapp_gateway_ack_deliveries',
        'whatsapp_gateway_sent_provider_ids',
        'whatsapp_gateway_legacy_acknowledgements'
    ]
    LOOP
        EXECUTE format('ALTER TABLE connector_runtime.%I ENABLE ROW LEVEL SECURITY', relation);
        EXECUTE format('ALTER TABLE connector_runtime.%I FORCE ROW LEVEL SECURITY', relation);
        EXECUTE format(
            'CREATE POLICY tenant_isolation ON connector_runtime.%I '
            'USING (tenant_id = current_setting(''fyralis.tenant_id'', true)) '
            'WITH CHECK (tenant_id = current_setting(''fyralis.tenant_id'', true))',
            relation
        );
    END LOOP;
END
$rls$;
