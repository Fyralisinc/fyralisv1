-- Source-derived identities are explicit; legacy administrator-created identities retain visibility.
CREATE TABLE objects.identity_definition_support (
 tenant_id text NOT NULL, object_id text NOT NULL, evidence_ids text[] NOT NULL,
 PRIMARY KEY (tenant_id, object_id),
 FOREIGN KEY (tenant_id, object_id) REFERENCES objects.objects,
 CHECK (cardinality(evidence_ids)>0)
);
CREATE TABLE objects.contextual_binding_support (
 tenant_id text NOT NULL, binding_id text NOT NULL, evidence_ids text[] NOT NULL,
 PRIMARY KEY (tenant_id, binding_id),
 FOREIGN KEY (tenant_id, binding_id) REFERENCES objects.evidence_binding_decisions,
 CHECK (cardinality(evidence_ids)>0)
);
CREATE TABLE objects.identity_runs (
 tenant_id text NOT NULL, command_id text NOT NULL, request_digest text NOT NULL,
 request_json jsonb NOT NULL, output_json jsonb, result_json jsonb,
 status text NOT NULL CHECK (status IN ('prepared','completed','failed','invalidated')),
 error_type text, support_ids text[] NOT NULL DEFAULT '{}',
 PRIMARY KEY (tenant_id, command_id)
);
CREATE INDEX identity_runs_support_idx ON objects.identity_runs USING gin(support_ids);

CREATE FUNCTION objects.identity_support_visible(
 tenant text, ids text[], viewer text, compartments text[]
) RETURNS boolean LANGUAGE sql STABLE AS $$
 SELECT NOT EXISTS (
  SELECT 1 FROM unnest(ids) AS id
  WHERE NOT EXISTS (
   SELECT 1 FROM evidence.items e WHERE e.tenant_id=tenant AND e.evidence_id=id
    AND e.access_compartments <@ compartments
    AND evidence.current_document_evidence_visible(tenant,id,viewer,compartments)
  )
 )
$$;
CREATE FUNCTION objects.identity_visible(
 tenant text, object_key text, viewer text, compartments text[]
) RETURNS boolean LANGUAGE sql STABLE AS $$
 SELECT NOT EXISTS (
  SELECT 1 FROM objects.identity_definition_support s
  WHERE s.tenant_id=tenant AND s.object_id=object_key
  AND NOT objects.identity_support_visible(tenant,s.evidence_ids,viewer,compartments)
 )
$$;
