-- Deterministic text preparation belongs to immutable versions, not each query.
ALTER TABLE evidence.items ADD COLUMN content_search_document tsvector
    GENERATED ALWAYS AS (to_tsvector('simple'::regconfig, content)) STORED;
DROP INDEX evidence.evidence_items_content_fts_idx;
CREATE INDEX evidence_items_content_fts_idx ON evidence.items USING gin(content_search_document);

-- Recall only: final State ranking still includes current authorized names/aliases.
ALTER TABLE semantic_runs.object_local_state_entry_versions
    ADD COLUMN content_search_document tsvector GENERATED ALWAYS AS (
        to_tsvector('english'::regconfig, coalesce(dimension,'') || ' ' || coalesce(statement,''))
    ) STORED;
CREATE INDEX object_local_state_entry_content_fts_idx
    ON semantic_runs.object_local_state_entry_versions USING gin(content_search_document);

-- A counter update is committed/rolled back with its triggering mutation. The row
-- lock serializes increments, including transactions that commit out of start order.
-- Empty tenant names are the conservative global domain for unscoped tables/TRUNCATE.
CREATE TABLE semantic_runs.canonical_read_versions (
    tenant_id text PRIMARY KEY,
    revision bigint NOT NULL CHECK (revision > 0)
);

CREATE FUNCTION semantic_runs.bump_canonical_read_version() RETURNS trigger
LANGUAGE plpgsql AS $function$
BEGIN
    IF TG_OP='TRUNCATE' OR TG_ARGV[0]='global' THEN
        INSERT INTO semantic_runs.canonical_read_versions VALUES ('',1)
        ON CONFLICT (tenant_id) DO UPDATE
            SET revision=semantic_runs.canonical_read_versions.revision+1;
    ELSIF TG_OP='INSERT' THEN
        INSERT INTO semantic_runs.canonical_read_versions
        SELECT DISTINCT tenant_id,1 FROM changed_rows ORDER BY tenant_id
        ON CONFLICT (tenant_id) DO UPDATE
            SET revision=semantic_runs.canonical_read_versions.revision+1;
    ELSIF TG_OP='DELETE' THEN
        INSERT INTO semantic_runs.canonical_read_versions
        SELECT DISTINCT tenant_id,1 FROM previous_rows ORDER BY tenant_id
        ON CONFLICT (tenant_id) DO UPDATE
            SET revision=semantic_runs.canonical_read_versions.revision+1;
    ELSE
        INSERT INTO semantic_runs.canonical_read_versions
        SELECT tenant_id,1 FROM (
            SELECT tenant_id FROM changed_rows UNION SELECT tenant_id FROM previous_rows
        ) tenants ORDER BY tenant_id
        ON CONFLICT (tenant_id) DO UPDATE
            SET revision=semantic_runs.canonical_read_versions.revision+1;
    END IF;
    RETURN NULL;
END
$function$;

-- Cover every existing canonical read table, including old journal/history and
-- authority tables. Future migrations must instrument new tables before read reuse.
DO $install$
DECLARE
    target record;
    scope text;
BEGIN
    FOR target IN
        SELECT n.nspname,c.relname,c.oid,
               EXISTS(SELECT 1 FROM pg_attribute a WHERE a.attrelid=c.oid
                      AND a.attname='tenant_id' AND NOT a.attisdropped) AS scoped
        FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
        WHERE n.nspname IN ('evidence','objects','memory','semantic_runs') AND c.relkind='r'
          AND c.oid<>'semantic_runs.canonical_read_versions'::regclass
        ORDER BY 1,2
    LOOP
        scope := CASE WHEN target.scoped THEN 'tenant' ELSE 'global' END;
        EXECUTE format('CREATE TRIGGER canonical_read_revision_insert AFTER INSERT ON %I.%I '
            'REFERENCING NEW TABLE AS changed_rows FOR EACH STATEMENT '
            'EXECUTE FUNCTION semantic_runs.bump_canonical_read_version(%L)',
            target.nspname,target.relname,scope);
        EXECUTE format('CREATE TRIGGER canonical_read_revision_delete AFTER DELETE ON %I.%I '
            'REFERENCING OLD TABLE AS previous_rows FOR EACH STATEMENT '
            'EXECUTE FUNCTION semantic_runs.bump_canonical_read_version(%L)',
            target.nspname,target.relname,scope);
        EXECUTE format('CREATE TRIGGER canonical_read_revision_update AFTER UPDATE ON %I.%I '
            'REFERENCING OLD TABLE AS previous_rows NEW TABLE AS changed_rows '
            'FOR EACH STATEMENT EXECUTE FUNCTION semantic_runs.bump_canonical_read_version(%L)',
            target.nspname,target.relname,scope);
        EXECUTE format('CREATE TRIGGER canonical_read_revision_truncate AFTER TRUNCATE ON %I.%I '
            'FOR EACH STATEMENT EXECUTE FUNCTION semantic_runs.bump_canonical_read_version(%L)',
            target.nspname,target.relname,scope);
        -- Replication-role changes must not silently bypass revision maintenance.
        EXECUTE format('ALTER TABLE %I.%I ENABLE ALWAYS TRIGGER canonical_read_revision_insert',
                       target.nspname,target.relname);
        EXECUTE format('ALTER TABLE %I.%I ENABLE ALWAYS TRIGGER canonical_read_revision_delete',
                       target.nspname,target.relname);
        EXECUTE format('ALTER TABLE %I.%I ENABLE ALWAYS TRIGGER canonical_read_revision_update',
                       target.nspname,target.relname);
        EXECUTE format('ALTER TABLE %I.%I ENABLE ALWAYS TRIGGER canonical_read_revision_truncate',
                       target.nspname,target.relname);
    END LOOP;
END
$install$;
