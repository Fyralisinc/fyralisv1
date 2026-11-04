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
            'scientific-learning-v12'
        )
    );

COMMENT ON COLUMN semantic_runs.learning_batches.contract_version IS
    'v2 fixed-cohort history or versioned scientific Learning contract';

ALTER TABLE semantic_runs.learning_seeds
    ADD COLUMN state_transition jsonb,
    ADD COLUMN state_transition_digest char(64),
    ADD CONSTRAINT learning_seed_transition_pair CHECK (
        (state_transition IS NULL) = (state_transition_digest IS NULL)
    );

COMMENT ON COLUMN semantic_runs.learning_seeds.state_transition IS
    'Admitted transition frozen before State write and inquiry settlement; replay never recomputes it';
