CREATE TABLE connector_runtime.grafana_webhook_replay_claims (
    tenant_id text NOT NULL,
    source_instance_id text NOT NULL,
    connector_installation_id text NOT NULL,
    installation_generation bigint NOT NULL CHECK (installation_generation >= 1),
    signed_payload_digest text NOT NULL CHECK (signed_payload_digest ~ '^[a-f0-9]{64}$'),
    delivery_identity_digest text NOT NULL CHECK (delivery_identity_digest ~ '^[a-f0-9]{64}$'),
    claimed_at timestamptz NOT NULL,
    PRIMARY KEY (
        tenant_id, source_instance_id, connector_installation_id, installation_generation,
        signed_payload_digest
    )
);

CREATE TABLE connector_runtime.grafana_telemetry_custody (
    tenant_id text NOT NULL,
    source_instance_id text NOT NULL,
    connector_installation_id text NOT NULL,
    installation_generation bigint NOT NULL CHECK (installation_generation >= 1),
    request_digest text NOT NULL CHECK (request_digest ~ '^[a-f0-9]{64}$'),
    response_digest text NOT NULL CHECK (response_digest ~ '^[a-f0-9]{64}$'),
    request_object_key text NOT NULL CHECK (request_object_key ~ '^raw/v2/[a-f0-9]{64}$'),
    response_object_key text NOT NULL CHECK (response_object_key ~ '^raw/v2/[a-f0-9]{64}$'),
    stored_at timestamptz NOT NULL,
    PRIMARY KEY (
        tenant_id, source_instance_id, connector_installation_id, installation_generation,
        request_digest, response_digest
    )
);

COMMENT ON TABLE connector_runtime.grafana_webhook_replay_claims IS
    'Shared exact Grafana signed-payload claims; only the original delivery identity may retry';
COMMENT ON TABLE connector_runtime.grafana_telemetry_custody IS
    'Tenant-bound receipts for exact Grafana telemetry request/response objects';
