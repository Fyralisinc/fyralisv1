-- Pending obligations survive the discovery cursor and a four-question execution bound.
CREATE TABLE semantic_runs.learning_pending_work (
    tenant_id text NOT NULL,
    learning_scope text NOT NULL,
    access_scope_digest text NOT NULL,
    work_key text NOT NULL,
    work_kind text NOT NULL CHECK (work_kind IN ('maintenance','subject')),
    source_entry_version_ids text[] NOT NULL,
    first_sequence bigint NOT NULL,
    through_sequence bigint NOT NULL,
    target_entry_id text,
    subject_object_id text,
    claimed_by_run text,
    claimed_source_ids text[] NOT NULL DEFAULT '{}',
    seed_id text,
    PRIMARY KEY (tenant_id,learning_scope,access_scope_digest,work_key),
    CHECK ((work_kind='maintenance') = (target_entry_id IS NOT NULL)),
    CHECK ((work_kind='subject') = (subject_object_id IS NOT NULL))
);
CREATE INDEX learning_pending_work_claim ON semantic_runs.learning_pending_work
    (tenant_id,learning_scope,access_scope_digest,claimed_by_run,first_sequence);

ALTER TABLE semantic_runs.learning_batches
    DROP CONSTRAINT learning_batches_contract_version_check;

ALTER TABLE semantic_runs.learning_batches
    ADD CONSTRAINT learning_batches_contract_version_check
    CHECK (
        contract_version IN (
            'learning-runtime-v2',
            'scientific-learning-v3',
            'scientific-learning-v4',
            'scientific-learning-v5',
            'scientific-learning-v6',
            'scientific-learning-v7',
            'scientific-learning-v8',
            'scientific-learning-v9',
            'scientific-learning-v10',
            'scientific-learning-v11',
            'scientific-learning-v12',
            'scientific-learning-v13',
            'scientific-learning-v14',
            'scientific-learning-v15',
            'scientific-learning-v16',
            'scientific-learning-v17',
            'scientific-learning-v18',
            'scientific-learning-v19'
        )
    );

COMMENT ON COLUMN semantic_runs.learning_batches.contract_version IS
    'v2 fixed-cohort history or versioned scientific Learning contract';
