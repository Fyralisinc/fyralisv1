-- Immutable product decision history. A Decision does not itself mutate State or Goal structure.
CREATE TABLE semantic_runs.decision_versions (
    tenant_id text NOT NULL,
    decision_id text NOT NULL,
    version integer NOT NULL CHECK (version >= 1),
    authority_binding_id text NOT NULL,
    decision_status text NOT NULL CHECK (decision_status IN ('open', 'committed', 'obsolete')),
    related_goal_ids text[] NOT NULL,
    record jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (tenant_id, decision_id, version)
);
CREATE INDEX decision_current_idx ON semantic_runs.decision_versions
    (tenant_id, decision_id, version DESC);
CREATE INDEX decision_open_goal_idx ON semantic_runs.decision_versions
    (tenant_id, decision_status, decision_id, version DESC);

CREATE TABLE semantic_runs.decision_commands (
    tenant_id text NOT NULL,
    principal_id text NOT NULL,
    command_id text NOT NULL,
    decision_id text NOT NULL,
    version integer NOT NULL,
    request_digest text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (tenant_id, principal_id, command_id)
);
COMMENT ON TABLE semantic_runs.decision_versions IS
    'Versioned explicit human decision requests; no State or Goal mutation is implied.';
