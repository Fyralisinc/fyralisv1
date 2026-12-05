CREATE TABLE tool_execution.staff_case_activation_reviews (
    tenant_id text NOT NULL,
    principal_id text NOT NULL,
    token text NOT NULL,
    instruction_digest text NOT NULL,
    expires_at timestamptz NOT NULL,
    review jsonb,
    PRIMARY KEY (tenant_id, principal_id, token)
);

ALTER TABLE tool_execution.staff_case_activation_reviews ENABLE ROW LEVEL SECURITY;
ALTER TABLE tool_execution.staff_case_activation_reviews FORCE ROW LEVEL SECURITY;
CREATE POLICY fyralis_tenant_isolation ON tool_execution.staff_case_activation_reviews
    USING (tenant_id = current_setting('fyralis.tenant_id', true)
           AND principal_id = current_setting('fyralis.principal_id', true))
    WITH CHECK (tenant_id = current_setting('fyralis.tenant_id', true)
                AND principal_id = current_setting('fyralis.principal_id', true));
