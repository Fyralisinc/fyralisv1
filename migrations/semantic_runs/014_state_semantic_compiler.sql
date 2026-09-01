ALTER TABLE semantic_runs.object_local_state_entry_versions
    ADD COLUMN lifecycle text CHECK (
        lifecycle IS NULL OR lifecycle IN ('continuous', 'episodic')
    );

CREATE TABLE semantic_runs.object_local_state_entry_support_edges (
    tenant_id text NOT NULL,
    support_edge_id text NOT NULL CHECK (length(support_edge_id) > 0),
    entry_version_id text NOT NULL,
    evidence_id text NOT NULL,
    semantic_run_id text NOT NULL,
    operation_ordinal integer NOT NULL CHECK (operation_ordinal >= 1),
    support_digest char(64) NOT NULL,
    created_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, support_edge_id),
    UNIQUE (tenant_id, entry_version_id, evidence_id),
    UNIQUE (tenant_id, semantic_run_id, operation_ordinal),
    FOREIGN KEY (tenant_id, entry_version_id)
        REFERENCES semantic_runs.object_local_state_entry_versions (tenant_id, entry_version_id)
        ON DELETE RESTRICT,
    FOREIGN KEY (tenant_id, evidence_id)
        REFERENCES evidence.items (tenant_id, evidence_id)
        ON DELETE RESTRICT
);

CREATE INDEX object_local_state_entry_support_evidence_idx
    ON semantic_runs.object_local_state_entry_support_edges (tenant_id, evidence_id);

COMMENT ON COLUMN semantic_runs.object_local_state_entry_versions.lifecycle IS
    'Immutable entry lineage lifecycle; NULL denotes historical continuous entries';
COMMENT ON TABLE semantic_runs.object_local_state_entry_support_edges IS
    'Optional corroboration attached to one exact active State entry version without creating a new State version';
