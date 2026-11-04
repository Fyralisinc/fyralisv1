CREATE TABLE semantic_runs.product_notification_reads (
    tenant_id text NOT NULL,
    principal_id text NOT NULL,
    notification_id text NOT NULL,
    read_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, principal_id, notification_id)
);

COMMENT ON TABLE semantic_runs.product_notification_reads IS
'Per-user acknowledgement receipts for derived product notifications; source changes remain authoritative elsewhere.';
