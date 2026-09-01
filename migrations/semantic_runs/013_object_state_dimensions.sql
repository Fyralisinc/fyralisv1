ALTER TABLE semantic_runs.object_local_state_entry_versions
    ADD COLUMN dimension text CHECK (
        dimension IS NULL OR (
            length(btrim(dimension)) > 0 AND char_length(dimension) <= 200
        )
    ),
    ADD COLUMN support_mode text NOT NULL DEFAULT 'replace' CHECK (
        support_mode IN ('replace', 'extend')
    ),
    ADD CONSTRAINT object_local_state_entry_support_mode_shape CHECK (
        operation = 'revise' OR support_mode = 'replace'
    );

COMMENT ON COLUMN semantic_runs.object_local_state_entry_versions.dimension IS
    'Immutable natural-language description of the Object-local question answered by this entry lineage';
COMMENT ON COLUMN semantic_runs.object_local_state_entry_versions.support_mode IS
    'Whether a revision replaces predecessor support or extends its fused current belief';
