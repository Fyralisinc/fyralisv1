-- Reuse the existing exact native Evidence authority/receipt guard for two newly composed sources.
-- Preserve Fireflies/Notion/Google source-dispatched document branches and all prior SQL history.
DO $migration$
DECLARE
    definition text;
    previous_types text := '(''github'',''jira'',''slack'',''miro'')';
    current_types text := '(''github'',''jira'',''slack'',''miro'',''figma'',''grafana'')';
BEGIN
    SELECT pg_get_functiondef(
        'evidence.current_native_source_authority_valid(text,text)'::regprocedure
    ) INTO definition;
    IF (length(definition) - length(replace(definition, previous_types, '')))
            / length(previous_types) <> 2 THEN
        RAISE EXCEPTION 'Figma/Grafana guard requires the frozen current native Evidence contract';
    END IF;
    EXECUTE replace(definition, previous_types, current_types);
END
$migration$;
