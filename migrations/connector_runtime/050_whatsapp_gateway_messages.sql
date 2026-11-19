-- Phase-one WhatsApp gateway custody: metadata only. Media bytes remain in object storage;
-- no row is Evidence and no model/intelligence path reads this table.
CREATE TABLE connector_runtime.whatsapp_gateway_messages (
    tenant_id text NOT NULL,
    installation_id text NOT NULL,
    installation_generation bigint NOT NULL CHECK (installation_generation >= 1),
    event_id text NOT NULL CHECK (event_id ~ '^[a-f0-9]{64}$'),
    provider_message_id text NOT NULL,
    chat_jid text NOT NULL,
    sender_jid text NOT NULL,
    received_at timestamptz NOT NULL,
    message_kind text NOT NULL CHECK (message_kind IN ('text','audio','video','file')),
    inbound_topic text NOT NULL CHECK (inbound_topic = 'fyralis.v1.raw.whatsapp'),
    inbound_partition integer NOT NULL CHECK (inbound_partition >= 0),
    inbound_offset bigint NOT NULL CHECK (inbound_offset >= 0),
    inbound_digest text NOT NULL CHECK (inbound_digest ~ '^[a-f0-9]{64}$'),
    inbound_payload jsonb NOT NULL,
    status text NOT NULL CHECK (status IN ('received','acknowledged')),
    acknowledgement_payload jsonb,
    acknowledgement_topic text,
    acknowledgement_partition integer CHECK (
        acknowledgement_partition IS NULL OR acknowledgement_partition >= 0
    ),
    acknowledgement_offset bigint CHECK (
        acknowledgement_offset IS NULL OR acknowledgement_offset >= 0
    ),
    created_at timestamptz NOT NULL DEFAULT now(),
    acknowledged_at timestamptz,
    PRIMARY KEY (tenant_id, installation_id, installation_generation, event_id),
    UNIQUE (tenant_id, installation_id, installation_generation, provider_message_id),
    CHECK (
        (status = 'received' AND acknowledgement_payload IS NULL
            AND acknowledgement_topic IS NULL AND acknowledgement_partition IS NULL
            AND acknowledgement_offset IS NULL AND acknowledged_at IS NULL)
        OR
        (status = 'acknowledged' AND acknowledgement_payload IS NOT NULL
            AND acknowledgement_topic = 'fyralis.v1.control.whatsapp'
            AND acknowledgement_partition IS NOT NULL AND acknowledgement_offset IS NOT NULL
            AND acknowledged_at IS NOT NULL)
    )
);

CREATE INDEX whatsapp_gateway_messages_received_idx
    ON connector_runtime.whatsapp_gateway_messages (
        tenant_id, installation_id, installation_generation, received_at, event_id
    );

ALTER TABLE connector_runtime.whatsapp_gateway_messages ENABLE ROW LEVEL SECURITY;
ALTER TABLE connector_runtime.whatsapp_gateway_messages FORCE ROW LEVEL SECURITY;
-- The bundle's security/001_tenant_rls.sql migration installs the shared
-- fyralis_tenant_isolation policy after connector-runtime tables exist.
