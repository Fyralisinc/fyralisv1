-- One named reader gets the status of an addressed Collections follow-up.
-- The request, source basis and employee reports retain their own policies.
CREATE TABLE tool_execution.record_follow_up_shares (
    tenant_id text NOT NULL,
    follow_up_id text NOT NULL,
    requested_by text NOT NULL,
    reviewer_id text NOT NULL CHECK (reviewer_id <> requested_by AND reviewer_id <> owner_id),
    owner_id text NOT NULL,
    record_label text NOT NULL,
    due_date date NOT NULL,
    requested_at timestamptz NOT NULL,
    source jsonb,
    bank_source jsonb,
    PRIMARY KEY (tenant_id, follow_up_id),
    FOREIGN KEY (tenant_id, follow_up_id, requested_by)
        REFERENCES tool_execution.record_follow_ups (tenant_id, follow_up_id, requested_by),
    FOREIGN KEY (tenant_id, follow_up_id, owner_id)
        REFERENCES tool_execution.record_follow_ups (tenant_id, follow_up_id, owner_id)
);
CREATE INDEX record_follow_up_shared_with
    ON tool_execution.record_follow_up_shares (tenant_id, reviewer_id, requested_at DESC);

ALTER TABLE tool_execution.record_follow_up_shares ENABLE ROW LEVEL SECURITY;
ALTER TABLE tool_execution.record_follow_up_shares FORCE ROW LEVEL SECURITY;
CREATE POLICY fyralis_tenant_isolation ON tool_execution.record_follow_up_shares FOR SELECT USING (
    tenant_id = current_setting('fyralis.tenant_id', true)
    AND current_setting('fyralis.principal_id', true) IN (requested_by, reviewer_id)
);
CREATE POLICY follow_up_share_issue ON tool_execution.record_follow_up_shares FOR INSERT WITH CHECK (
    tenant_id = current_setting('fyralis.tenant_id', true)
    AND requested_by = current_setting('fyralis.principal_id', true)
    AND EXISTS (
        SELECT 1 FROM tool_execution.record_follow_ups r
        WHERE (r.tenant_id, r.follow_up_id, r.requested_by, r.owner_id)
            = (record_follow_up_shares.tenant_id, record_follow_up_shares.follow_up_id,
               record_follow_up_shares.requested_by, record_follow_up_shares.owner_id)
          AND r.workflow = 'collections'
          AND (r.record_label, r.due_date, r.requested_at)
            = (record_follow_up_shares.record_label, record_follow_up_shares.due_date,
               record_follow_up_shares.requested_at)
    )
);
CREATE POLICY follow_up_share_revoke ON tool_execution.record_follow_up_shares FOR DELETE USING (
    tenant_id = current_setting('fyralis.tenant_id', true)
    AND requested_by = current_setting('fyralis.principal_id', true)
);

-- Read acceptance directly so concurrent acceptance, sharing and revocation need no
-- duplicated status updates. Acceptance contains neither the instruction nor report text.
CREATE POLICY follow_up_shared_acceptance ON tool_execution.record_follow_up_acceptances
FOR SELECT USING (
    EXISTS (
        SELECT 1 FROM tool_execution.record_follow_up_shares s
        WHERE (s.tenant_id, s.follow_up_id)
            = (record_follow_up_acceptances.tenant_id, record_follow_up_acceptances.follow_up_id)
          AND s.tenant_id = current_setting('fyralis.tenant_id', true)
          AND s.reviewer_id = current_setting('fyralis.principal_id', true)
    )
);
