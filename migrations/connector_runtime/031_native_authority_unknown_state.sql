-- 030 has already been qualified/applied. Preserve its bytes and correct SQL NULL
-- semantics explicitly: only a known active/healthy managed lifecycle can pass.
DO $$
DECLARE
    definition text;
    old_guard text := 'lifecycle.snapshot->>''state'' NOT IN (''active'', ''healthy'')';
    new_guard text := 'COALESCE(lifecycle.snapshot->>''state'', '''') NOT IN (''active'', ''healthy'')';
BEGIN
    SELECT pg_get_functiondef(
        'evidence.current_native_source_authority_valid(text,text)'::regprocedure
    ) INTO definition;
    IF position(old_guard IN definition) = 0 THEN
        RAISE EXCEPTION 'native authority state guard differs from the approved 030 contract';
    END IF;
    EXECUTE replace(definition, old_guard, new_guard);
END
$$;
