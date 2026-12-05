-- The staff-facing receipt carries only the explicitly delegated information.
CREATE TABLE tool_execution.record_follow_ups (
    tenant_id text NOT NULL,
    follow_up_id text NOT NULL,
    requested_by text NOT NULL,
    owner_id text NOT NULL CHECK (owner_id <> requested_by),
    workflow text NOT NULL,
    record_label text NOT NULL,
    due_date date NOT NULL,
    instruction text,
    requested_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, follow_up_id),
    UNIQUE (tenant_id, follow_up_id, requested_by),
    UNIQUE (tenant_id, follow_up_id, owner_id)
);
CREATE INDEX record_follow_up_inbox ON tool_execution.record_follow_ups (tenant_id, owner_id, due_date);
CREATE INDEX record_follow_up_issued ON tool_execution.record_follow_ups (tenant_id, requested_by, requested_at);

-- Only the initial command holds the issuer's source snapshot. Subsequent command
-- IDs bind retries to the original record without superseding its accepted basis.
CREATE TABLE tool_execution.record_follow_up_commands (
    tenant_id text NOT NULL,
    requested_by text NOT NULL,
    command_id text NOT NULL,
    follow_up_id text NOT NULL,
    basis jsonb,
    PRIMARY KEY (tenant_id, requested_by, command_id),
    FOREIGN KEY (tenant_id, follow_up_id, requested_by)
        REFERENCES tool_execution.record_follow_ups (tenant_id, follow_up_id, requested_by)
);
CREATE UNIQUE INDEX record_follow_up_basis ON tool_execution.record_follow_up_commands
    (tenant_id, follow_up_id) WHERE basis IS NOT NULL;

CREATE TABLE tool_execution.record_follow_up_acceptances (
    tenant_id text NOT NULL,
    follow_up_id text NOT NULL,
    accepted_by text NOT NULL,
    accepted_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, follow_up_id),
    FOREIGN KEY (tenant_id, follow_up_id, accepted_by)
        REFERENCES tool_execution.record_follow_ups (tenant_id, follow_up_id, owner_id)
);

-- The security component recognizes this policy name during a fresh installation.
ALTER TABLE tool_execution.record_follow_ups ENABLE ROW LEVEL SECURITY;
ALTER TABLE tool_execution.record_follow_ups FORCE ROW LEVEL SECURITY;
CREATE POLICY fyralis_tenant_isolation ON tool_execution.record_follow_ups FOR SELECT USING (
    tenant_id = current_setting('fyralis.tenant_id', true)
    AND current_setting('fyralis.principal_id', true) IN (requested_by, owner_id)
);
CREATE POLICY follow_up_issue ON tool_execution.record_follow_ups FOR INSERT WITH CHECK (
    tenant_id = current_setting('fyralis.tenant_id', true)
    AND requested_by = current_setting('fyralis.principal_id', true)
);

ALTER TABLE tool_execution.record_follow_up_commands ENABLE ROW LEVEL SECURITY;
ALTER TABLE tool_execution.record_follow_up_commands FORCE ROW LEVEL SECURITY;
CREATE POLICY fyralis_tenant_isolation ON tool_execution.record_follow_up_commands FOR SELECT USING (
    tenant_id = current_setting('fyralis.tenant_id', true)
    AND requested_by = current_setting('fyralis.principal_id', true)
);
CREATE POLICY follow_up_command_issue ON tool_execution.record_follow_up_commands FOR INSERT WITH CHECK (
    tenant_id = current_setting('fyralis.tenant_id', true)
    AND requested_by = current_setting('fyralis.principal_id', true)
);

ALTER TABLE tool_execution.record_follow_up_acceptances ENABLE ROW LEVEL SECURITY;
ALTER TABLE tool_execution.record_follow_up_acceptances FORCE ROW LEVEL SECURITY;
CREATE POLICY fyralis_tenant_isolation ON tool_execution.record_follow_up_acceptances FOR SELECT USING (
    EXISTS (SELECT 1 FROM tool_execution.record_follow_ups r
            WHERE r.tenant_id = record_follow_up_acceptances.tenant_id
              AND r.follow_up_id = record_follow_up_acceptances.follow_up_id)
);
CREATE POLICY follow_up_accept ON tool_execution.record_follow_up_acceptances FOR INSERT WITH CHECK (
    tenant_id = current_setting('fyralis.tenant_id', true)
    AND accepted_by = current_setting('fyralis.principal_id', true)
);
