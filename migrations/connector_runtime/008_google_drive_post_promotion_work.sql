CREATE TABLE connector_runtime.google_drive_post_promotion_work (
    tenant_id text NOT NULL,
    plan_digest text NOT NULL CHECK (plan_digest ~ '^[a-f0-9]{64}$'),
    change_sequence bigint NOT NULL CHECK (change_sequence >= 0),
    work_kind text NOT NULL CHECK (
        work_kind IN ('refresh_tracked_file', 'acquire_new_document')
    ),
    file_id text NOT NULL,
    input_digest text NOT NULL CHECK (input_digest ~ '^[a-f0-9]{64}$'),
    input_payload jsonb NOT NULL CHECK (jsonb_typeof(input_payload) = 'object'),
    promotion_digest text NOT NULL CHECK (promotion_digest ~ '^[a-f0-9]{64}$'),
    promotion_payload jsonb NOT NULL CHECK (jsonb_typeof(promotion_payload) = 'object'),
    work_state text NOT NULL CHECK (work_state IN ('PENDING', 'LEASED', 'COMPLETE')),
    attempt_number bigint NOT NULL DEFAULT 0 CHECK (attempt_number >= 0),
    lease_owner text,
    lease_expires_at timestamptz,
    result_digest text CHECK (result_digest IS NULL OR result_digest ~ '^[a-f0-9]{64}$'),
    result_payload jsonb CHECK (result_payload IS NULL OR jsonb_typeof(result_payload) = 'object'),
    completed_at timestamptz,
    PRIMARY KEY (tenant_id, plan_digest, change_sequence),
    FOREIGN KEY (tenant_id, plan_digest, change_sequence)
        REFERENCES connector_runtime.google_drive_lifecycle_actions (
            tenant_id, plan_digest, change_sequence
        ),
    CHECK (
        (work_state = 'PENDING' AND attempt_number = 0 AND lease_owner IS NULL
            AND lease_expires_at IS NULL AND result_digest IS NULL
            AND result_payload IS NULL AND completed_at IS NULL)
        OR (work_state = 'LEASED' AND attempt_number >= 1 AND lease_owner IS NOT NULL
            AND lease_expires_at IS NOT NULL AND result_digest IS NULL
            AND result_payload IS NULL AND completed_at IS NULL)
        OR (work_state = 'COMPLETE' AND attempt_number >= 1 AND lease_owner IS NULL
            AND lease_expires_at IS NULL AND result_digest IS NOT NULL AND result_payload IS NOT NULL
            AND completed_at IS NOT NULL)
    )
);

COMMENT ON TABLE connector_runtime.google_drive_post_promotion_work IS
    'Restartable document acquisition obligations derived from completed Drive lifecycle actions';
