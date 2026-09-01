CREATE INDEX evidence_items_content_fts_idx
    ON evidence.items
    USING gin (to_tsvector('simple', content));

CREATE INDEX evidence_items_source_cutoff_idx
    ON evidence.items (tenant_id, source_instance_id, evidence_sequence, evidence_id);

CREATE INDEX evidence_items_author_cutoff_idx
    ON evidence.items (tenant_id, author_locator, evidence_sequence, evidence_id)
    WHERE author_locator IS NOT NULL;

CREATE INDEX evidence_items_recorded_time_idx
    ON evidence.items (tenant_id, recorded_at, evidence_sequence, evidence_id);

CREATE INDEX evidence_items_source_created_time_idx
    ON evidence.items (tenant_id, source_created_at, evidence_sequence, evidence_id)
    WHERE source_created_at IS NOT NULL;

CREATE INDEX evidence_items_source_updated_time_idx
    ON evidence.items (tenant_id, source_updated_at, evidence_sequence, evidence_id)
    WHERE source_updated_at IS NOT NULL;

CREATE INDEX evidence_items_revision_idx
    ON evidence.items (
        tenant_id, source_instance_id, source_item_key, revision_order, evidence_sequence
    );

CREATE INDEX evidence_source_descriptors_search_fts_idx
    ON evidence.source_descriptors
    USING gin (
        to_tsvector(
            'simple',
            source_type || ' ' || semantic_role || ' ' || authority_notes || ' ' || freshness_notes
        )
    );

COMMENT ON INDEX evidence.evidence_items_content_fts_idx IS
    'Canonical Evidence lexical candidate path; authorization and snapshot predicates remain mandatory';
