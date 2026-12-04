ALTER TABLE tool_execution.analytics_preference_events
    DROP CONSTRAINT analytics_preference_events_domain_check,
    ADD CONSTRAINT analytics_preference_events_domain_check
        CHECK (domain IN (
            'procurement', 'inventory', 'receivables', 'sales', 'profitability', 'cash_forecast',
            'expense_audit', 'working_capital', 'freight_audit'
        ));

CREATE TABLE tool_execution.management_brief_revisions (
    tenant_id text NOT NULL,
    principal_id text NOT NULL,
    review_id text NOT NULL,
    request_digest text NOT NULL CHECK (request_digest ~ '^[a-f0-9]{64}$'),
    based_on bigint NOT NULL CHECK (based_on >= 0),
    policy jsonb NOT NULL CHECK (jsonb_typeof(policy) = 'object'),
    published_revision bigint CHECK (published_revision = based_on + 1),
    PRIMARY KEY (tenant_id, principal_id, review_id),
    UNIQUE (tenant_id, principal_id, published_revision)
);

ALTER TABLE tool_execution.management_brief_revisions ENABLE ROW LEVEL SECURITY;
ALTER TABLE tool_execution.management_brief_revisions FORCE ROW LEVEL SECURITY;
CREATE POLICY fyralis_tenant_isolation ON tool_execution.management_brief_revisions
    USING (
        tenant_id = NULLIF(current_setting('fyralis.tenant_id', true), '')
        AND principal_id = NULLIF(current_setting('fyralis.principal_id', true), '')
    )
    WITH CHECK (
        tenant_id = NULLIF(current_setting('fyralis.tenant_id', true), '')
        AND principal_id = NULLIF(current_setting('fyralis.principal_id', true), '')
    );
