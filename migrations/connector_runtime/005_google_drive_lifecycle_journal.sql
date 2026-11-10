CREATE TABLE connector_runtime.google_drive_lifecycle_plans (
    tenant_id text NOT NULL,
    source_instance_id text NOT NULL,
    connector_installation_id text NOT NULL,
    installation_generation bigint NOT NULL CHECK (installation_generation >= 1),
    root_file_id text NOT NULL,
    stable_inventory_digest text NOT NULL CHECK (stable_inventory_digest ~ '^[a-f0-9]{64}$'),
    inventory_digest text NOT NULL CHECK (inventory_digest ~ '^[a-f0-9]{64}$'),
    change_page_digest text NOT NULL CHECK (change_page_digest ~ '^[a-f0-9]{64}$'),
    plan_digest text NOT NULL CHECK (plan_digest ~ '^[a-f0-9]{64}$'),
    plan_payload jsonb NOT NULL CHECK (jsonb_typeof(plan_payload) = 'object'),
    action_count bigint NOT NULL CHECK (action_count >= 0),
    plan_state text NOT NULL CHECK (plan_state IN ('ACTIVE', 'COMPLETE')),
    admitted_at timestamptz NOT NULL,
    completed_at timestamptz,
    PRIMARY KEY (tenant_id, plan_digest),
    FOREIGN KEY (
        tenant_id, source_instance_id, connector_installation_id,
        installation_generation, root_file_id, stable_inventory_digest
    ) REFERENCES connector_runtime.google_drive_root_custody (
        tenant_id, source_instance_id, connector_installation_id,
        installation_generation, root_file_id, stable_inventory_digest
    ),
    CHECK ((plan_state = 'COMPLETE') = (completed_at IS NOT NULL))
);

CREATE TABLE connector_runtime.google_drive_lifecycle_actions (
    tenant_id text NOT NULL,
    plan_digest text NOT NULL CHECK (plan_digest ~ '^[a-f0-9]{64}$'),
    change_sequence bigint NOT NULL CHECK (change_sequence >= 0),
    action_priority smallint NOT NULL CHECK (action_priority IN (0, 1)),
    action_payload jsonb NOT NULL CHECK (jsonb_typeof(action_payload) = 'object'),
    action_state text NOT NULL CHECK (action_state IN ('PENDING', 'LEASED', 'COMPLETE')),
    attempt_number bigint NOT NULL DEFAULT 0 CHECK (attempt_number >= 0),
    lease_owner text,
    lease_expires_at timestamptz,
    result_digest text CHECK (result_digest IS NULL OR result_digest ~ '^[a-f0-9]{64}$'),
    completed_at timestamptz,
    PRIMARY KEY (tenant_id, plan_digest, change_sequence),
    FOREIGN KEY (tenant_id, plan_digest)
        REFERENCES connector_runtime.google_drive_lifecycle_plans (tenant_id, plan_digest),
    CHECK (
        (action_state = 'PENDING' AND attempt_number = 0 AND lease_owner IS NULL
            AND lease_expires_at IS NULL AND result_digest IS NULL AND completed_at IS NULL)
        OR (action_state = 'LEASED' AND attempt_number >= 1 AND lease_owner IS NOT NULL
            AND lease_expires_at IS NOT NULL AND result_digest IS NULL AND completed_at IS NULL)
        OR (action_state = 'COMPLETE' AND attempt_number >= 1 AND lease_owner IS NULL
            AND lease_expires_at IS NULL AND result_digest IS NOT NULL AND completed_at IS NOT NULL)
    )
);

CREATE TABLE connector_runtime.google_drive_lifecycle_action_attempts (
    tenant_id text NOT NULL,
    plan_digest text NOT NULL CHECK (plan_digest ~ '^[a-f0-9]{64}$'),
    change_sequence bigint NOT NULL CHECK (change_sequence >= 0),
    attempt_number bigint NOT NULL CHECK (attempt_number >= 1),
    worker_id text NOT NULL,
    lease_expires_at timestamptz NOT NULL,
    attempt_state text NOT NULL CHECK (attempt_state IN ('LEASED', 'LEASE_EXPIRED', 'COMPLETE')),
    started_at timestamptz NOT NULL,
    finished_at timestamptz,
    result_digest text CHECK (result_digest IS NULL OR result_digest ~ '^[a-f0-9]{64}$'),
    PRIMARY KEY (tenant_id, plan_digest, change_sequence, attempt_number),
    FOREIGN KEY (tenant_id, plan_digest, change_sequence)
        REFERENCES connector_runtime.google_drive_lifecycle_actions (
            tenant_id, plan_digest, change_sequence
        ),
    CHECK (
        (attempt_state = 'LEASED' AND finished_at IS NULL AND result_digest IS NULL)
        OR (attempt_state = 'LEASE_EXPIRED' AND finished_at IS NOT NULL AND result_digest IS NULL)
        OR (attempt_state = 'COMPLETE' AND finished_at IS NOT NULL AND result_digest IS NOT NULL)
    )
);

COMMENT ON TABLE connector_runtime.google_drive_lifecycle_plans IS
    'Immutable authority- and inventory-bound Google Drive lifecycle plans';
COMMENT ON TABLE connector_runtime.google_drive_lifecycle_action_attempts IS
    'Restart-auditable leases for Google Drive lifecycle actions; no provider execution occurs here';
