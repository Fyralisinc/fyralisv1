-- Explicit, Evidence-grounded human authority for Goal-scoped product actions.
CREATE TABLE semantic_runs.authority_binding_versions (
    tenant_id text NOT NULL,
    binding_id text NOT NULL,
    version integer NOT NULL CHECK (version >= 1),
    subject_object_id text NOT NULL,
    authority_scope text NOT NULL CHECK (
        authority_scope IN ('goal_route_edit', 'decision', 'approval', 'delegation')
    ),
    status text NOT NULL CHECK (status IN ('active', 'revoked')),
    target_goal_ids text[] NOT NULL,
    basis_evidence_ids text[] NOT NULL,
    record jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (tenant_id, binding_id, version),
    FOREIGN KEY (tenant_id, subject_object_id) REFERENCES objects.objects (tenant_id, object_id)
);
CREATE INDEX authority_binding_current_idx ON semantic_runs.authority_binding_versions
    (tenant_id, binding_id, version DESC);
CREATE INDEX authority_binding_target_idx ON semantic_runs.authority_binding_versions
    (tenant_id, target_goal_ids);

CREATE TABLE semantic_runs.authority_binding_commands (
    tenant_id text NOT NULL,
    principal_id text NOT NULL,
    command_id text NOT NULL,
    binding_id text NOT NULL,
    version integer NOT NULL,
    request_digest text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (tenant_id, principal_id, command_id)
);
COMMENT ON TABLE semantic_runs.authority_binding_versions IS
    'Versioned explicit authority grounded in visible Evidence; not inferred from titles.';
