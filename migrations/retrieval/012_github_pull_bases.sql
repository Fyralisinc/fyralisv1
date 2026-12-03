-- Exact PR bases share the native custody/queue, never repository-current promotion.
ALTER TABLE retrieval.code_index_jobs DROP CONSTRAINT code_index_jobs_branch_role_check;
ALTER TABLE retrieval.code_index_jobs ADD CONSTRAINT code_index_jobs_branch_role_check
    CHECK (branch_role IN ('default','pull_request_head_overlay','pull_request_base'));
ALTER TABLE retrieval.github_code_acquisitions
    ADD COLUMN pull_base boolean NOT NULL DEFAULT false,
    ADD CONSTRAINT github_code_pull_base_requires_pull CHECK (NOT pull_base OR pull_number > 0);
DROP INDEX retrieval.github_code_acquisition_active_idx;
CREATE UNIQUE INDEX github_code_acquisition_active_idx
    ON retrieval.github_code_acquisitions
    (tenant_id,source_instance_id,connector_installation_id,installation_generation,
     repository_id,pull_number,pull_base)
    WHERE status IN ('acquiring','captured');
COMMENT ON COLUMN retrieval.github_code_acquisitions.pull_base IS
    'Full exact base side of this PR relationship; never the repository current head';
CREATE INDEX github_code_immutable_object_reuse_idx
    ON retrieval.github_code_requests (tenant_id,path,kind,completed_at DESC)
    WHERE completed_at IS NOT NULL AND kind IN ('tree','blob');
