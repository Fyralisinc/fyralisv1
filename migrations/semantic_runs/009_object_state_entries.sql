ALTER TABLE semantic_runs.object_local_state_effects
    DROP CONSTRAINT object_local_state_effects_summary_check,
    ALTER COLUMN summary DROP NOT NULL,
    ADD COLUMN state_contract_version integer NOT NULL DEFAULT 1 CHECK (
        state_contract_version IN (1, 2)
    ),
    ADD COLUMN active_entry_version_ids text[],
    ADD COLUMN active_entry_set_digest char(64),
    ADD CONSTRAINT object_local_state_contract_shape CHECK (
        (
            state_contract_version = 1
            AND summary IS NOT NULL
            AND length(btrim(summary)) > 0
            AND active_entry_version_ids IS NULL
            AND active_entry_set_digest IS NULL
        )
        OR
        (
            state_contract_version = 2
            AND summary IS NULL
            AND active_entry_version_ids IS NOT NULL
            AND active_entry_set_digest IS NOT NULL
        )
    );

CREATE TABLE semantic_runs.object_local_state_entry_versions (
    tenant_id text NOT NULL,
    entry_id text NOT NULL CHECK (length(entry_id) > 0),
    entry_version bigint NOT NULL CHECK (entry_version >= 1),
    entry_version_id text NOT NULL CHECK (length(entry_version_id) > 0),
    object_id text NOT NULL,
    access_scope_digest char(64) NOT NULL,
    operation_ordinal integer NOT NULL CHECK (operation_ordinal >= 1),
    operation text NOT NULL CHECK (operation IN ('add', 'revise', 'close')),
    statement text CHECK (
        statement IS NULL OR (
            length(btrim(statement)) > 0 AND char_length(statement) <= 1000
        )
    ),
    basis_evidence_ids text[] NOT NULL CHECK (
        cardinality(basis_evidence_ids) BETWEEN 1 AND 8
    ),
    grounded_object_ids text[] NOT NULL DEFAULT '{}',
    predecessor_version_id text,
    close_disposition text CHECK (
        close_disposition IN ('resolved', 'retracted', 'no_longer_current')
    ),
    close_reason text CHECK (
        close_reason IS NULL OR (
            length(btrim(close_reason)) > 0 AND char_length(close_reason) <= 1000
        )
    ),
    formation_effect_id text NOT NULL,
    entry_version_digest char(64) NOT NULL,
    created_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, entry_version_id),
    UNIQUE (tenant_id, object_id, access_scope_digest, entry_id, entry_version),
    UNIQUE (tenant_id, formation_effect_id, operation_ordinal),
    FOREIGN KEY (tenant_id, object_id)
        REFERENCES objects.objects (tenant_id, object_id)
        ON DELETE RESTRICT,
    FOREIGN KEY (tenant_id, formation_effect_id)
        REFERENCES semantic_runs.object_local_state_effects (tenant_id, effect_id)
        ON DELETE RESTRICT,
    FOREIGN KEY (tenant_id, predecessor_version_id)
        REFERENCES semantic_runs.object_local_state_entry_versions (tenant_id, entry_version_id)
        ON DELETE RESTRICT,
    CHECK (
        (
            operation = 'add'
            AND entry_version = 1
            AND statement IS NOT NULL
            AND predecessor_version_id IS NULL
            AND close_disposition IS NULL
            AND close_reason IS NULL
        )
        OR
        (
            operation = 'revise'
            AND entry_version >= 2
            AND statement IS NOT NULL
            AND predecessor_version_id IS NOT NULL
            AND close_disposition IS NULL
            AND close_reason IS NULL
        )
        OR
        (
            operation = 'close'
            AND entry_version >= 2
            AND statement IS NULL
            AND predecessor_version_id IS NOT NULL
            AND close_disposition IS NOT NULL
            AND close_reason IS NOT NULL
        )
    )
);

CREATE INDEX object_local_state_entry_lineage_idx
    ON semantic_runs.object_local_state_entry_versions (
        tenant_id,
        access_scope_digest,
        object_id,
        entry_id,
        entry_version DESC
    );

CREATE INDEX object_local_state_entry_basis_evidence_idx
    ON semantic_runs.object_local_state_entry_versions
    USING gin (basis_evidence_ids);

COMMENT ON TABLE semantic_runs.object_local_state_entry_versions IS
    'Append-only independently evidenced Object-local State entry revisions and closures';
COMMENT ON COLUMN semantic_runs.object_local_state_effects.active_entry_version_ids IS
    'Complete ordered membership of the active State-entry versions after this effect';
