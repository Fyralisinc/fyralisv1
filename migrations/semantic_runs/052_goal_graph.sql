-- Versioned declared Goal structure and Route hypotheses. These records do not establish State.
CREATE TABLE semantic_runs.goal_relation_versions (
    tenant_id text NOT NULL,
    relation_id text NOT NULL,
    version integer NOT NULL CHECK (version >= 1),
    parent_goal_id text NOT NULL,
    child_goal_id text NOT NULL,
    relation_type text NOT NULL CHECK (relation_type IN ('required_for', 'contributes_to')),
    status text NOT NULL CHECK (status IN ('active', 'closed')),
    record jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (tenant_id, relation_id, version),
    FOREIGN KEY (tenant_id, parent_goal_id) REFERENCES semantic_runs.goal_entries (tenant_id, goal_id),
    FOREIGN KEY (tenant_id, child_goal_id) REFERENCES semantic_runs.goal_entries (tenant_id, goal_id)
);
CREATE INDEX goal_relation_current_idx ON semantic_runs.goal_relation_versions
    (tenant_id, relation_id, version DESC);
CREATE INDEX goal_relation_parent_idx ON semantic_runs.goal_relation_versions
    (tenant_id, parent_goal_id, relation_id, version DESC);
CREATE INDEX goal_relation_child_idx ON semantic_runs.goal_relation_versions
    (tenant_id, child_goal_id, relation_id, version DESC);

CREATE TABLE semantic_runs.goal_route_versions (
    tenant_id text NOT NULL,
    route_id text NOT NULL,
    version integer NOT NULL CHECK (version >= 1),
    parent_goal_id text NOT NULL,
    status text NOT NULL CHECK (status IN ('active', 'alternative', 'rejected', 'superseded')),
    requirement_goal_ids text[] NOT NULL DEFAULT '{}',
    record jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (tenant_id, route_id, version),
    FOREIGN KEY (tenant_id, parent_goal_id) REFERENCES semantic_runs.goal_entries (tenant_id, goal_id)
);
CREATE INDEX goal_route_current_idx ON semantic_runs.goal_route_versions
    (tenant_id, route_id, version DESC);
CREATE INDEX goal_route_parent_idx ON semantic_runs.goal_route_versions
    (tenant_id, parent_goal_id, route_id, version DESC);

CREATE TABLE semantic_runs.goal_graph_commands (
    tenant_id text NOT NULL,
    principal_id text NOT NULL,
    command_id text NOT NULL,
    entity_kind text NOT NULL CHECK (entity_kind IN ('relation', 'route')),
    entity_id text NOT NULL,
    version integer NOT NULL,
    request_digest text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (tenant_id, principal_id, command_id)
);
COMMENT ON TABLE semantic_runs.goal_relation_versions IS
    'Declared Goal structure with immutable versions; not Evidence or State.';
COMMENT ON TABLE semantic_runs.goal_route_versions IS
    'Versioned achievement hypotheses; their requirements never establish completion.';
