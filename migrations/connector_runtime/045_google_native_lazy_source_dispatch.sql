-- Non-document native readers do not have Google document-metadata privileges.
-- PL/pgSQL must dispatch on source type before planning each Google statement.
DO $migration$
DECLARE
    definition text;
    source_name text;
    pattern text;
    google_guard text;
    lazy_guard text;
BEGIN
    SELECT pg_get_functiondef('evidence.current_native_source_authority_valid(text,text)'::regprocedure)
      INTO definition;
    FOREACH source_name IN ARRAY ARRAY['gmail','google_calendar','google_drive'] LOOP
        -- The discriminator precedes its first statement terminator. This cannot cross
        -- another source's RETURN statement and accidentally wrap multiple guards.
        pattern := E'(?s)    IF EXISTS \\([^;]*descriptor.source_type=''' || source_name
                   || E'''[^;]*\\) THEN\\n(?:(?!    END IF;\\n).)*    END IF;\\n';
        google_guard := substring(definition FROM pattern);
        IF google_guard IS NULL THEN
            RAISE EXCEPTION 'Google native guard differs from its frozen source discriminator';
        END IF;
        lazy_guard :=
            '    IF EXISTS (' || E'\n' ||
            '        SELECT 1 FROM evidence.items dispatch_item' || E'\n' ||
            '        JOIN evidence.source_descriptors dispatch_source' || E'\n' ||
            '          ON dispatch_source.tenant_id=dispatch_item.tenant_id' || E'\n' ||
            '         AND dispatch_source.source_instance_id=dispatch_item.source_instance_id' || E'\n' ||
            '         AND dispatch_source.descriptor_version=dispatch_item.source_descriptor_version' || E'\n' ||
            '        WHERE dispatch_item.tenant_id=requested_tenant' || E'\n' ||
            '          AND dispatch_item.evidence_id=requested_evidence' || E'\n' ||
            '          AND dispatch_source.source_type=' || quote_literal(source_name) || E'\n' ||
            '    ) THEN' || E'\n' || google_guard || '    END IF;' || E'\n';
        definition := replace(definition, google_guard, lazy_guard);
    END LOOP;
    EXECUTE definition;
END
$migration$;
