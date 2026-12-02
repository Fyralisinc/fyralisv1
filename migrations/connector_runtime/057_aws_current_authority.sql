-- Extend current reads and outbox claims to the accepted AWS observation owner.
-- Preserve every earlier source branch/function grant. No historical work reclassification.
DO $migration$
DECLARE
    definition text;
    previous_types text := '(''github'',''jira'',''slack'',''miro'',''figma'',''grafana'',''discord'',''telegram'',''ashby'',''hibob'')';
    current_types text := '(''github'',''jira'',''slack'',''miro'',''figma'',''grafana'',''discord'',''telegram'',''ashby'',''hibob'',''aws'')';
    marker text := '    SELECT * INTO primary_head FROM ingestion.primary_lifecycle_heads';
    guard text := $body$    -- aws-current-resource-scope-v1
    IF work.source_type = 'aws' THEN
        IF work.primary_object_claim->>'reference_namespace' IS DISTINCT FROM 'aws.resource.arn'
           OR work.primary_object_claim->>'object_kind' IS DISTINCT FROM 'other'
           OR auth.authority_snapshot->'managed_source'->>'aws_authority_reference'
                IS DISTINCT FROM lifecycle.snapshot->>'authority_reference'
           OR split_part(lifecycle.snapshot->>'authority_reference',':',2)
                IS DISTINCT FROM split_part(work.captured_primary_reference,':',5)
           OR NOT COALESCE(lifecycle.snapshot->'selected_scope_ids' ?
                ('region:' || split_part(work.captured_primary_reference,':',4)), false)
           OR NOT COALESCE(lifecycle.snapshot->'selected_scope_ids' ? (
                CASE
                    WHEN split_part(work.captured_primary_reference,':',3)='ec2'
                     AND split_part(work.captured_primary_reference,':',6) LIKE 'instance/%' THEN 'type:ec2:instance'
                    WHEN split_part(work.captured_primary_reference,':',3)='rds'
                     AND split_part(work.captured_primary_reference,':',6)='db' THEN 'type:rds:db'
                    WHEN split_part(work.captured_primary_reference,':',3)='lambda'
                     AND split_part(work.captured_primary_reference,':',6)='function' THEN 'type:lambda:function'
                    ELSE '' END),false)
        THEN RETURN false; END IF;
    END IF;
    SELECT * INTO primary_head FROM ingestion.primary_lifecycle_heads$body$;
BEGIN
    SELECT pg_get_functiondef('evidence.current_native_source_authority_valid(text,text)'::regprocedure)
        INTO definition;
    IF position('-- aws-current-resource-scope-v1' IN definition)>0 THEN RETURN; END IF;
    IF (length(definition)-length(replace(definition,previous_types,'')))/length(previous_types)<>2
       OR (length(definition)-length(replace(definition,marker,'')))/length(marker)<>1 THEN
        RAISE EXCEPTION 'AWS guard requires the retained native current-authority contract';
    END IF;
    definition := replace(definition,previous_types,current_types);
    EXECUTE replace(definition,marker,guard);
END
$migration$;
