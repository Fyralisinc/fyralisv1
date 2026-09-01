ALTER TABLE semantic_runs.runs
    ADD COLUMN object_state_context jsonb;

CREATE TABLE semantic_runs.object_local_state_effects (
    tenant_id text NOT NULL,
    semantic_run_id text NOT NULL,
    effect_ordinal integer NOT NULL CHECK (effect_ordinal >= 1),
    effect_id text NOT NULL CHECK (length(effect_id) > 0),
    object_id text NOT NULL,
    access_scope_digest char(64) NOT NULL,
    state_version bigint NOT NULL CHECK (state_version >= 1),
    prior_state_version bigint NOT NULL CHECK (prior_state_version >= 0),
    object_version bigint NOT NULL CHECK (object_version >= 1),
    summary text NOT NULL CHECK (length(btrim(summary)) > 0),
    supporting_evidence_ids text[] NOT NULL CHECK (
        cardinality(supporting_evidence_ids) >= 1
    ),
    prior_effect_digest char(64),
    effect_digest char(64) NOT NULL,
    created_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, semantic_run_id, effect_ordinal),
    UNIQUE (tenant_id, effect_id),
    UNIQUE (tenant_id, object_id, access_scope_digest, state_version),
    FOREIGN KEY (tenant_id, semantic_run_id)
        REFERENCES semantic_runs.runs (tenant_id, semantic_run_id)
        ON DELETE RESTRICT,
    FOREIGN KEY (tenant_id, object_id)
        REFERENCES objects.objects (tenant_id, object_id)
        ON DELETE RESTRICT,
    CHECK ((prior_state_version = 0) = (prior_effect_digest IS NULL)),
    CHECK (state_version = prior_state_version + 1)
);

CREATE INDEX object_local_state_latest_idx
    ON semantic_runs.object_local_state_effects (
        tenant_id,
        access_scope_digest,
        object_id,
        state_version DESC
    );

COMMENT ON TABLE semantic_runs.object_local_state_effects IS
    'Noncanonical full-replacement Object state used to orient later Semantic turns; canonical claims still require Evidence';
COMMENT ON COLUMN semantic_runs.runs.object_state_context IS
    'Frozen trusted Object-state targets and summaries used to reconstruct a Semantic turn';
