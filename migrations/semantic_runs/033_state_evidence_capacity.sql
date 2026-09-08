-- Six evolving review cases exceeded the former sixteen-record establishing closure.
-- Preserve every support record and retain one shared bound across wire, admission and storage.
ALTER TABLE semantic_runs.object_local_state_entry_versions
    DROP CONSTRAINT object_local_state_entry_versions_basis_evidence_ids_check,
    ADD CONSTRAINT object_local_state_entry_versions_basis_evidence_ids_check CHECK (
        cardinality(basis_evidence_ids) BETWEEN 1 AND 64
    );

COMMENT ON COLUMN semantic_runs.object_local_state_entry_versions.basis_evidence_ids IS
    'Operation Evidence; an extending revision has a complete establishing closure of at most sixty-four Evidence items';
