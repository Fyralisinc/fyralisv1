-- Miro uses the existing Evidence read/admission guard. Preserve the frozen Notion document branch.
-- No function signature, historical migration or other-source authority contract changes.
DO $migration$
DECLARE
    definition text;
    previous_types text := '(''github'',''jira'',''slack'')';
    current_types text := '(''github'',''jira'',''slack'',''miro'')';
BEGIN
    SELECT pg_get_functiondef(
        'evidence.current_native_source_authority_valid(text,text)'::regprocedure
    ) INTO definition;
    IF (length(definition) - length(replace(definition, previous_types, '')))
            / length(previous_types) <> 2
       OR position('notion_single_operator_authorizations' IN definition) = 0 THEN
        RAISE EXCEPTION 'Miro guard requires the frozen 033/034 native source contract';
    END IF;
    EXECUTE replace(definition, previous_types, current_types);
END
$migration$;
