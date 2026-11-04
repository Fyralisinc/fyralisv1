-- Processing coverage changes after source routing and even when State is unchanged.
CREATE FUNCTION workflow_assimilation.project_gap_processing_change()
RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
 p jsonb := to_jsonb(NEW);
 ids text[];
 eid text;
 keys jsonb;
BEGIN
 IF TG_OP='UPDATE' AND to_jsonb(OLD)->>'status'=p->>'status' THEN RETURN NEW; END IF;
 IF TG_TABLE_NAME='batches' THEN
  ids := ARRAY(SELECT evidence_id FROM workflow_assimilation.batch_members
                WHERE tenant_id=NEW.tenant_id AND batch_id=NEW.batch_id);
 ELSE ids := ARRAY[p->>'evidence_id']; END IF;
 FOREACH eid IN ARRAY ids LOOP
  keys := jsonb_build_array(jsonb_build_object('kind','evidence','key',eid));
  SELECT keys || COALESCE(jsonb_agg(jsonb_build_object('kind','source','key',
         'item:'||jsonb_build_array(source_instance_id,source_item_key)::text)),'[]') INTO keys
   FROM evidence.items WHERE tenant_id=NEW.tenant_id AND evidence_id=eid;
  SELECT keys || COALESCE(jsonb_agg(jsonb_build_object('kind','object','key',object_id)),'[]')
    INTO keys FROM objects.evidence_object_postings
    WHERE tenant_id=NEW.tenant_id AND evidence_id=eid AND valid_until_binding_sequence IS NULL;
  INSERT INTO semantic_runs.goal_gap_changes
    (tenant_id,producer_key,watch_keys,evidence_ids)
   VALUES (NEW.tenant_id,TG_TABLE_SCHEMA||'.'||TG_TABLE_NAME||':'||md5(p::text)||':'||eid,
           keys,ARRAY[eid]);
 END LOOP;
 RETURN NEW;
END $$;
CREATE TRIGGER gap_assimilation_job AFTER INSERT OR UPDATE OF status ON workflow_assimilation.jobs
 FOR EACH ROW EXECUTE FUNCTION workflow_assimilation.project_gap_processing_change();
CREATE TRIGGER gap_assimilation_batch AFTER UPDATE OF status ON workflow_assimilation.batches
 FOR EACH ROW EXECUTE FUNCTION workflow_assimilation.project_gap_processing_change();
CREATE TRIGGER gap_assimilation_member AFTER INSERT ON workflow_assimilation.batch_members
 FOR EACH ROW EXECUTE FUNCTION workflow_assimilation.project_gap_processing_change();
