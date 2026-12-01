CREATE TABLE connector_runtime.google_drive_lifecycle_successors (
    tenant_id text NOT NULL,
    plan_digest text NOT NULL CHECK (plan_digest ~ '^[a-f0-9]{64}$'),
    prior_root_receipt_digest text NOT NULL
        CHECK (prior_root_receipt_digest ~ '^[a-f0-9]{64}$'),
    successor_root_receipt_digest text NOT NULL
        CHECK (successor_root_receipt_digest ~ '^[a-f0-9]{64}$'),
    stage_payload jsonb NOT NULL CHECK (jsonb_typeof(stage_payload) = 'object'),
    staged_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, plan_digest),
    FOREIGN KEY (tenant_id, plan_digest)
        REFERENCES connector_runtime.google_drive_lifecycle_plans (tenant_id, plan_digest),
    CHECK (prior_root_receipt_digest <> successor_root_receipt_digest)
);

COMMENT ON TABLE connector_runtime.google_drive_lifecycle_successors IS
    'Exact custodied successor root staged once per Google Drive lifecycle plan before membership effects';
