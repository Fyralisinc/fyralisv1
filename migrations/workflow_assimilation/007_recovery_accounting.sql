-- Preserve interrupted attempts before continuing their frozen semantic session.
CREATE TABLE workflow_assimilation.batch_interruptions (
    interruption_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    tenant_id text NOT NULL,
    batch_id text NOT NULL,
    attempt_number integer NOT NULL,
    attempt_record jsonb NOT NULL,
    continued_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    FOREIGN KEY (tenant_id, batch_id, attempt_number)
        REFERENCES workflow_assimilation.batch_attempts (tenant_id, batch_id, attempt_number)
);

-- A reservation is charged before transport starts. An interrupted/unknown call
-- remains charged; changing the output receipt path cannot reset the allowance.
CREATE TABLE workflow_assimilation.company_call_budgets (
    tenant_id text NOT NULL,
    preflight_digest text NOT NULL,
    call_limit integer NOT NULL CHECK (call_limit > 0),
    reserved_calls integer NOT NULL DEFAULT 0 CHECK (reserved_calls >= 0),
    PRIMARY KEY (tenant_id, preflight_digest),
    CHECK (reserved_calls <= call_limit)
);
