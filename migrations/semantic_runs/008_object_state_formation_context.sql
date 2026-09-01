ALTER TABLE semantic_runs.object_local_state_effects
    ADD COLUMN formation_context jsonb,
    ADD COLUMN formation_context_digest char(64),
    ADD CONSTRAINT object_local_state_formation_context_pair CHECK (
        (formation_context IS NULL) = (formation_context_digest IS NULL)
    ),
    ADD CONSTRAINT object_local_state_formation_context_object CHECK (
        formation_context IS NULL OR jsonb_typeof(formation_context) = 'object'
    );

CREATE INDEX object_local_state_supporting_evidence_idx
    ON semantic_runs.object_local_state_effects
    USING gin (supporting_evidence_ids);

CREATE INDEX object_local_state_formation_evidence_idx
    ON semantic_runs.object_local_state_effects
    USING gin ((formation_context -> 'model_evidence_ids'));

COMMENT ON COLUMN semantic_runs.object_local_state_effects.formation_context IS
    'Role-separated, model-visible inputs used to form this noncanonical Object state version';
COMMENT ON COLUMN semantic_runs.object_local_state_effects.formation_context_digest IS
    'Digest of the exact formation_context payload; historical pre-lineage rows remain null';
