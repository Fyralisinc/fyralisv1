-- An alias learned from a later/private directory must not inherit broader Object visibility.
CREATE TABLE objects.identity_alias_support (
 tenant_id text NOT NULL, object_id text NOT NULL, normalized_alias text NOT NULL,
 evidence_ids text[] NOT NULL CHECK (cardinality(evidence_ids)>0),
 PRIMARY KEY (tenant_id,object_id,normalized_alias),
 FOREIGN KEY (tenant_id,object_id) REFERENCES objects.objects
);
CREATE FUNCTION objects.identity_alias_visible(
 tenant text, object_key text, alias_key text, viewer text, compartments text[]
) RETURNS boolean LANGUAGE sql STABLE AS $$
 SELECT NOT EXISTS (
  SELECT 1 FROM objects.identity_alias_support s
  WHERE s.tenant_id=tenant AND s.object_id=object_key AND s.normalized_alias=alias_key
  AND NOT objects.identity_support_visible(tenant,s.evidence_ids,viewer,compartments)
 )
$$;
