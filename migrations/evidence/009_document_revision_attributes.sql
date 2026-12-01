CREATE TABLE evidence.document_revision_attributes (
    tenant_id text NOT NULL,
    source_instance_id text NOT NULL,
    document_key text NOT NULL,
    revision_key text NOT NULL,
    attribute_key text NOT NULL CHECK (length(attribute_key) > 0),
    attribute_value text NOT NULL CHECK (length(attribute_value) > 0),
    PRIMARY KEY (
        tenant_id,
        source_instance_id,
        document_key,
        revision_key,
        attribute_key
    ),
    FOREIGN KEY (tenant_id, source_instance_id, document_key, revision_key)
        REFERENCES evidence.document_revisions
            (tenant_id, source_instance_id, document_key, revision_key)
        ON DELETE RESTRICT
);

CREATE INDEX evidence_document_revision_attributes_lookup_idx
    ON evidence.document_revision_attributes (
        tenant_id,
        source_instance_id,
        attribute_key,
        attribute_value,
        document_key,
        revision_key
    );

ALTER TABLE evidence.document_revision_attributes ENABLE ROW LEVEL SECURITY;

DO $document_revision_attributes_rls$
BEGIN
    -- On a fresh install security/001 runs later and creates every tenant policy.
    -- On an upgrade it has already run, so this migration must secure its new table.
    IF EXISTS (
        SELECT 1
        FROM fyralis_migrations.applied_migrations
        WHERE migration_id = 'security/001_tenant_rls.sql'
    ) THEN
        CREATE POLICY fyralis_tenant_isolation
            ON evidence.document_revision_attributes
            USING (
                tenant_id = NULLIF(current_setting('fyralis.tenant_id', true), '')
            )
            WITH CHECK (
                tenant_id = NULLIF(current_setting('fyralis.tenant_id', true), '')
            );
    END IF;
END
$document_revision_attributes_rls$;

COMMENT ON TABLE evidence.document_revision_attributes IS
    'Stable source attributes atomically retained with each immutable document revision';
