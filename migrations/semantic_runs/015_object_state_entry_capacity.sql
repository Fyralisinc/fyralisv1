ALTER TABLE semantic_runs.object_local_state_entry_versions
    DROP CONSTRAINT object_local_state_entry_versions_statement_check,
    DROP CONSTRAINT object_local_state_entry_versions_basis_evidence_ids_check,
    ADD CONSTRAINT object_local_state_entry_versions_statement_check CHECK (
        statement IS NULL OR (
            length(btrim(statement)) > 0 AND char_length(statement) <= 1980
        )
    ),
    ADD CONSTRAINT object_local_state_entry_versions_basis_evidence_ids_check CHECK (
        cardinality(basis_evidence_ids) BETWEEN 1 AND 16
    );

COMMENT ON COLUMN semantic_runs.object_local_state_entry_versions.statement IS
    'Compact current belief bounded to 1,980 characters; complete active Object State is bounded in trusted code';
COMMENT ON COLUMN semantic_runs.object_local_state_entry_versions.basis_evidence_ids IS
    'Operation Evidence; an extending revision has a complete establishing closure of at most sixteen Evidence items';
