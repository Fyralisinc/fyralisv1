CREATE TABLE tool_execution.staff_case_subscriptions (
    tenant_id text NOT NULL,
    principal_id text NOT NULL,
    subscription_id text NOT NULL,
    specification jsonb NOT NULL,
    method jsonb NOT NULL,
    ends_at timestamptz NOT NULL,
    paused boolean NOT NULL DEFAULT false,
    PRIMARY KEY (tenant_id, principal_id, subscription_id)
);
CREATE TABLE tool_execution.staff_cases (
    tenant_id text NOT NULL,
    principal_id text NOT NULL,
    subscription_id text NOT NULL,
    case_id text NOT NULL,
    state jsonb NOT NULL,
    PRIMARY KEY (tenant_id, principal_id, subscription_id, case_id),
    FOREIGN KEY (tenant_id, principal_id, subscription_id) REFERENCES
        tool_execution.staff_case_subscriptions (tenant_id, principal_id, subscription_id)
);

ALTER TABLE tool_execution.staff_case_subscriptions ENABLE ROW LEVEL SECURITY;
ALTER TABLE tool_execution.staff_case_subscriptions FORCE ROW LEVEL SECURITY;
ALTER TABLE tool_execution.staff_cases ENABLE ROW LEVEL SECURITY;
ALTER TABLE tool_execution.staff_cases FORCE ROW LEVEL SECURITY;
CREATE POLICY fyralis_tenant_isolation ON tool_execution.staff_case_subscriptions
    USING (tenant_id = current_setting('fyralis.tenant_id', true)
       AND principal_id = current_setting('fyralis.principal_id', true))
    WITH CHECK (tenant_id = current_setting('fyralis.tenant_id', true)
            AND principal_id = current_setting('fyralis.principal_id', true));
CREATE POLICY fyralis_tenant_isolation ON tool_execution.staff_cases
    USING (tenant_id = current_setting('fyralis.tenant_id', true)
       AND principal_id = current_setting('fyralis.principal_id', true))
    WITH CHECK (tenant_id = current_setting('fyralis.tenant_id', true)
            AND principal_id = current_setting('fyralis.principal_id', true));
