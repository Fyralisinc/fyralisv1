-- Explicit policy-issued timestamps only. No scheduler, subscriptions or account activation.
CREATE TABLE tool_execution.external_followups (
    tenant_id text NOT NULL,
    principal_id text NOT NULL,
    expectation_id text NOT NULL,
    ordinal smallint NOT NULL CHECK (ordinal BETWEEN 1 AND 6),
    due_at timestamptz NOT NULL,
    status text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','woken','skipped')),
    reason text,
    work_version bigint,
    settled_at timestamptz,
    PRIMARY KEY (tenant_id, principal_id, expectation_id, ordinal),
    FOREIGN KEY (tenant_id, principal_id, expectation_id)
      REFERENCES tool_execution.external_expectations(tenant_id, principal_id, expectation_id)
);
CREATE INDEX external_followup_due ON tool_execution.external_followups
    (tenant_id, principal_id, due_at, expectation_id, ordinal) WHERE status='pending';
