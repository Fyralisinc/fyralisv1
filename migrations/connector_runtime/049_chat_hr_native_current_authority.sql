-- Extend the proven native current-custody guard to the managed chat/HR owners.
-- Preserve all earlier SQL, document source dispatch, grants, receipts and lifecycle fences.
DO $migration$
DECLARE
    definition text;
    previous_types text := '(''github'',''jira'',''slack'',''miro'',''figma'',''grafana'')';
    current_types text := '(''github'',''jira'',''slack'',''miro'',''figma'',''grafana'',''discord'',''telegram'',''ashby'',''hibob'')';
BEGIN
    SELECT pg_get_functiondef(
        'evidence.current_native_source_authority_valid(text,text)'::regprocedure
    ) INTO definition;
    IF (length(definition) - length(replace(definition, previous_types, '')))
            / length(previous_types) <> 2 THEN
        RAISE EXCEPTION 'Chat/HR guard requires the frozen current native Evidence contract';
    END IF;
    EXECUTE replace(definition, previous_types, current_types);
END
$migration$;
