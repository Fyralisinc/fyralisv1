CREATE TABLE objects.identity_reference_support (
 tenant_id text NOT NULL, source_reference_id text NOT NULL,
 evidence_ids text[] NOT NULL CHECK(cardinality(evidence_ids)>0),
 PRIMARY KEY(tenant_id,source_reference_id),
 FOREIGN KEY(tenant_id,source_reference_id) REFERENCES objects.object_source_refs
);
CREATE FUNCTION objects.identity_reference_visible(
 tenant text, source_key text, namespace_key text, value_key text, viewer text, compartments text[]
) RETURNS boolean LANGUAGE sql STABLE AS $$
 SELECT NOT EXISTS (
  SELECT 1 FROM objects.object_source_refs r JOIN objects.identity_reference_support s
  USING (tenant_id,source_reference_id)
  WHERE r.tenant_id=tenant AND r.source_instance_id=source_key
   AND r.reference_namespace=namespace_key AND r.reference_value=value_key
   AND NOT objects.identity_support_visible(tenant,s.evidence_ids,viewer,compartments)
 )
$$;
