CREATE INDEX IF NOT EXISTS assimilation_jobs_evidence_status_idx
    ON workflow_assimilation.jobs (tenant_id, evidence_id, status);

CREATE INDEX IF NOT EXISTS assimilation_batch_members_evidence_idx
    ON workflow_assimilation.batch_members (tenant_id, evidence_id, batch_id);

COMMENT ON INDEX workflow_assimilation.assimilation_jobs_evidence_status_idx IS
    'Supports source-revision admission ordering behind old-head assimilation';

COMMENT ON INDEX workflow_assimilation.assimilation_batch_members_evidence_idx IS
    'Supports source-revision admission lookup of fixed-count assimilation members';
