-- Durable transport link between one admitted WhatsApp command, Product Ask and its final reply.
-- Product answer receipts remain in semantic_runs.product_ask_requests; provider delivery remains
-- in the edge control-delivery table introduced by migration 051.
CREATE TABLE connector_runtime.whatsapp_product_questions (
    tenant_id text NOT NULL,
    installation_id text NOT NULL,
    installation_generation bigint NOT NULL CHECK (installation_generation >= 1),
    event_id text NOT NULL CHECK (event_id ~ '^[a-f0-9]{64}$'),
    command_disposition text NOT NULL CHECK (
        command_disposition IN ('usage','oversized','question')
    ),
    question text CHECK (question IS NULL OR (length(question) BETWEEN 1 AND 4000)),
    product_ask_request_id text NOT NULL,
    principal_digest text NOT NULL CHECK (principal_digest ~ '^[a-f0-9]{64}$'),
    body_digest text NOT NULL CHECK (body_digest ~ '^[a-f0-9]{64}$'),
    status text NOT NULL CHECK (status IN (
        'received','ask_submitted','reply_prepared','reply_published'
    )),
    reply_payload jsonb,
    reply_topic text,
    reply_partition integer CHECK (reply_partition IS NULL OR reply_partition >= 0),
    reply_offset bigint CHECK (reply_offset IS NULL OR reply_offset >= 0),
    lease_owner text,
    lease_expires_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, installation_id, installation_generation, event_id),
    UNIQUE (tenant_id, installation_id, installation_generation, product_ask_request_id),
    FOREIGN KEY (tenant_id, installation_id, installation_generation, event_id)
        REFERENCES connector_runtime.whatsapp_gateway_messages
            (tenant_id, installation_id, installation_generation, event_id),
    FOREIGN KEY (tenant_id, installation_id, installation_generation, event_id)
        REFERENCES connector_runtime.whatsapp_gateway_messages
            (tenant_id, installation_id, installation_generation, event_id),
    CHECK ((lease_owner IS NULL) = (lease_expires_at IS NULL)),
    CHECK ((command_disposition = 'question') = (question IS NOT NULL)),
    CHECK (
        (status IN ('received','ask_submitted') AND reply_payload IS NULL
            AND reply_topic IS NULL AND reply_partition IS NULL AND reply_offset IS NULL)
        OR (status = 'reply_prepared' AND reply_payload IS NOT NULL
            AND reply_topic IS NULL AND reply_partition IS NULL AND reply_offset IS NULL)
        OR (status = 'reply_published' AND reply_payload IS NOT NULL
            AND reply_topic = 'fyralis.v1.control.whatsapp'
            AND reply_partition IS NOT NULL AND reply_offset IS NOT NULL)
    )
);

CREATE INDEX whatsapp_product_questions_work_idx
    ON connector_runtime.whatsapp_product_questions (
        tenant_id, status, lease_expires_at, created_at, event_id
    );

ALTER TABLE connector_runtime.whatsapp_product_questions ENABLE ROW LEVEL SECURITY;
ALTER TABLE connector_runtime.whatsapp_product_questions FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON connector_runtime.whatsapp_product_questions
    USING (tenant_id = current_setting('fyralis.tenant_id', true))
    WITH CHECK (tenant_id = current_setting('fyralis.tenant_id', true));
