-- The existing human event is the contribution journal; these rows own only attachments/work.
ALTER TABLE semantic_runs.human_request_events
 ADD COLUMN media_context jsonb,
 ADD COLUMN media_evidence_ids text[] NOT NULL DEFAULT '{}',
 ADD COLUMN media_state text CHECK(media_state IN ('queued','processing','blocked','published'));
CREATE UNIQUE INDEX media_submission_identity ON semantic_runs.human_request_events(tenant_id,command_id) WHERE media_state IS NOT NULL;
CREATE TABLE semantic_runs.media_uploads (
 tenant_id text NOT NULL, upload_id text NOT NULL, principal_id text NOT NULL,
 occurrence jsonb NOT NULL, command_id text,
 state text NOT NULL DEFAULT 'captured' CHECK(state IN ('captured','processing','ready','failed','unknown')),
 interpretation jsonb, read_receipt jsonb, issue text,
 PRIMARY KEY(tenant_id,upload_id),
 FOREIGN KEY(tenant_id,principal_id,command_id)
 REFERENCES semantic_runs.human_request_events(tenant_id,principal_id,command_id)
);
CREATE INDEX media_upload_contribution ON semantic_runs.media_uploads(tenant_id,principal_id,command_id);
CREATE INDEX media_contributions_pending ON semantic_runs.human_request_events(tenant_id,created_at)
 WHERE media_state='queued';
DO $install$
DECLARE name text;
BEGIN
 FOR name IN SELECT unnest(ARRAY['media_uploads']) LOOP
  EXECUTE format('CREATE TRIGGER canonical_read_revision_insert AFTER INSERT ON semantic_runs.%I REFERENCING NEW TABLE AS changed_rows FOR EACH STATEMENT EXECUTE FUNCTION semantic_runs.bump_canonical_read_version(''tenant'')',name);
  EXECUTE format('CREATE TRIGGER canonical_read_revision_update AFTER UPDATE ON semantic_runs.%I REFERENCING OLD TABLE AS previous_rows NEW TABLE AS changed_rows FOR EACH STATEMENT EXECUTE FUNCTION semantic_runs.bump_canonical_read_version(''tenant'')',name);
  EXECUTE format('CREATE TRIGGER canonical_read_revision_delete AFTER DELETE ON semantic_runs.%I REFERENCING OLD TABLE AS previous_rows FOR EACH STATEMENT EXECUTE FUNCTION semantic_runs.bump_canonical_read_version(''tenant'')',name);
  EXECUTE format('CREATE TRIGGER canonical_read_revision_truncate AFTER TRUNCATE ON semantic_runs.%I FOR EACH STATEMENT EXECUTE FUNCTION semantic_runs.bump_canonical_read_version(''tenant'')',name);
  EXECUTE format('ALTER TABLE semantic_runs.%I ENABLE ALWAYS TRIGGER canonical_read_revision_insert',name);
  EXECUTE format('ALTER TABLE semantic_runs.%I ENABLE ALWAYS TRIGGER canonical_read_revision_update',name);
  EXECUTE format('ALTER TABLE semantic_runs.%I ENABLE ALWAYS TRIGGER canonical_read_revision_delete',name);
  EXECUTE format('ALTER TABLE semantic_runs.%I ENABLE ALWAYS TRIGGER canonical_read_revision_truncate',name);
 END LOOP;
END
$install$;

-- Use the existing Slack installation/scope/lifecycle heads for every media read, including
-- frozen Ask and original-grounding reads. The human journal supplies only exact membership.
CREATE INDEX media_source_membership ON semantic_runs.human_request_events USING gin(media_evidence_ids);
CREATE FUNCTION evidence.media_source_visible(requested_tenant text, requested_evidence text, requested_groups text[])
RETURNS boolean LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog AS $$
 SELECT NOT EXISTS (
  SELECT 1 FROM semantic_runs.human_request_events event
  WHERE event.tenant_id=requested_tenant AND event.media_evidence_ids @> ARRAY[requested_evidence]
   AND event.media_context->>'origin'='slack'
   AND (COALESCE((event.media_context->>'retired')::boolean,false) OR NOT EXISTS (
    SELECT 1 FROM ingestion.installation_authorization_heads installation
    JOIN ingestion.scope_authorization_heads scope USING(tenant_id,source_instance_id)
    WHERE installation.tenant_id=event.tenant_id
      AND installation.source_instance_id=event.media_context->'authority'->>'source_instance_id'
      AND installation.connector_installation_id=event.media_context->'authority'->>'connector_installation_id'
      AND installation.installation_generation=(event.media_context->'authority'->>'installation_generation')::bigint
      AND installation.active AND scope.scope_kind='primary'
      AND scope.reference_namespace='slack.channel.id'
      AND scope.reference_value=event.media_context->>'channel_id'
      AND scope.access_state='allowed' AND scope.required_compartments <@ requested_groups
      AND NOT EXISTS (
       SELECT 1 FROM ingestion.primary_lifecycle_heads primary_head
       WHERE primary_head.tenant_id=event.tenant_id AND primary_head.source_instance_id=installation.source_instance_id
        AND primary_head.reference_namespace='slack.channel.id'
        AND primary_head.reference_value=event.media_context->>'channel_id' AND primary_head.lifecycle_state!='active'
      )
   ) OR EXISTS (
    SELECT 1 FROM ingestion.item_lifecycle_heads item
    WHERE item.tenant_id=event.tenant_id AND item.source_instance_id=event.media_context->'authority'->>'source_instance_id'
      AND item.source_item_key=(event.media_context->>'channel_id')||':'||(event.media_context->>'message_ts')
      AND item.lifecycle_state!='active'
   ))
 )
$$;
ALTER FUNCTION evidence.document_evidence_visible_at(text,text,text,text[],bigint,bigint) RENAME TO document_evidence_visible_before_media_at;
CREATE FUNCTION evidence.document_evidence_visible_at(requested_tenant text,requested_evidence text,requested_principal text,requested_groups text[],requested_catalog_version bigint,requested_entitlement_version bigint)
RETURNS boolean LANGUAGE sql STABLE AS $$
 SELECT evidence.document_evidence_visible_before_media_at(requested_tenant,requested_evidence,requested_principal,requested_groups,requested_catalog_version,requested_entitlement_version)
 AND evidence.media_source_visible(requested_tenant,requested_evidence,requested_groups)
$$;
CREATE OR REPLACE FUNCTION evidence.current_document_evidence_visible(requested_tenant text,requested_evidence text,requested_principal text,requested_groups text[])
RETURNS boolean LANGUAGE sql STABLE AS $$
 SELECT evidence.document_evidence_visible_at(requested_tenant,requested_evidence,requested_principal,requested_groups,
 COALESCE((SELECT last_catalog_version FROM evidence.document_catalog_versions WHERE tenant_id=requested_tenant),0),
 COALESCE((SELECT last_entitlement_version FROM evidence.document_entitlement_versions WHERE tenant_id=requested_tenant),0))
$$;
ALTER FUNCTION evidence.current_grounding_evidence_visible(text,text,text,text[]) RENAME TO current_grounding_evidence_visible_before_media;
CREATE FUNCTION evidence.current_grounding_evidence_visible(requested_tenant text,requested_evidence text,requested_principal text,requested_groups text[])
RETURNS boolean LANGUAGE sql STABLE AS $$
 SELECT evidence.current_grounding_evidence_visible_before_media(requested_tenant,requested_evidence,requested_principal,requested_groups)
 AND evidence.media_source_visible(requested_tenant,requested_evidence,requested_groups)
$$;
