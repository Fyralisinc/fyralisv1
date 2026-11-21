CREATE TABLE connector_runtime.google_drive_initial_hydration_work (
    tenant_id text NOT NULL,
    source_instance_id text NOT NULL,
    connector_installation_id text NOT NULL,
    installation_generation bigint NOT NULL CHECK (installation_generation >= 1),
    authority_digest char(64) NOT NULL CHECK (authority_digest ~ '^[a-f0-9]{64}$'),
    root_file_id text NOT NULL,
    root_receipt_digest char(64) NOT NULL CHECK (root_receipt_digest ~ '^[a-f0-9]{64}$'),
    permission_policy_digest char(64) NOT NULL CHECK (permission_policy_digest ~ '^[a-f0-9]{64}$'),
    file_id text NOT NULL,
    work_state text NOT NULL CHECK (work_state IN ('PENDING', 'LEASED', 'COMPLETE')),
    attempt_number bigint NOT NULL DEFAULT 0 CHECK (attempt_number >= 0),
    lease_owner text,
    lease_expires_at timestamptz,
    outcome text CHECK (outcome IS NULL OR outcome IN ('selected', 'parked')),
    result_digest char(64) CHECK (result_digest IS NULL OR result_digest ~ '^[a-f0-9]{64}$'),
    completed_at timestamptz,
    PRIMARY KEY (
        tenant_id, source_instance_id, connector_installation_id,
        installation_generation, root_file_id, root_receipt_digest,
        permission_policy_digest, file_id
    ),
    CHECK (
        (work_state = 'PENDING' AND attempt_number = 0 AND lease_owner IS NULL
            AND lease_expires_at IS NULL AND outcome IS NULL
            AND result_digest IS NULL AND completed_at IS NULL)
        OR (work_state = 'LEASED' AND attempt_number >= 1 AND lease_owner IS NOT NULL
            AND lease_expires_at IS NOT NULL AND outcome IS NULL
            AND result_digest IS NULL AND completed_at IS NULL)
        OR (work_state = 'COMPLETE' AND attempt_number >= 1 AND lease_owner IS NULL
            AND lease_expires_at IS NULL AND outcome IS NOT NULL
            AND result_digest IS NOT NULL AND completed_at IS NOT NULL)
    )
);

COMMENT ON TABLE connector_runtime.google_drive_initial_hydration_work IS
    'Restartable bounded initial Drive file hydration checkpoints; contains no provider content';
