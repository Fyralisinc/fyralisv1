-- Operational review/recovery only; canonical methods remain Learning capabilities.
CREATE TABLE tool_execution.workflow_authoring_events (
    tenant_id text NOT NULL,
    principal_id text NOT NULL,
    authoring_id text NOT NULL,
    revision bigint NOT NULL CHECK (revision > 0),
    command_id text NOT NULL,
    intent_digest text NOT NULL,
    phase text NOT NULL,
    event_json jsonb NOT NULL,
    created_at timestamptz NOT NULL,
    capability_id text,
    capability_version bigint,
    binding_version bigint,
    PRIMARY KEY (tenant_id, principal_id, authoring_id, revision),
    UNIQUE (tenant_id, principal_id, authoring_id, command_id),
    CHECK (phase = event_json->>'phase' AND revision = (event_json->>'revision')::bigint
        AND authoring_id = event_json->>'authoring_id'),
    CHECK ((phase <> 'reusable' AND capability_id IS NULL AND capability_version IS NULL AND binding_version IS NULL)
        OR (phase='reusable' AND capability_id IS NOT NULL AND capability_version IS NOT NULL
            AND binding_version IS NOT NULL AND capability_version > 0 AND binding_version > 0
            AND capability_id = event_json#>>'{method,capability_id}'
            AND capability_version = (event_json#>>'{method,capability_version}')::bigint
            AND binding_version = (event_json#>>'{method,binding_version}')::bigint))
);
CREATE INDEX workflow_authoring_activation_lookup
ON tool_execution.workflow_authoring_events (tenant_id, capability_id, capability_version, binding_version)
WHERE phase='reusable';
