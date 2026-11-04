ALTER TABLE semantic_runs.runs
    ADD COLUMN goal_context jsonb,
    ADD COLUMN goal_disposition jsonb;

CREATE SEQUENCE semantic_runs.goal_publication_sequence;

CREATE TABLE semantic_runs.goal_entries (
    tenant_id text NOT NULL,
    goal_id text NOT NULL CHECK (length(goal_id) > 0),
    owner_object_id text NOT NULL,
    current_version bigint NOT NULL CHECK (current_version >= 1),
    PRIMARY KEY (tenant_id, goal_id),
    FOREIGN KEY (tenant_id, owner_object_id)
        REFERENCES objects.objects (tenant_id, object_id) ON DELETE RESTRICT
);

CREATE TABLE semantic_runs.goal_versions (
    tenant_id text NOT NULL,
    goal_id text NOT NULL,
    version bigint NOT NULL CHECK (version >= 1),
    version_id text NOT NULL,
    semantic_run_id text NOT NULL,
    ordinal integer NOT NULL CHECK (ordinal >= 1),
    publication_sequence bigint NOT NULL UNIQUE
        DEFAULT nextval('semantic_runs.goal_publication_sequence'),
    grounded_object_ids text[] NOT NULL CHECK (cardinality(grounded_object_ids) >= 1),
    effect_digest char(64) NOT NULL,
    record jsonb NOT NULL,
    PRIMARY KEY (tenant_id, goal_id, version),
    UNIQUE (tenant_id, version_id),
    UNIQUE (tenant_id, semantic_run_id, ordinal),
    FOREIGN KEY (tenant_id, goal_id)
        REFERENCES semantic_runs.goal_entries (tenant_id, goal_id) ON DELETE RESTRICT,
    FOREIGN KEY (tenant_id, semantic_run_id)
        REFERENCES semantic_runs.runs (tenant_id, semantic_run_id) ON DELETE RESTRICT
);

ALTER TABLE semantic_runs.goal_entries ADD CONSTRAINT goal_current_version_fk
    FOREIGN KEY (tenant_id, goal_id, current_version)
    REFERENCES semantic_runs.goal_versions (tenant_id, goal_id, version)
    DEFERRABLE INITIALLY DEFERRED;

CREATE INDEX goal_owner_idx ON semantic_runs.goal_entries (tenant_id, owner_object_id);
CREATE INDEX goal_grounding_idx ON semantic_runs.goal_versions USING gin (grounded_object_ids);
CREATE INDEX goal_publication_idx
    ON semantic_runs.goal_versions (tenant_id, publication_sequence);

COMMENT ON TABLE semantic_runs.goal_versions IS
    'Immutable derived intent with complete Evidence support; never independent Evidence or action authority';
