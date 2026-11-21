-- Reuse the qualified current-source read/admission boundary for Jira and Slack.
-- Preserve 030-032, function signatures, legacy component sources and all scope/version checks.
DO $migration$
DECLARE
    definition text;
    old_unrouted text := 'descriptor.source_type=''github'' AND native.source_type=''github''';
    old_type text := 'IF work.source_type <> ''github'' THEN RETURN true; END IF;';
    old_witness text := '''source_type'', ''github'')';
BEGIN
    SELECT pg_get_functiondef(
        'evidence.current_native_source_authority_valid(text,text)'::regprocedure
    ) INTO definition;
    IF position(old_unrouted IN definition)=0 OR position(old_type IN definition)=0
       OR position(old_witness IN definition)=0 THEN
        RAISE EXCEPTION 'shared source guard differs from approved 030-032 contract';
    END IF;
    definition := replace(definition, old_unrouted,
        'descriptor.source_type IN (''github'',''jira'',''slack'') AND native.source_type=descriptor.source_type');
    definition := replace(definition, old_type,
        'IF work.source_type NOT IN (''github'',''jira'',''slack'') THEN RETURN true; END IF;');
    EXECUTE replace(definition, old_witness, '''source_type'', work.source_type)');
END
$migration$;
