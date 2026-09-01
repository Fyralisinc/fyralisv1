ALTER TABLE semantic_runs.runs
    DROP CONSTRAINT runs_mode_check,
    ADD CONSTRAINT runs_mode_check CHECK (
        mode IN ('assimilate', 'reconcile', 'question', 'learning')
    );

COMMENT ON COLUMN semantic_runs.runs.mode IS
    'Invocation owner: model-backed assimilate/reconcile/question or provider-free trusted learning';
