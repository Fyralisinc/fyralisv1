-- Converge independent SAP and AWS authority guards without changing either historical patch.
-- SAP adds a separate primary-head lookup. Restrict the AWS insertion to the retained native tail;
-- leave both complete SAP/ERP early branches byte-for-byte and keep INVOKER semantics.
DO $migration$
DECLARE
    definition text;
    native_tail text;
    sap_end text := '    -- SAP_B1_CURRENT_AUTHORITY_V1_END';
    erp_end text := '    -- ERP_SYNTHETIC_CURRENT_AUTHORITY_V1_END';
    boundary integer;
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
    IF (SELECT prosecdef FROM pg_proc
        WHERE oid='evidence.current_native_source_authority_valid(text,text)'::regprocedure)
       OR (length(definition)-length(replace(definition,sap_end,'')))/length(sap_end)<>1
       OR (length(definition)-length(replace(definition,erp_end,'')))/length(erp_end)<>1 THEN
        RAISE EXCEPTION 'AWS/SAP convergence requires the retained INVOKER SAP authority contract';
    END IF;
    boundary := greatest(position(sap_end IN definition) + length(sap_end),
                         position(erp_end IN definition) + length(erp_end));
    native_tail := substring(definition FROM boundary);
    IF (length(native_tail)-length(replace(native_tail,previous_types,'')))/length(previous_types)<>2
       OR (length(native_tail)-length(replace(native_tail,marker,'')))/length(marker)<>1 THEN
        RAISE EXCEPTION 'AWS/SAP convergence requires the retained native authority tail';
    END IF;
    native_tail := replace(native_tail,previous_types,current_types);
    EXECUTE substring(definition FROM 1 FOR boundary-1) || replace(native_tail,marker,guard);
END
$migration$;
