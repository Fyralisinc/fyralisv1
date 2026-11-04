-- Versioned hypothetical Route change sets. Drafts never mutate current Goal structure.
CREATE TABLE semantic_runs.scenario_versions (
    tenant_id text NOT NULL,
    scenario_id text NOT NULL,
    version integer NOT NULL CHECK (version >= 1),
    creator_object_id text NOT NULL,
    scenario_status text NOT NULL CHECK (scenario_status IN ('draft', 'accepted', 'rejected')),
    target_goal_ids text[] NOT NULL,
    record jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (tenant_id, scenario_id, version),
    FOREIGN KEY (tenant_id, creator_object_id) REFERENCES objects.objects (tenant_id, object_id)
);
CREATE INDEX scenario_current_idx ON semantic_runs.scenario_versions
    (tenant_id, scenario_id, version DESC);
CREATE INDEX scenario_creator_idx ON semantic_runs.scenario_versions
    (tenant_id, creator_object_id, scenario_id, version DESC);

CREATE TABLE semantic_runs.scenario_commands (
    tenant_id text NOT NULL,
    principal_id text NOT NULL,
    command_id text NOT NULL,
    scenario_id text NOT NULL,
    version integer NOT NULL,
    request_digest text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (tenant_id, principal_id, command_id)
);

ALTER TABLE semantic_runs.goal_route_versions
    ADD COLUMN accepted_scenario_id text;
COMMENT ON TABLE semantic_runs.scenario_versions IS
    'Hypothetical Route changes isolated from current Goal structure until atomic acceptance.';
