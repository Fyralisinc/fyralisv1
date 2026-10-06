CREATE TABLE connector_runtime.google_drive_root_custody (
    tenant_id text NOT NULL,
    source_instance_id text NOT NULL,
    connector_installation_id text NOT NULL,
    installation_generation bigint NOT NULL CHECK (installation_generation >= 1),
    root_file_id text NOT NULL,
    stable_inventory_digest text NOT NULL CHECK (stable_inventory_digest ~ '^[a-f0-9]{64}$'),
    receipt_payload jsonb NOT NULL CHECK (jsonb_typeof(receipt_payload) = 'object'),
    receipt_digest text NOT NULL CHECK (receipt_digest ~ '^[a-f0-9]{64}$'),
    created_at timestamptz NOT NULL,
    PRIMARY KEY (
        tenant_id, source_instance_id, connector_installation_id,
        installation_generation, root_file_id, stable_inventory_digest
    ),
    UNIQUE (
        tenant_id, source_instance_id, connector_installation_id,
        installation_generation, root_file_id, stable_inventory_digest, receipt_digest
    ),
    FOREIGN KEY (tenant_id, source_instance_id, connector_installation_id)
        REFERENCES connector_runtime.ingestion_installations (
            tenant_id, source_instance_id, connector_installation_id
        )
);

CREATE TABLE connector_runtime.current_google_drive_root_custody (
    tenant_id text NOT NULL,
    source_instance_id text NOT NULL,
    connector_installation_id text NOT NULL,
    installation_generation bigint NOT NULL CHECK (installation_generation >= 1),
    root_file_id text NOT NULL,
    stable_inventory_digest text NOT NULL CHECK (stable_inventory_digest ~ '^[a-f0-9]{64}$'),
    receipt_digest text NOT NULL CHECK (receipt_digest ~ '^[a-f0-9]{64}$'),
    updated_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, source_instance_id, connector_installation_id, root_file_id),
    FOREIGN KEY (
        tenant_id, source_instance_id, connector_installation_id,
        installation_generation, root_file_id, stable_inventory_digest, receipt_digest
    ) REFERENCES connector_runtime.google_drive_root_custody (
        tenant_id, source_instance_id, connector_installation_id,
        installation_generation, root_file_id, stable_inventory_digest, receipt_digest
    )
);

COMMENT ON TABLE connector_runtime.current_google_drive_root_custody IS
    'Atomic trusted selection of one complete Google Drive root-crawl custody receipt';
