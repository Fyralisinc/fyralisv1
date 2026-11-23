-- Repeated native observations independently preserve authority, but they must
-- not repeat the same visibility query once per proof before grouping a label.
CREATE OR REPLACE FUNCTION objects.native_identity_display_name(
    tenant text, object_key text, viewer text, compartments text[], cutoff bigint DEFAULT NULL
) RETURNS text LANGUAGE sql STABLE AS $$
    SELECT CASE WHEN EXISTS (
        SELECT 1 FROM objects.native_identity_support s
        WHERE s.tenant_id=tenant AND s.object_id=object_key AND s.fact_kind='object'
    ) THEN (
        WITH labels AS MATERIALIZED (
            SELECT s.fact_key,max(e.evidence_sequence) AS last_seen
            FROM objects.native_identity_support s
            JOIN evidence.items e USING (tenant_id,evidence_id)
            WHERE s.tenant_id=tenant AND s.object_id=object_key AND s.fact_kind='label'
              AND e.access_compartments <@ compartments
              AND (cutoff IS NULL OR e.evidence_sequence<=cutoff)
            GROUP BY s.fact_key
        )
        SELECT fact_key FROM labels
        WHERE objects.native_identity_fact_visible(
            tenant,object_key,'label',fact_key,viewer,compartments,cutoff
        )
        ORDER BY last_seen DESC,fact_key LIMIT 1
    ) ELSE (
        SELECT canonical_name FROM objects.objects
        WHERE tenant_id=tenant AND object_id=object_key
    ) END
$$;
