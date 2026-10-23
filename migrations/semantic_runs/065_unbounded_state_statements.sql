ALTER TABLE semantic_runs.object_local_state_entry_versions
    DROP CONSTRAINT object_local_state_entry_versions_statement_check,
    ADD CONSTRAINT object_local_state_entry_versions_statement_check CHECK (
        statement IS NULL OR length(btrim(statement)) > 0
    );

COMMENT ON COLUMN semantic_runs.object_local_state_entry_versions.statement IS
    'Complete current belief with no per-statement character cap; nonempty when present';
