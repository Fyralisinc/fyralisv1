CREATE TABLE workflow_assimilation.shared_identity_sessions (
    tenant_id text NOT NULL,
    batch_id text NOT NULL,
    request_json jsonb NOT NULL,
    snapshot_json jsonb NOT NULL,
    lookups_json jsonb NOT NULL DEFAULT '{}',
    searches_json jsonb NOT NULL DEFAULT '[]',
    final_json jsonb,
 PRIMARY KEY (tenant_id,batch_id),
    FOREIGN KEY (tenant_id,batch_id) REFERENCES workflow_assimilation.batches(tenant_id,batch_id)
);
