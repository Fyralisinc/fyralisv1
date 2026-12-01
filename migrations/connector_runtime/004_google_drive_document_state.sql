CREATE TABLE connector_runtime.google_drive_document_state (
    tenant_id text NOT NULL,
    source_instance_id text NOT NULL,
    connector_installation_id text NOT NULL,
    installation_generation bigint NOT NULL CHECK (installation_generation >= 1),
    root_file_id text NOT NULL,
    stable_inventory_digest text NOT NULL CHECK (stable_inventory_digest ~ '^[a-f0-9]{64}$'),
    root_receipt_digest text NOT NULL CHECK (root_receipt_digest ~ '^[a-f0-9]{64}$'),
    file_id text NOT NULL,
    document_receipt_digest text NOT NULL CHECK (document_receipt_digest ~ '^[a-f0-9]{64}$'),
    permission_receipt_digest text NOT NULL CHECK (permission_receipt_digest ~ '^[a-f0-9]{64}$'),
    permission_policy_digest text NOT NULL CHECK (permission_policy_digest ~ '^[a-f0-9]{64}$'),
    selection_payload jsonb NOT NULL CHECK (jsonb_typeof(selection_payload) = 'object'),
    selection_digest text NOT NULL CHECK (selection_digest ~ '^[a-f0-9]{64}$'),
    created_at timestamptz NOT NULL,
    PRIMARY KEY (
        tenant_id, source_instance_id, connector_installation_id,
        installation_generation, file_id, selection_digest
    ),
    UNIQUE (
        tenant_id, source_instance_id, connector_installation_id,
        installation_generation, root_file_id, stable_inventory_digest,
        root_receipt_digest, file_id, document_receipt_digest,
        permission_receipt_digest, permission_policy_digest, selection_digest
    ),
    FOREIGN KEY (
        tenant_id, source_instance_id, connector_installation_id,
        installation_generation, root_file_id, stable_inventory_digest, root_receipt_digest
    ) REFERENCES connector_runtime.google_drive_root_custody (
        tenant_id, source_instance_id, connector_installation_id,
        installation_generation, root_file_id, stable_inventory_digest, receipt_digest
    )
);

CREATE TABLE connector_runtime.current_google_drive_document_state (
    tenant_id text NOT NULL,
    source_instance_id text NOT NULL,
    connector_installation_id text NOT NULL,
    installation_generation bigint NOT NULL CHECK (installation_generation >= 1),
    file_id text NOT NULL,
    selection_digest text NOT NULL CHECK (selection_digest ~ '^[a-f0-9]{64}$'),
    updated_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, source_instance_id, connector_installation_id, file_id),
    FOREIGN KEY (
        tenant_id, source_instance_id, connector_installation_id,
        installation_generation, file_id, selection_digest
    ) REFERENCES connector_runtime.google_drive_document_state (
        tenant_id, source_instance_id, connector_installation_id,
        installation_generation, file_id, selection_digest
    )
);

COMMENT ON TABLE connector_runtime.current_google_drive_document_state IS
    'Atomic trusted selection of current Drive content, permission and mapping lineage';
