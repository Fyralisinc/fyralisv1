-- Controlled WhatsApp operator re-pairing. Pairing material is encrypted by the gateway before
-- persistence; this journal contains only its digest/access fence in plaintext.
CREATE TABLE connector_runtime.whatsapp_gateway_repair_requests (
    tenant_id text NOT NULL,
    installation_id text NOT NULL,
    request_id uuid NOT NULL,
    predecessor_generation bigint CHECK (predecessor_generation IS NULL OR predecessor_generation >= 1),
    successor_generation bigint NOT NULL CHECK (successor_generation >= 1),
    access_token_digest text NOT NULL CHECK (access_token_digest ~ '^[a-f0-9]{64}$'),
    state text NOT NULL CHECK (state IN ('awaiting','ready','consumed','paired','expired')),
    delivery_kind text NOT NULL CHECK (delivery_kind = 'qr'),
    encrypted_delivery bytea,
    delivery_digest text CHECK (delivery_digest IS NULL OR delivery_digest ~ '^[a-f0-9]{64}$'),
    expires_at timestamptz NOT NULL,
    delivered_at timestamptz,
    consumed_at timestamptz,
    paired_account_digest text CHECK (
        paired_account_digest IS NULL OR paired_account_digest ~ '^[a-f0-9]{64}$'
    ),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, installation_id, request_id),
    FOREIGN KEY (tenant_id, installation_id, predecessor_generation)
        REFERENCES connector_runtime.whatsapp_gateway_sessions
            (tenant_id, installation_id, installation_generation),
    FOREIGN KEY (tenant_id, installation_id, successor_generation)
        REFERENCES connector_runtime.whatsapp_gateway_sessions
            (tenant_id, installation_id, installation_generation),
    CHECK (
        (predecessor_generation IS NULL AND successor_generation = 1)
        OR successor_generation > predecessor_generation
    ),
    CHECK (
        (state = 'awaiting' AND encrypted_delivery IS NULL AND delivery_digest IS NULL
            AND delivered_at IS NULL AND consumed_at IS NULL AND paired_account_digest IS NULL)
        OR (state = 'ready' AND encrypted_delivery IS NOT NULL AND delivery_digest IS NOT NULL
            AND delivered_at IS NOT NULL AND consumed_at IS NULL AND paired_account_digest IS NULL)
        OR (state = 'consumed' AND encrypted_delivery IS NOT NULL AND delivery_digest IS NOT NULL
            AND delivered_at IS NOT NULL AND consumed_at IS NOT NULL AND paired_account_digest IS NULL)
        OR (state = 'paired' AND encrypted_delivery IS NULL AND delivery_digest IS NOT NULL
            AND delivered_at IS NOT NULL AND paired_account_digest IS NOT NULL)
        OR (state = 'expired' AND encrypted_delivery IS NULL)
    )
);

CREATE UNIQUE INDEX whatsapp_gateway_one_open_repair_idx
    ON connector_runtime.whatsapp_gateway_repair_requests (tenant_id, installation_id)
    WHERE state IN ('awaiting','ready','consumed');

ALTER TABLE connector_runtime.whatsapp_gateway_repair_requests ENABLE ROW LEVEL SECURITY;
ALTER TABLE connector_runtime.whatsapp_gateway_repair_requests FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation
    ON connector_runtime.whatsapp_gateway_repair_requests
    USING (tenant_id = current_setting('fyralis.tenant_id', true))
    WITH CHECK (tenant_id = current_setting('fyralis.tenant_id', true));
