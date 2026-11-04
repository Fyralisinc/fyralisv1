-- A rebuildable consumer delivery projection. Original domain rows remain authoritative.
-- Exact pending rows, not allocation watermarks, protect late concurrent commits.
CREATE TABLE semantic_runs.goal_gap_changes (
 tenant_id text NOT NULL,
 change_id bigint GENERATED ALWAYS AS IDENTITY,
 producer_key text NOT NULL,
 producer_xid bigint NOT NULL DEFAULT txid_current(),
 event_kind text,
 access_scope_digest text,
 identity_alias_key text,
 identity_reference_id text,
 watch_keys jsonb NOT NULL,
 evidence_ids text[] NOT NULL DEFAULT '{}',
 object_ids text[] NOT NULL DEFAULT '{}',
 required_compartments text[] NOT NULL DEFAULT '{}',
 origin_run_id text,
 document_source text,
 document_key text,
 dispatched boolean NOT NULL DEFAULT false,
 after_view_id text,
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 PRIMARY KEY (tenant_id,change_id)
);
CREATE INDEX goal_gap_changes_pending_idx ON semantic_runs.goal_gap_changes (tenant_id,change_id)
 WHERE NOT dispatched;
CREATE INDEX goal_gap_changes_since_idx ON semantic_runs.goal_gap_changes
 (tenant_id,producer_xid);
CREATE INDEX goal_gap_changes_watch_idx ON semantic_runs.goal_gap_changes
 USING gin (watch_keys jsonb_path_ops);
CREATE TABLE semantic_runs.goal_gap_deliveries (
 tenant_id text NOT NULL,
 view_id text NOT NULL,
 change_id bigint NOT NULL,
 principal_digest text NOT NULL,
 acknowledged boolean NOT NULL DEFAULT false,
 affected boolean,
 PRIMARY KEY (tenant_id,view_id,change_id),
 FOREIGN KEY (tenant_id,view_id) REFERENCES semantic_runs.goal_gap_views,
 FOREIGN KEY (tenant_id,change_id) REFERENCES semantic_runs.goal_gap_changes
);
CREATE INDEX goal_gap_deliveries_pending_idx ON semantic_runs.goal_gap_deliveries
 (tenant_id,principal_digest,change_id,view_id) WHERE NOT acknowledged;

CREATE FUNCTION semantic_runs.project_goal_gap_change() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
 p jsonb := to_jsonb(NEW);
 t text := p->>'tenant_id';
 keys jsonb := '[]'::jsonb;
 ids text[] := '{}';
 objs text[] := '{}';
 compartments text[] := '{}';
 item text;
 val jsonb;
 b record;
 origin_run text;
 state_scope text;
 alias_key text;
 reference_id text;
 doc_source text;
 doc_key text;
BEGIN
 IF TG_OP='UPDATE' AND to_jsonb(OLD)=to_jsonb(NEW) THEN RETURN NEW; END IF;
 -- No operational lease/heartbeat changes become semantic changes.
 IF TG_OP='UPDATE' AND TG_TABLE_NAME='investigations' AND
    (to_jsonb(OLD)-ARRAY['last_matched_evidence_sequence','last_evaluated_evidence_sequence']) =
    (p-ARRAY['last_matched_evidence_sequence','last_evaluated_evidence_sequence']) THEN RETURN NEW; END IF;
 IF TG_TABLE_SCHEMA='workflow_reconciliation' THEN
  IF TG_TABLE_NAME<>'scopes' THEN
   IF TG_TABLE_NAME='targets' THEN
    ids := ARRAY(SELECT evidence_id FROM memory.proposition_evidence
      WHERE tenant_id=t AND proposition_id=p->>'proposition_id' AND role='basis');
   END IF;
   SELECT to_jsonb(s) INTO p FROM workflow_reconciliation.scopes s
    WHERE s.tenant_id=t AND s.scope_id=p->>'scope_id';
  END IF;
  IF p->>'new_head_evidence_id' IS NOT NULL THEN
   ids := ids || ARRAY[p->>'old_head_evidence_id',p->>'new_head_evidence_id'];
  ELSIF p->>'binding_id' IS NOT NULL THEN
   ids := ids || ARRAY(SELECT evidence_id FROM objects.evidence_binding_decisions
                       WHERE tenant_id=t AND binding_id=p->>'binding_id');
  ELSIF p->>'merge_id' IS NOT NULL THEN
   SELECT ARRAY[source_object_id,target_object_id] INTO objs FROM objects.object_merges
    WHERE tenant_id=t AND merge_id=p->>'merge_id';
  END IF;
 ELSIF TG_TABLE_NAME='runs' THEN
  IF p->'goal_disposition' IS NULL OR p->'goal_disposition'='null'::jsonb OR
     (TG_OP='UPDATE' AND to_jsonb(OLD)->'goal_disposition'=p->'goal_disposition') THEN RETURN NEW; END IF;
  p := p->'goal_disposition';
  ids := ARRAY(SELECT jsonb_array_elements_text(COALESCE(p->'visibility_evidence_ids','[]')));
  objs := ARRAY(SELECT jsonb_array_elements_text(COALESCE(p->'scope_object_ids','[]')));
 ELSIF TG_TABLE_NAME='goal_versions' THEN
  p := p->'record';
  keys := keys || jsonb_build_array(jsonb_build_object('kind','goal','key',p->>'goal_id'));
  ids := ARRAY(SELECT jsonb_array_elements_text(p->'supporting_evidence_ids'));
  objs := ARRAY(SELECT jsonb_array_elements_text(p->'grounded_object_ids'));
 ELSIF TG_TABLE_NAME IN ('object_local_state_effects','object_local_state_entry_versions') THEN
  state_scope := p->>'access_scope_digest';
  ids := ARRAY(SELECT jsonb_array_elements_text(COALESCE(
      p->'supporting_evidence_ids',p->'basis_evidence_ids','[]')));
  objs := ARRAY[p->>'object_id'];
  IF p->>'entry_version_id' IS NOT NULL THEN
   keys := keys || jsonb_build_array(jsonb_build_object('kind','state_entry','key',p->>'entry_version_id'));
  END IF;
 ELSIF TG_TABLE_NAME='object_local_state_entry_support_edges' THEN
  SELECT basis_evidence_ids||ARRAY[p->>'evidence_id'],ARRAY[object_id],access_scope_digest
   INTO ids,objs,state_scope
   FROM semantic_runs.object_local_state_entry_versions
   WHERE tenant_id=t AND entry_version_id=p->>'entry_version_id';
  keys := keys || jsonb_build_array(jsonb_build_object('kind','state_entry','key',p->>'entry_version_id'));
 ELSIF TG_TABLE_NAME IN ('investigations','investigation_seed_evidence') THEN
  IF TG_TABLE_NAME='investigation_seed_evidence' THEN
   SELECT to_jsonb(i) INTO p FROM semantic_runs.investigations i
    WHERE i.tenant_id=t AND i.investigation_id=p->>'investigation_id';
  END IF;
  ids := ARRAY(SELECT jsonb_array_elements_text(COALESCE(p->'state_evidence_ids','[]')))
       || ARRAY(SELECT evidence_id FROM semantic_runs.investigation_seed_evidence
                WHERE tenant_id=t AND investigation_id=p->>'investigation_id');
  objs := ARRAY(SELECT jsonb_array_elements_text(COALESCE(p->'focus_object_ids','[]')));
  compartments := ARRAY(SELECT jsonb_array_elements_text(COALESCE(p->'access_compartments','[]')))
       || ARRAY(SELECT jsonb_array_elements_text(COALESCE(p->'state_access_compartments','[]')));
  origin_run := COALESCE(p->>'last_effect_run',p->>'closed_by_run',p->>'created_by_run');
  keys := keys || jsonb_build_array(jsonb_build_object('kind','investigation','key',p->>'investigation_id'));
 ELSIF TG_TABLE_NAME IN ('document_head_transitions','document_entitlement_transitions','document_route_outbox') THEN
  doc_source := p->>'source_instance_id'; doc_key := p->>'document_key';
  keys := keys || jsonb_build_array(jsonb_build_object('kind','source',
     'key','document:'||jsonb_build_array(doc_source,doc_key)::text));
  SELECT COALESCE(array_agg(DISTINCT s.evidence_id),'{}') INTO ids
   FROM evidence.document_revision_sections s JOIN evidence.document_heads h
    ON h.tenant_id=s.tenant_id AND h.source_instance_id=s.source_instance_id
    AND h.document_key=s.document_key AND s.revision_key=COALESCE(p->>'revision_key',h.current_revision_key)
   WHERE h.tenant_id=t AND h.source_instance_id=doc_source AND h.document_key=doc_key;
 ELSIF TG_TABLE_NAME IN ('object_aliases','object_source_refs') THEN
  objs := ARRAY[p->>'object_id'];
  alias_key := p->>'normalized_alias';
  reference_id := p->>'source_reference_id';
 ELSIF TG_TABLE_NAME='object_outbox' THEN
  IF p->>'event_kind' IN ('alias_added','source_reference_added') THEN RETURN NEW; END IF;
  IF p->>'binding_id' IS NOT NULL THEN
   SELECT ARRAY[d.evidence_id]||COALESCE(s.evidence_ids,'{}') INTO ids
    FROM objects.evidence_binding_decisions d LEFT JOIN objects.contextual_binding_support s
     ON s.tenant_id=d.tenant_id AND s.binding_id=d.binding_id
    WHERE d.tenant_id=t AND d.binding_id=p->>'binding_id';
   SELECT COALESCE(array_agg(object_id),'{}') INTO objs FROM objects.evidence_binding_objects
    WHERE tenant_id=t AND binding_id=p->>'binding_id';
  ELSIF p->>'merge_id' IS NOT NULL THEN
   SELECT ARRAY[source_object_id,target_object_id] INTO objs FROM objects.object_merges
    WHERE tenant_id=t AND merge_id=p->>'merge_id';
  ELSE objs := ARRAY[p->>'object_id']; END IF;
  -- Object labels and bindings may themselves depend on private definition/alias support.
  ids := COALESCE(ids,'{}') || ARRAY(SELECT unnest(evidence_ids)
     FROM objects.identity_definition_support WHERE tenant_id=t AND object_id=ANY(objs));
 ELSIF TG_TABLE_NAME='identity_invalidations' THEN
  ids := ARRAY(SELECT jsonb_array_elements_text(p->'affected_evidence_ids'));
 ELSIF TG_TABLE_NAME='object_merges' THEN
  objs := ARRAY[p->>'source_object_id',p->>'target_object_id'];
  val := p->'correction_support';
  ids := CASE WHEN val->>'evidence_id' IS NULL THEN '{}'::text[]
         ELSE ARRAY[val->>'evidence_id'] END;
 ELSE
  IF p->>'evidence_id' IS NOT NULL THEN ids := ARRAY[p->>'evidence_id']; END IF;
 END IF;
 FOREACH item IN ARRAY COALESCE(ids,'{}') LOOP
  keys := keys || jsonb_build_array(jsonb_build_object('kind','evidence','key',item));
  FOR b IN SELECT source_instance_id,source_item_key FROM evidence.items
           WHERE tenant_id=t AND evidence_id=item LOOP
   keys := keys || jsonb_build_array(jsonb_build_object('kind','source',
       'key','item:'||jsonb_build_array(b.source_instance_id,b.source_item_key)::text));
  END LOOP;
  SELECT keys || COALESCE(jsonb_agg(jsonb_build_object('kind','object','key',object_id)),'[]')
   INTO keys FROM objects.evidence_object_postings
   WHERE tenant_id=t AND evidence_id=item AND valid_until_binding_sequence IS NULL;
 END LOOP;
 FOREACH item IN ARRAY COALESCE(objs,'{}') LOOP
  IF item IS NOT NULL THEN
   keys := keys || jsonb_build_array(jsonb_build_object('kind','object','key',item));
  END IF;
 END LOOP;
 INSERT INTO semantic_runs.goal_gap_changes
  (tenant_id,producer_key,event_kind,access_scope_digest,identity_alias_key,identity_reference_id,watch_keys,evidence_ids,object_ids,required_compartments,
   origin_run_id,document_source,document_key)
 VALUES (t,TG_TABLE_SCHEMA||'.'||TG_TABLE_NAME||':'||md5(to_jsonb(NEW)::text),
         to_jsonb(NEW)->>'event_kind',state_scope,alias_key,reference_id,keys,
         COALESCE(ids,'{}'),COALESCE(objs,'{}'),compartments,origin_run,doc_source,doc_key)
;
 RETURN NEW;
END $$;

CREATE TRIGGER gap_evidence_change AFTER INSERT ON evidence.items
 FOR EACH ROW EXECUTE FUNCTION semantic_runs.project_goal_gap_change();
CREATE TRIGGER gap_route_completed AFTER UPDATE OF status ON evidence.route_outbox
 FOR EACH ROW WHEN (NEW.status='published' AND OLD.status IS DISTINCT FROM NEW.status)
 EXECUTE FUNCTION semantic_runs.project_goal_gap_change();
CREATE TRIGGER gap_document_head AFTER INSERT ON evidence.document_head_transitions
 FOR EACH ROW EXECUTE FUNCTION semantic_runs.project_goal_gap_change();
CREATE TRIGGER gap_document_access AFTER INSERT ON evidence.document_entitlement_transitions
 FOR EACH ROW EXECUTE FUNCTION semantic_runs.project_goal_gap_change();
CREATE TRIGGER gap_document_completed AFTER UPDATE OF status ON evidence.document_route_outbox
 FOR EACH ROW WHEN (NEW.status='published' AND OLD.status IS DISTINCT FROM NEW.status)
 EXECUTE FUNCTION semantic_runs.project_goal_gap_change();
CREATE TRIGGER gap_object_change AFTER INSERT ON objects.object_outbox
 FOR EACH ROW EXECUTE FUNCTION semantic_runs.project_goal_gap_change();
CREATE TRIGGER gap_identity_invalidated AFTER INSERT ON objects.identity_invalidations
 FOR EACH ROW EXECUTE FUNCTION semantic_runs.project_goal_gap_change();
CREATE TRIGGER gap_object_merge AFTER INSERT OR UPDATE OF correction_support ON objects.object_merges
 FOR EACH ROW EXECUTE FUNCTION semantic_runs.project_goal_gap_change();
CREATE TRIGGER gap_state_change AFTER INSERT ON semantic_runs.object_local_state_effects
 FOR EACH ROW EXECUTE FUNCTION semantic_runs.project_goal_gap_change();
CREATE TRIGGER gap_state_entry AFTER INSERT ON semantic_runs.object_local_state_entry_versions
 FOR EACH ROW EXECUTE FUNCTION semantic_runs.project_goal_gap_change();
CREATE TRIGGER gap_state_support AFTER INSERT ON semantic_runs.object_local_state_entry_support_edges
 FOR EACH ROW EXECUTE FUNCTION semantic_runs.project_goal_gap_change();
CREATE TRIGGER gap_goal_change AFTER INSERT ON semantic_runs.goal_versions
 FOR EACH ROW EXECUTE FUNCTION semantic_runs.project_goal_gap_change();
CREATE TRIGGER gap_goal_processing AFTER UPDATE OF goal_disposition ON semantic_runs.runs
 FOR EACH ROW EXECUTE FUNCTION semantic_runs.project_goal_gap_change();
CREATE TRIGGER gap_inquiry_change AFTER INSERT OR UPDATE ON semantic_runs.investigations
 FOR EACH ROW EXECUTE FUNCTION semantic_runs.project_goal_gap_change();
CREATE TRIGGER gap_inquiry_seed AFTER INSERT ON semantic_runs.investigation_seed_evidence
 FOR EACH ROW EXECUTE FUNCTION semantic_runs.project_goal_gap_change();

-- Only explicitly authorized worker scopes acquire a fair bounded enumeration cursor.
CREATE TABLE semantic_runs.goal_gap_worker_scopes (
 tenant_id text NOT NULL,
 principal_digest text NOT NULL,
 after_goal_id text,
 PRIMARY KEY (tenant_id,principal_digest)
);

CREATE TRIGGER gap_object_alias AFTER INSERT ON objects.object_aliases
 FOR EACH ROW EXECUTE FUNCTION semantic_runs.project_goal_gap_change();
CREATE TRIGGER gap_object_reference AFTER INSERT ON objects.object_source_refs
 FOR EACH ROW EXECUTE FUNCTION semantic_runs.project_goal_gap_change();
