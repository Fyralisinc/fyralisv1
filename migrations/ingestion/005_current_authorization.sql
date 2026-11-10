CREATE TABLE ingestion.installation_authorization_transitions (
    tenant_id text NOT NULL,
    source_instance_id text NOT NULL,
    authority_version bigint NOT NULL CHECK (authority_version >= 1),
    connector_installation_id text NOT NULL,
    installation_generation bigint NOT NULL CHECK (installation_generation >= 1),
    active boolean NOT NULL,
    payload_digest char(64) NOT NULL,
    recorded_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, source_instance_id, authority_version)
);

CREATE TABLE ingestion.installation_authorization_heads (
    tenant_id text NOT NULL,
    source_instance_id text NOT NULL,
    authority_version bigint NOT NULL CHECK (authority_version >= 1),
    connector_installation_id text NOT NULL,
    installation_generation bigint NOT NULL CHECK (installation_generation >= 1),
    active boolean NOT NULL,
    payload_digest char(64) NOT NULL,
    updated_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, source_instance_id),
    FOREIGN KEY (tenant_id, source_instance_id, authority_version)
        REFERENCES ingestion.installation_authorization_transitions
            (tenant_id, source_instance_id, authority_version)
        ON DELETE RESTRICT
);

CREATE TABLE ingestion.scope_authorization_transitions (
    tenant_id text NOT NULL,
    source_instance_id text NOT NULL,
    scope_kind text NOT NULL CHECK (scope_kind IN ('installation', 'primary', 'item')),
    reference_namespace text NOT NULL,
    reference_value text NOT NULL,
    authority_version bigint NOT NULL CHECK (authority_version >= 1),
    access_state text NOT NULL CHECK (access_state IN ('allowed', 'revoked', 'unknown')),
    required_compartments text[] NOT NULL,
    payload_digest char(64) NOT NULL,
    recorded_at timestamptz NOT NULL,
    PRIMARY KEY (
        tenant_id, source_instance_id, scope_kind,
        reference_namespace, reference_value, authority_version
    )
);

CREATE TABLE ingestion.scope_authorization_heads (
    tenant_id text NOT NULL,
    source_instance_id text NOT NULL,
    scope_kind text NOT NULL,
    reference_namespace text NOT NULL,
    reference_value text NOT NULL,
    authority_version bigint NOT NULL CHECK (authority_version >= 1),
    access_state text NOT NULL,
    required_compartments text[] NOT NULL,
    payload_digest char(64) NOT NULL,
    updated_at timestamptz NOT NULL,
    PRIMARY KEY (
        tenant_id, source_instance_id, scope_kind,
        reference_namespace, reference_value
    ),
    FOREIGN KEY (
        tenant_id, source_instance_id, scope_kind,
        reference_namespace, reference_value, authority_version
    ) REFERENCES ingestion.scope_authorization_transitions (
        tenant_id, source_instance_id, scope_kind,
        reference_namespace, reference_value, authority_version
    ) ON DELETE RESTRICT,
    CHECK (access_state IN ('allowed', 'revoked', 'unknown'))
);

CREATE TABLE ingestion.item_lifecycle_transitions (
    tenant_id text NOT NULL,
    source_instance_id text NOT NULL,
    source_item_key text NOT NULL,
    authority_version bigint NOT NULL CHECK (authority_version >= 1),
    lifecycle_state text NOT NULL CHECK (
        lifecycle_state IN ('active', 'deleted', 'retracted', 'moved')
    ),
    destination_reference_namespace text,
    destination_reference_value text,
    payload_digest char(64) NOT NULL,
    recorded_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, source_instance_id, source_item_key, authority_version),
    CHECK (
        (lifecycle_state = 'moved'
            AND destination_reference_namespace IS NOT NULL
            AND destination_reference_value IS NOT NULL)
        OR
        (lifecycle_state <> 'moved'
            AND destination_reference_namespace IS NULL
            AND destination_reference_value IS NULL)
    )
);

CREATE TABLE ingestion.item_lifecycle_heads (
    tenant_id text NOT NULL,
    source_instance_id text NOT NULL,
    source_item_key text NOT NULL,
    authority_version bigint NOT NULL CHECK (authority_version >= 1),
    lifecycle_state text NOT NULL,
    destination_reference_namespace text,
    destination_reference_value text,
    payload_digest char(64) NOT NULL,
    updated_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, source_instance_id, source_item_key),
    FOREIGN KEY (tenant_id, source_instance_id, source_item_key, authority_version)
        REFERENCES ingestion.item_lifecycle_transitions
            (tenant_id, source_instance_id, source_item_key, authority_version)
        ON DELETE RESTRICT,
    CHECK (lifecycle_state IN ('active', 'deleted', 'retracted', 'moved')),
    CHECK (
        (lifecycle_state = 'moved'
            AND destination_reference_namespace IS NOT NULL
            AND destination_reference_value IS NOT NULL)
        OR
        (lifecycle_state <> 'moved'
            AND destination_reference_namespace IS NULL
            AND destination_reference_value IS NULL)
    )
);

CREATE TABLE ingestion.primary_lifecycle_transitions (
    tenant_id text NOT NULL,
    source_instance_id text NOT NULL,
    reference_namespace text NOT NULL,
    reference_value text NOT NULL,
    authority_version bigint NOT NULL CHECK (authority_version >= 1),
    lifecycle_state text NOT NULL CHECK (lifecycle_state IN ('active', 'removed')),
    payload_digest char(64) NOT NULL,
    recorded_at timestamptz NOT NULL,
    PRIMARY KEY (
        tenant_id, source_instance_id,
        reference_namespace, reference_value, authority_version
    )
);

CREATE TABLE ingestion.primary_lifecycle_heads (
    tenant_id text NOT NULL,
    source_instance_id text NOT NULL,
    reference_namespace text NOT NULL,
    reference_value text NOT NULL,
    authority_version bigint NOT NULL CHECK (authority_version >= 1),
    lifecycle_state text NOT NULL,
    payload_digest char(64) NOT NULL,
    updated_at timestamptz NOT NULL,
    PRIMARY KEY (
        tenant_id, source_instance_id, reference_namespace, reference_value
    ),
    FOREIGN KEY (
        tenant_id, source_instance_id,
        reference_namespace, reference_value, authority_version
    ) REFERENCES ingestion.primary_lifecycle_transitions (
        tenant_id, source_instance_id,
        reference_namespace, reference_value, authority_version
    ) ON DELETE RESTRICT,
    CHECK (lifecycle_state IN ('active', 'removed'))
);

CREATE TABLE evidence.evidence_authorization_heads (
    tenant_id text NOT NULL,
    evidence_id text NOT NULL,
    authorized boolean NOT NULL,
    required_compartments text[] NOT NULL,
    principal_id text,
    principal_policy_version bigint CHECK (principal_policy_version >= 1),
    principal_digest char(64),
    authority_snapshot jsonb NOT NULL,
    updated_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, evidence_id),
    FOREIGN KEY (tenant_id, evidence_id)
        REFERENCES evidence.items (tenant_id, evidence_id) ON DELETE RESTRICT,
    CHECK (
        (authorized AND principal_id IS NOT NULL
            AND principal_policy_version IS NOT NULL AND principal_digest IS NOT NULL)
        OR
        (NOT authorized AND principal_id IS NULL
            AND principal_policy_version IS NULL AND principal_digest IS NULL)
    )
);

INSERT INTO evidence.evidence_authorization_heads (
    tenant_id, evidence_id, authorized, required_compartments,
    authority_snapshot, updated_at
)
SELECT outbox.tenant_id, outbox.evidence_id, false, ARRAY[]::text[],
       '{"reason":"migration_backfill_pending_current_authorization"}'::jsonb,
       min(outbox.created_at)
FROM evidence.route_outbox AS outbox
WHERE outbox.route_readiness_policy = 'source_ingestion_v1'
GROUP BY outbox.tenant_id, outbox.evidence_id
ON CONFLICT (tenant_id, evidence_id) DO NOTHING;

CREATE TABLE evidence.route_authorization_decisions (
    tenant_id text NOT NULL,
    authorization_decision_id text NOT NULL,
    route_event_id text NOT NULL,
    grounding_work_id text NOT NULL,
    decision text NOT NULL CHECK (decision IN ('READY_FOR_THINK', 'ACCESS_PARKED')),
    principal_id text,
    principal_policy_version bigint,
    principal_digest char(64),
    authority_snapshot jsonb NOT NULL,
    decided_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, authorization_decision_id),
    UNIQUE (tenant_id, authorization_decision_id, route_event_id),
    FOREIGN KEY (tenant_id, route_event_id)
        REFERENCES evidence.route_outbox (tenant_id, event_id) ON DELETE RESTRICT,
    FOREIGN KEY (tenant_id, grounding_work_id)
        REFERENCES ingestion.grounding_readiness_work
            (tenant_id, grounding_work_id) ON DELETE RESTRICT,
    CHECK (
        (decision = 'READY_FOR_THINK' AND principal_id IS NOT NULL
            AND principal_policy_version IS NOT NULL AND principal_digest IS NOT NULL)
        OR
        (decision = 'ACCESS_PARKED' AND principal_id IS NULL
            AND principal_policy_version IS NULL AND principal_digest IS NULL)
    )
);

CREATE TABLE evidence.route_authorization_heads (
    tenant_id text NOT NULL,
    route_event_id text NOT NULL,
    authorization_decision_id text NOT NULL,
    authorized boolean NOT NULL,
    principal_id text,
    principal_policy_version bigint,
    principal_digest char(64),
    updated_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, route_event_id),
    FOREIGN KEY (tenant_id, authorization_decision_id, route_event_id)
        REFERENCES evidence.route_authorization_decisions
            (tenant_id, authorization_decision_id, route_event_id) ON DELETE RESTRICT,
    CHECK (
        (authorized AND principal_id IS NOT NULL
            AND principal_policy_version IS NOT NULL AND principal_digest IS NOT NULL)
        OR
        (NOT authorized AND principal_id IS NULL
            AND principal_policy_version IS NULL AND principal_digest IS NULL)
    )
);

CREATE OR REPLACE FUNCTION evidence.document_evidence_arrival_visible_at(
    requested_tenant text,
    requested_evidence text,
    requested_principal text,
    requested_groups text[],
    requested_catalog_version bigint,
    requested_entitlement_version bigint
) RETURNS boolean
LANGUAGE sql
STABLE
AS $$
    SELECT
        NOT EXISTS (
            SELECT 1
            FROM evidence.document_revision_sections AS any_section
            WHERE any_section.tenant_id = requested_tenant
              AND any_section.evidence_id = requested_evidence
        )
        OR EXISTS (
            SELECT 1
            FROM evidence.document_head_transitions AS head
            JOIN evidence.document_revision_sections AS active_section
              ON active_section.tenant_id = head.tenant_id
             AND active_section.source_instance_id = head.source_instance_id
             AND active_section.document_key = head.document_key
             AND active_section.revision_key = head.revision_key
             AND active_section.evidence_id = requested_evidence
            JOIN LATERAL (
                SELECT entitlement.*
                FROM evidence.document_entitlement_transitions AS entitlement
                WHERE entitlement.tenant_id = head.tenant_id
                  AND entitlement.source_instance_id = head.source_instance_id
                  AND entitlement.document_key = head.document_key
                  AND entitlement.entitlement_version <= requested_entitlement_version
                ORDER BY entitlement.entitlement_version DESC
                LIMIT 1
            ) AS entitlement ON true
            WHERE head.tenant_id = requested_tenant
              AND head.catalog_version = (
                  SELECT max(candidate.catalog_version)
                  FROM evidence.document_head_transitions AS candidate
                  WHERE candidate.tenant_id = head.tenant_id
                    AND candidate.source_instance_id = head.source_instance_id
                    AND candidate.document_key = head.document_key
                    AND candidate.catalog_version <= requested_catalog_version
              )
              AND head.is_active
              AND entitlement.is_active
              AND (
                  entitlement.tenant_visible
                  OR EXISTS (
                      SELECT 1
                      FROM evidence.document_entitlement_acl_entries AS acl
                      WHERE acl.tenant_id = entitlement.tenant_id
                        AND acl.source_instance_id = entitlement.source_instance_id
                        AND acl.document_key = entitlement.document_key
                        AND acl.entitlement_version = entitlement.entitlement_version
                        AND (
                            (acl.entry_kind = 'principal'
                                AND acl.entry_value = requested_principal)
                            OR
                            (acl.entry_kind = 'group'
                                AND acl.entry_value = ANY(requested_groups))
                        )
                  )
              )
        )
$$;

CREATE OR REPLACE FUNCTION evidence.document_evidence_visible_at(
    requested_tenant text,
    requested_evidence text,
    requested_principal text,
    requested_groups text[],
    requested_catalog_version bigint,
    requested_entitlement_version bigint
) RETURNS boolean
LANGUAGE sql
STABLE
AS $$
    SELECT evidence.document_evidence_arrival_visible_at(
        requested_tenant,
        requested_evidence,
        requested_principal,
        requested_groups,
        requested_catalog_version,
        requested_entitlement_version
    )
    AND COALESCE(
        (
            SELECT head.authorized
               AND head.required_compartments <@ requested_groups
            FROM evidence.evidence_authorization_heads AS head
            WHERE head.tenant_id = requested_tenant
              AND head.evidence_id = requested_evidence
        ),
        true
    )
$$;

CREATE OR REPLACE FUNCTION evidence.current_document_evidence_visible(
    requested_tenant text,
    requested_evidence text,
    requested_principal text,
    requested_groups text[]
) RETURNS boolean
LANGUAGE sql
STABLE
AS $$
    SELECT evidence.document_evidence_visible_at(
        requested_tenant,
        requested_evidence,
        requested_principal,
        requested_groups,
        COALESCE(
            (SELECT last_catalog_version
             FROM evidence.document_catalog_versions
             WHERE tenant_id = requested_tenant),
            0
        ),
        COALESCE(
            (SELECT last_entitlement_version
             FROM evidence.document_entitlement_versions
             WHERE tenant_id = requested_tenant),
            0
        )
    )
$$;

CREATE OR REPLACE FUNCTION evidence.current_grounding_evidence_visible(
    requested_tenant text,
    requested_evidence text,
    requested_principal text,
    requested_groups text[]
) RETURNS boolean
LANGUAGE sql
STABLE
AS $$
    SELECT evidence.document_evidence_arrival_visible_at(
        requested_tenant,
        requested_evidence,
        requested_principal,
        requested_groups,
        COALESCE(
            (SELECT last_catalog_version
             FROM evidence.document_catalog_versions
             WHERE tenant_id = requested_tenant),
            0
        ),
        COALESCE(
            (SELECT last_entitlement_version
             FROM evidence.document_entitlement_versions
             WHERE tenant_id = requested_tenant),
            0
        )
    )
$$;

COMMENT ON TABLE evidence.evidence_authorization_heads IS
    'Current mutable source-ingestion authorization; absence preserves pre-ingestion behavior';
COMMENT ON TABLE evidence.route_authorization_heads IS
    'Current pre-model/final-admission authorization fence for source-ingestion routes';
COMMENT ON FUNCTION evidence.document_evidence_arrival_visible_at IS
    'Document/current-head visibility without mutable source authorization; trusted grounding only';
