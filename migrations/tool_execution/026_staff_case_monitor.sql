ALTER TABLE tool_execution.staff_case_subscriptions
    ADD COLUMN last_checked_at timestamptz,
    ADD COLUMN last_successful_input_at timestamptz,
    ADD COLUMN last_check_succeeded boolean;

CREATE TABLE tool_execution.staff_case_monitor_commands (
    tenant_id text NOT NULL,
    principal_id text NOT NULL,
    subscription_id text NOT NULL,
    revision bigint NOT NULL CHECK (revision > 0),
    command_id text NOT NULL,
    action text NOT NULL CHECK (action IN ('pause', 'resume')),
    occurred_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, principal_id, subscription_id, revision),
    UNIQUE (tenant_id, principal_id, subscription_id, command_id),
    FOREIGN KEY (tenant_id, principal_id, subscription_id) REFERENCES
        tool_execution.staff_case_subscriptions (tenant_id, principal_id, subscription_id)
);

ALTER TABLE tool_execution.staff_case_monitor_commands ENABLE ROW LEVEL SECURITY;
ALTER TABLE tool_execution.staff_case_monitor_commands FORCE ROW LEVEL SECURITY;
CREATE POLICY fyralis_tenant_isolation ON tool_execution.staff_case_monitor_commands
    USING (tenant_id = current_setting('fyralis.tenant_id', true)
       AND principal_id = current_setting('fyralis.principal_id', true))
    WITH CHECK (tenant_id = current_setting('fyralis.tenant_id', true)
            AND principal_id = current_setting('fyralis.principal_id', true));
