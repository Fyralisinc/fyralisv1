ALTER TABLE semantic_runs.object_local_state_entry_versions
    ADD COLUMN formation_mode text NOT NULL DEFAULT 'observed' CHECK (
        formation_mode IN ('observed', 'synthesized')
    ),
    ADD COLUMN basis_state_entry_version_ids text[] NOT NULL DEFAULT '{}',
    ADD COLUMN learning_receipt_digest char(64),
    ADD CONSTRAINT object_local_state_entry_formation_shape CHECK (
        (
            formation_mode = 'observed'
            AND cardinality(basis_state_entry_version_ids) = 0
            AND learning_receipt_digest IS NULL
        )
        OR
        (
            formation_mode = 'synthesized'
            AND cardinality(basis_state_entry_version_ids) BETWEEN 2 AND 64
            AND learning_receipt_digest IS NOT NULL
        )
    );

CREATE INDEX object_local_state_synthesized_basis_idx
    ON semantic_runs.object_local_state_entry_versions
    USING gin (basis_state_entry_version_ids)
    WHERE formation_mode = 'synthesized';

COMMENT ON COLUMN semantic_runs.object_local_state_entry_versions.formation_mode IS
    'Lifecycle authority for one State-entry lineage: observed normal-loop or synthesized learning-loop';
COMMENT ON COLUMN semantic_runs.object_local_state_entry_versions.basis_state_entry_version_ids IS
    'Exact observed State-entry versions admitted as basis for synthesized meaning';
COMMENT ON COLUMN semantic_runs.object_local_state_entry_versions.learning_receipt_digest IS
    'Digest of the trusted shadow Learning receipt that admitted synthesized meaning';
