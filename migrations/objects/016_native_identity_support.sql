-- Each trusted native observation independently reasserts a specific fact.
-- Semantic identity support remains conjunctive and retains its existing rules.
CREATE TABLE objects.native_identity_support (
    tenant_id text NOT NULL,
    object_id text NOT NULL,
    fact_kind text NOT NULL CHECK (fact_kind IN ('object','reference','alias','label')),
    fact_key text NOT NULL,
    evidence_id text NOT NULL,
    PRIMARY KEY (tenant_id,object_id,fact_kind,fact_key,evidence_id),
    FOREIGN KEY (tenant_id,object_id) REFERENCES objects.objects,
    FOREIGN KEY (tenant_id,evidence_id) REFERENCES evidence.items
);

CREATE FUNCTION objects.native_identity_fact_visible(
    tenant text, object_key text, kind_key text, fact text,
    viewer text, compartments text[], cutoff bigint DEFAULT NULL
) RETURNS boolean LANGUAGE sql STABLE AS $$
    SELECT EXISTS (
        SELECT 1 FROM objects.native_identity_support s
        JOIN evidence.items e USING (tenant_id,evidence_id)
        WHERE s.tenant_id=tenant AND s.object_id=object_key
          AND s.fact_kind=kind_key AND s.fact_key=fact
          AND e.access_compartments <@ compartments
          AND evidence.current_document_evidence_visible(tenant,e.evidence_id,viewer,compartments)
    ) AND (cutoff IS NULL OR EXISTS (
        -- The same fact must already have been observed at the frozen cutoff.
        -- A later current proof renews authority without backdating a new fact.
        SELECT 1 FROM objects.native_identity_support s
        JOIN evidence.items e USING (tenant_id,evidence_id)
        WHERE s.tenant_id=tenant AND s.object_id=object_key
          AND s.fact_kind=kind_key AND s.fact_key=fact
          AND e.evidence_sequence<=cutoff AND e.access_compartments <@ compartments
    ))
$$;

CREATE FUNCTION objects.native_identity_display_name(
    tenant text, object_key text, viewer text, compartments text[], cutoff bigint DEFAULT NULL
) RETURNS text LANGUAGE sql STABLE AS $$
    SELECT CASE WHEN EXISTS (
        SELECT 1 FROM objects.native_identity_support s
        WHERE s.tenant_id=tenant AND s.object_id=object_key AND s.fact_kind='object'
    ) THEN (
        SELECT s.fact_key FROM objects.native_identity_support s
        JOIN evidence.items e USING (tenant_id,evidence_id)
        WHERE s.tenant_id=tenant AND s.object_id=object_key AND s.fact_kind='label'
          AND e.access_compartments <@ compartments
          AND (cutoff IS NULL OR e.evidence_sequence<=cutoff)
          AND objects.native_identity_fact_visible(
              tenant,object_key,'label',s.fact_key,viewer,compartments,cutoff
          )
        GROUP BY s.fact_key ORDER BY max(e.evidence_sequence) DESC,s.fact_key LIMIT 1
    ) ELSE (
        SELECT canonical_name FROM objects.objects
        WHERE tenant_id=tenant AND object_id=object_key
    ) END
$$;

CREATE OR REPLACE FUNCTION objects.identity_visible(
    tenant text, object_key text, viewer text, compartments text[]
) RETURNS boolean LANGUAGE sql STABLE AS $$
    SELECT CASE WHEN EXISTS (
        SELECT 1 FROM objects.native_identity_support s
        WHERE s.tenant_id=tenant AND s.object_id=object_key AND s.fact_kind='object'
    ) THEN objects.native_identity_fact_visible(
        tenant,object_key,'object',object_key,viewer,compartments
    ) AND objects.native_identity_display_name(
        tenant,object_key,viewer,compartments
    ) IS NOT NULL ELSE NOT EXISTS (
        SELECT 1 FROM objects.identity_definition_support s
        WHERE s.tenant_id=tenant AND s.object_id=object_key
          AND NOT objects.identity_support_visible(tenant,s.evidence_ids,viewer,compartments)
    ) END
$$;

CREATE OR REPLACE FUNCTION objects.identity_alias_visible(
    tenant text, object_key text, alias_key text, viewer text, compartments text[]
) RETURNS boolean LANGUAGE sql STABLE AS $$
    SELECT CASE WHEN EXISTS (
        SELECT 1 FROM objects.native_identity_support s
        WHERE s.tenant_id=tenant AND s.object_id=object_key
          AND s.fact_kind='alias' AND s.fact_key=alias_key
    ) THEN objects.native_identity_fact_visible(
        tenant,object_key,'alias',alias_key,viewer,compartments
    ) ELSE NOT EXISTS (
        SELECT 1 FROM objects.identity_alias_support s
        WHERE s.tenant_id=tenant AND s.object_id=object_key AND s.normalized_alias=alias_key
          AND NOT objects.identity_support_visible(tenant,s.evidence_ids,viewer,compartments)
    ) END
$$;

CREATE OR REPLACE FUNCTION objects.identity_reference_visible(
    tenant text, source_key text, namespace_key text, value_key text,
    viewer text, compartments text[]
) RETURNS boolean LANGUAGE sql STABLE AS $$
    SELECT NOT EXISTS (
        SELECT 1 FROM objects.object_source_refs r
        WHERE r.tenant_id=tenant AND r.source_instance_id=source_key
          AND r.reference_namespace=namespace_key AND r.reference_value=value_key
          AND CASE WHEN EXISTS (
              SELECT 1 FROM objects.native_identity_support n
              WHERE n.tenant_id=r.tenant_id AND n.object_id=r.object_id
                AND n.fact_kind='reference' AND n.fact_key=r.source_reference_id
          ) THEN NOT objects.native_identity_fact_visible(
              tenant,r.object_id,'reference',r.source_reference_id,viewer,compartments
          ) ELSE EXISTS (
              SELECT 1 FROM objects.identity_reference_support s
              WHERE s.tenant_id=r.tenant_id AND s.source_reference_id=r.source_reference_id
                AND NOT objects.identity_support_visible(tenant,s.evidence_ids,viewer,compartments)
          ) END
    )
$$;
