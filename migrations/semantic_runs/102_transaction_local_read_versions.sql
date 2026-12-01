-- A shared per-tenant counter can invert canonical row-lock order between
-- independent writers. Keep the 101 history, but make each writer own its marker.
-- Stamp aggregation is over compact visible transaction markers, not company data.
ALTER TABLE semantic_runs.canonical_read_versions
    ADD COLUMN transaction_id bigint NOT NULL DEFAULT 0;
ALTER TABLE semantic_runs.canonical_read_versions
    DROP CONSTRAINT canonical_read_versions_pkey,
    ADD PRIMARY KEY (tenant_id,transaction_id);

CREATE OR REPLACE FUNCTION semantic_runs.bump_canonical_read_version() RETURNS trigger
LANGUAGE plpgsql AS $function$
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

-- A committed marker cannot be edited, deleted or compensated by a direct write.
-- Only nested canonical maintenance may insert/increment the current transaction's
-- own marker. Protect empty domains too; disabling this guard fails stamp coverage.
CREATE FUNCTION semantic_runs.guard_canonical_read_version() RETURNS trigger
LANGUAGE plpgsql AS $guard$
BEGIN
    IF TG_OP IN ('DELETE','TRUNCATE') OR pg_trigger_depth()<2 THEN
        RAISE EXCEPTION 'canonical read markers are maintained only by canonical mutations';
    END IF;
    IF NEW.transaction_id<>txid_current() OR NEW.revision<1 THEN
        RAISE EXCEPTION 'canonical read marker must belong to its writing transaction';
    END IF;
    IF TG_OP='UPDATE' AND (
        NEW.transaction_id<>OLD.transaction_id OR NEW.tenant_id<>OLD.tenant_id
        OR NEW.revision<>OLD.revision+1
    ) THEN
        RAISE EXCEPTION 'canonical read marker updates must increment their own revision';
    END IF;
    RETURN NEW;
END
$guard$;

CREATE TRIGGER canonical_read_marker_immutable
    BEFORE INSERT OR UPDATE OR DELETE ON semantic_runs.canonical_read_versions
    FOR EACH ROW EXECUTE FUNCTION semantic_runs.guard_canonical_read_version();
CREATE TRIGGER canonical_read_marker_no_truncate
    BEFORE TRUNCATE ON semantic_runs.canonical_read_versions
    FOR EACH STATEMENT EXECUTE FUNCTION semantic_runs.guard_canonical_read_version();
ALTER TABLE semantic_runs.canonical_read_versions
    ENABLE ALWAYS TRIGGER canonical_read_marker_immutable;
ALTER TABLE semantic_runs.canonical_read_versions
    ENABLE ALWAYS TRIGGER canonical_read_marker_no_truncate;
