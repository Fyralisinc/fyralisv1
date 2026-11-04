-- Capability is optional metadata on existing immutable State versions.
ALTER TABLE semantic_runs.object_local_state_entry_versions
    ADD COLUMN capability jsonb;

ALTER TABLE semantic_runs.object_local_state_entry_versions
    ADD CONSTRAINT object_local_state_capability_shape CHECK (
        capability IS NULL OR (
            formation_mode = 'synthesized'
            AND jsonb_typeof(capability) = 'object'
            AND capability ?& ARRAY['strength', 'confidence']
            AND capability - 'strength' - 'confidence' = '{}'::jsonb
            AND jsonb_typeof(capability->'strength') = 'string'
            AND jsonb_typeof(capability->'confidence') = 'string'
            AND capability->>'strength' IN ('weak', 'moderate', 'strong')
            AND capability->>'confidence' IN ('low', 'medium', 'high')
        )
    );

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
            'scientific-learning-v20'
        )
    );

COMMENT ON COLUMN semantic_runs.learning_batches.contract_version IS
    'v2 fixed-cohort history or versioned scientific Learning contract';
