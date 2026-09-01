CREATE TABLE evidence.document_entitlement_versions (
    tenant_id text PRIMARY KEY,
    last_entitlement_version bigint NOT NULL CHECK (last_entitlement_version >= 0)
);

CREATE TABLE evidence.document_entitlement_transitions (
    tenant_id text NOT NULL,
    source_instance_id text NOT NULL,
    document_key text NOT NULL,
    entitlement_version bigint NOT NULL CHECK (entitlement_version >= 1),
    capability text NOT NULL CHECK (
        capability IN ('fine_grained', 'coarse_organization', 'unavailable')
    ),
    tenant_visible boolean NOT NULL,
    is_active boolean NOT NULL,
    source_acl_version text,
    acl_digest char(64) NOT NULL,
    observed_at timestamptz NOT NULL,
    recorded_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, source_instance_id, document_key, entitlement_version),
    UNIQUE (tenant_id, entitlement_version)
);

CREATE TABLE evidence.document_entitlement_acl_entries (
    tenant_id text NOT NULL,
    source_instance_id text NOT NULL,
    document_key text NOT NULL,
    entitlement_version bigint NOT NULL,
    entry_kind text NOT NULL CHECK (entry_kind IN ('principal', 'group')),
    entry_value text NOT NULL CHECK (length(entry_value) > 0),
    PRIMARY KEY (
        tenant_id,
        source_instance_id,
        document_key,
        entitlement_version,
        entry_kind,
        entry_value
    ),
    FOREIGN KEY (tenant_id, source_instance_id, document_key, entitlement_version)
        REFERENCES evidence.document_entitlement_transitions
            (tenant_id, source_instance_id, document_key, entitlement_version)
        ON DELETE RESTRICT
);

CREATE TABLE evidence.document_entitlement_heads (
    tenant_id text NOT NULL,
    source_instance_id text NOT NULL,
    document_key text NOT NULL,
    entitlement_version bigint NOT NULL CHECK (entitlement_version >= 1),
    capability text NOT NULL CHECK (
        capability IN ('fine_grained', 'coarse_organization', 'unavailable')
    ),
    tenant_visible boolean NOT NULL,
    is_active boolean NOT NULL,
    acl_digest char(64) NOT NULL,
    updated_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, source_instance_id, document_key),
    FOREIGN KEY (tenant_id, source_instance_id, document_key, entitlement_version)
        REFERENCES evidence.document_entitlement_transitions
            (tenant_id, source_instance_id, document_key, entitlement_version)
        ON DELETE RESTRICT
);

CREATE TABLE evidence.document_entitlement_receipts (
    tenant_id text NOT NULL,
    command_id text NOT NULL CHECK (length(command_id) > 0),
    request_digest char(64) NOT NULL,
    source_instance_id text NOT NULL,
    document_key text NOT NULL,
    entitlement_version bigint NOT NULL CHECK (entitlement_version >= 1),
    changed boolean NOT NULL,
    committed_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, command_id)
);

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
                            (acl.entry_kind = 'principal' AND acl.entry_value = requested_principal)
                            OR
                            (acl.entry_kind = 'group' AND acl.entry_value = ANY(requested_groups))
                        )
                  )
              )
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

COMMENT ON FUNCTION evidence.document_evidence_visible_at IS
    'Combines active document revision and disjunctive current entitlement at frozen versions';
