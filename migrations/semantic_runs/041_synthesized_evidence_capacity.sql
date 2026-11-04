-- Keep observed support bounded; synthesized support is the exact union of bounded inputs.
ALTER TABLE semantic_runs.object_local_state_entry_versions
    DROP CONSTRAINT object_local_state_entry_versions_basis_evidence_ids_check,
    ADD CONSTRAINT object_local_state_entry_versions_basis_evidence_ids_check CHECK (
        cardinality(basis_evidence_ids) BETWEEN 1 AND
        64 * greatest(1, cardinality(basis_state_entry_version_ids))
    );

COMMENT ON COLUMN semantic_runs.object_local_state_entry_versions.basis_evidence_ids IS
    'Exact establishing Evidence: observed closure at most 64; synthesized union bounded by its observed State inputs, at most 64 times 64';
