-- Interpretive participants are separate from exact source-bound Object grounding.
ALTER TABLE semantic_runs.goal_versions
    ADD COLUMN contextual_object_ids text[] NOT NULL DEFAULT '{}';
CREATE INDEX goal_contextual_objects_idx
    ON semantic_runs.goal_versions USING gin (contextual_object_ids);

ALTER TABLE semantic_runs.object_local_state_entry_versions
    ADD COLUMN contextual_object_ids text[] NOT NULL DEFAULT '{}';
CREATE INDEX state_entry_contextual_objects_idx
    ON semantic_runs.object_local_state_entry_versions USING gin (contextual_object_ids);

COMMENT ON COLUMN semantic_runs.goal_versions.contextual_object_ids IS
    'Visible interpretive participants; not source-occurrence identity bindings or authority';
COMMENT ON COLUMN semantic_runs.object_local_state_entry_versions.contextual_object_ids IS
    'Visible interpretive participants; not source-occurrence identity bindings or authority';
