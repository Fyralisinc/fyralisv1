-- Renewing a route lease changes custody time only. The owner and route fences
-- still read the row, while prepared canonical reads keep their existing stamp.
CREATE OR REPLACE FUNCTION semantic_runs.bump_canonical_read_version() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path TO pg_catalog, pg_temp AS $function$
BEGIN
    IF TG_OP='TRUNCATE' OR TG_ARGV[0]='global' THEN
        INSERT INTO semantic_runs.canonical_read_versions (tenant_id,transaction_id,revision)
        VALUES ('',txid_current(),1)
        ON CONFLICT (tenant_id,transaction_id) DO UPDATE
            SET revision=semantic_runs.canonical_read_versions.revision+1;
    ELSIF TG_OP='INSERT' THEN
        INSERT INTO semantic_runs.canonical_read_versions (tenant_id,transaction_id,revision)
        SELECT DISTINCT tenant_id,txid_current(),1 FROM changed_rows ORDER BY tenant_id
        ON CONFLICT (tenant_id,transaction_id) DO UPDATE
            SET revision=semantic_runs.canonical_read_versions.revision+1;
    ELSIF TG_OP='DELETE' THEN
        INSERT INTO semantic_runs.canonical_read_versions (tenant_id,transaction_id,revision)
        SELECT DISTINCT tenant_id,txid_current(),1 FROM previous_rows ORDER BY tenant_id
        ON CONFLICT (tenant_id,transaction_id) DO UPDATE
            SET revision=semantic_runs.canonical_read_versions.revision+1;
    ELSE
        IF TG_RELID = 'evidence.route_outbox'::regclass THEN
            IF NOT EXISTS (
                SELECT 1
                FROM previous_rows AS previous
                FULL JOIN changed_rows AS changed USING (tenant_id,event_id)
                WHERE (to_jsonb(previous) - 'lease_until')
                   IS DISTINCT FROM (to_jsonb(changed) - 'lease_until')
            ) THEN
                RETURN NULL;
            END IF;
        END IF;
        INSERT INTO semantic_runs.canonical_read_versions (tenant_id,transaction_id,revision)
        SELECT tenant_id,txid_current(),1 FROM (
            SELECT tenant_id FROM changed_rows UNION SELECT tenant_id FROM previous_rows
        ) tenants ORDER BY tenant_id
        ON CONFLICT (tenant_id,transaction_id) DO UPDATE
            SET revision=semantic_runs.canonical_read_versions.revision+1;
    END IF;
    RETURN NULL;
END
$function$;
