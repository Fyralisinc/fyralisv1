CREATE TABLE tool_execution.analytics_preference_events (
    tenant_id text NOT NULL,
    principal_id text NOT NULL,
    domain text NOT NULL CHECK (domain IN ('procurement', 'inventory', 'receivables')),
    revision bigint NOT NULL CHECK (revision > 0),
    command_id text NOT NULL,
    intent_digest text NOT NULL CHECK (intent_digest ~ '^[0-9a-f]{64}$'),
    preference_state jsonb NOT NULL CHECK (jsonb_typeof(preference_state) = 'object'),
    created_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, principal_id, domain, revision),
    UNIQUE (tenant_id, principal_id, domain, command_id)
);

-- Explicit policy also covers upgrades where the schema-wide RLS migration has already run.
ALTER TABLE tool_execution.analytics_preference_events ENABLE ROW LEVEL SECURITY;
CREATE POLICY fyralis_tenant_isolation ON tool_execution.analytics_preference_events
    USING (
        tenant_id = NULLIF(current_setting('fyralis.tenant_id', true), '')
        AND principal_id = NULLIF(current_setting('fyralis.principal_id', true), '')
    )
    WITH CHECK (
        tenant_id = NULLIF(current_setting('fyralis.tenant_id', true), '')
        AND principal_id = NULLIF(current_setting('fyralis.principal_id', true), '')
    );
