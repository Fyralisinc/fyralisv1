-- Apply the existing exact-original grant gate to the shared workflow observation source.
DO $migration$
DECLARE
    definition text;
    previous text;
BEGIN
    SELECT pg_get_functiondef(
        'evidence.staff_collections_source_allowed(text,text,text)'::regprocedure
    ) INTO definition;
    previous := 'section.source_instance_id=''fyralis:staff-collections-case:v1''';
    IF position(previous IN definition)=0 THEN
        RAISE EXCEPTION 'Staff workflow records require the current Collections source gate';
    END IF;
    EXECUTE replace(
        definition,
        previous,
        'section.source_instance_id IN (''fyralis:staff-collections-case:v1'', '
        || '''fyralis:staff-workflow-record:v1'')'
    );

    SELECT pg_get_functiondef(
        'evidence.current_document_evidence_visible_ids(text,text[],text,text[])'::regprocedure
    ) INTO definition;
    previous := '''github'', ''jagadamba_receivables_case'', ''staff_collections_case''';
    IF position(previous IN definition)=0 THEN
        RAISE EXCEPTION 'Staff workflow records require the current set visibility gate';
    END IF;
    EXECUTE replace(definition, previous, previous || ', ''staff_workflow_record''');
END
$migration$;
