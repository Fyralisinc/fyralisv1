-- Preserve historical receipts while admitting the new Learning contract.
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
            'scientific-learning-v19',
            'scientific-learning-v20',
            'scientific-learning-v21',
            'scientific-learning-v22',
            'scientific-learning-v23',
            'scientific-learning-v24',
            'scientific-learning-v25',
            'scientific-learning-v26',
            'scientific-learning-v27',
            'scientific-learning-v28',
            'scientific-learning-v29',
            'scientific-learning-v30',
            'scientific-learning-v31'
        )
    );

COMMENT ON COLUMN semantic_runs.learning_batches.contract_version IS
    'v2 fixed-cohort history or versioned scientific Learning contract';

ALTER TABLE semantic_runs.investigations
    DROP CONSTRAINT semantic_investigations_v2_complete;
ALTER TABLE semantic_runs.investigations
    ADD CONSTRAINT semantic_investigations_v2_complete CHECK (
        frontier_contract_version = 1 OR (
            length(btrim(materiality)) >= 1
            AND length(btrim(resolution_need)) BETWEEN 1 AND 2000
            AND cardinality(focus_object_ids) >= 1
        )
    );

ALTER TABLE semantic_runs.investigations
    DROP CONSTRAINT semantic_investigations_working_state_complete;
ALTER TABLE semantic_runs.investigations
    ADD CONSTRAINT semantic_investigations_working_state_complete CHECK (
        (working_state IS NULL AND next_needed IS NULL) OR (
            length(btrim(working_state)) >= 1
            AND length(btrim(next_needed)) BETWEEN 1 AND 2000
        )
    );
