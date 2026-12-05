-- An owner's progress report belongs to the accepted handoff, not to the source record.
CREATE TABLE tool_execution.record_follow_up_updates (
    tenant_id text NOT NULL,
    follow_up_id text NOT NULL,
    author_id text NOT NULL,
    command_id text NOT NULL,
    update_id text NOT NULL,
    text text NOT NULL CHECK (length(text) BETWEEN 1 AND 1000 AND text ~ '[^[:space:]]'),
    posted_at timestamptz NOT NULL,
    ordinal bigint GENERATED ALWAYS AS IDENTITY,
    PRIMARY KEY (tenant_id, author_id, command_id),
    FOREIGN KEY (tenant_id, follow_up_id)
        REFERENCES tool_execution.record_follow_up_acceptances (tenant_id, follow_up_id),
    FOREIGN KEY (tenant_id, follow_up_id, author_id)
        REFERENCES tool_execution.record_follow_ups (tenant_id, follow_up_id, owner_id)
);
CREATE INDEX record_follow_up_update_timeline ON tool_execution.record_follow_up_updates
    (tenant_id, follow_up_id, ordinal DESC) INCLUDE (update_id, posted_at);

ALTER TABLE tool_execution.record_follow_up_updates ENABLE ROW LEVEL SECURITY;
ALTER TABLE tool_execution.record_follow_up_updates FORCE ROW LEVEL SECURITY;
CREATE POLICY fyralis_tenant_isolation ON tool_execution.record_follow_up_updates FOR SELECT USING (
    EXISTS (SELECT 1 FROM tool_execution.record_follow_ups r
            WHERE r.tenant_id = record_follow_up_updates.tenant_id
              AND r.follow_up_id = record_follow_up_updates.follow_up_id)
);
CREATE POLICY follow_up_update_write ON tool_execution.record_follow_up_updates FOR INSERT WITH CHECK (
    tenant_id = current_setting('fyralis.tenant_id', true)
    AND author_id = current_setting('fyralis.principal_id', true)
);
