-- Accepted, bounded transfers of an explicitly delegable authority binding.
CREATE TABLE semantic_runs.delegation_versions (
    tenant_id text NOT NULL,
    delegation_id text NOT NULL,
    version integer NOT NULL CHECK (version >= 1),
    parent_binding_id text NOT NULL,
    delegator_object_id text NOT NULL,
    delegate_object_id text NOT NULL,
    delegation_status text NOT NULL CHECK (
        delegation_status IN ('proposed', 'accepted', 'revoked')
    ),
    target_goal_ids text[] NOT NULL,
    record jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (tenant_id, delegation_id, version),
    FOREIGN KEY (tenant_id, delegator_object_id) REFERENCES objects.objects (tenant_id, object_id),
    FOREIGN KEY (tenant_id, delegate_object_id) REFERENCES objects.objects (tenant_id, object_id)
);
CREATE INDEX delegation_current_idx ON semantic_runs.delegation_versions
    (tenant_id, delegation_id, version DESC);
CREATE INDEX delegation_parent_idx ON semantic_runs.delegation_versions
    (tenant_id, parent_binding_id, delegation_id, version DESC);
CREATE INDEX delegation_delegate_idx ON semantic_runs.delegation_versions
    (tenant_id, delegate_object_id, delegation_id, version DESC);

CREATE TABLE semantic_runs.delegation_commands (
    tenant_id text NOT NULL,
    principal_id text NOT NULL,
    command_id text NOT NULL,
    delegation_id text NOT NULL,
    version integer NOT NULL,
    request_digest text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (tenant_id, principal_id, command_id)
);
COMMENT ON TABLE semantic_runs.delegation_versions IS
    'Accepted authority transfers bounded by the current parent binding; no recursive delegation.';
