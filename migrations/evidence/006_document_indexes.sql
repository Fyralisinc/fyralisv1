CREATE INDEX evidence_document_revisions_recorded_idx
    ON evidence.document_revisions (tenant_id, recorded_at, source_instance_id, document_key);

CREATE INDEX evidence_document_revisions_title_fts_idx
    ON evidence.document_revisions
    USING gin (to_tsvector('simple', title));

CREATE INDEX evidence_document_sections_evidence_idx
    ON evidence.document_revision_sections (tenant_id, evidence_id);

CREATE INDEX evidence_document_sections_active_lookup_idx
    ON evidence.document_revision_sections (
        tenant_id, source_instance_id, document_key, revision_key, ordinal
    );

CREATE INDEX evidence_document_sections_heading_fts_idx
    ON evidence.document_revision_sections
    USING gin (to_tsvector('simple', heading_text));

CREATE INDEX evidence_document_heads_catalog_idx
    ON evidence.document_heads (tenant_id, catalog_version, source_instance_id, document_key);

CREATE INDEX evidence_document_head_transitions_snapshot_idx
    ON evidence.document_head_transitions (
        tenant_id, source_instance_id, document_key, catalog_version DESC
    );

CREATE INDEX evidence_document_entitlement_snapshot_idx
    ON evidence.document_entitlement_transitions (
        tenant_id, source_instance_id, document_key, entitlement_version DESC
    );

CREATE INDEX evidence_document_acl_principal_idx
    ON evidence.document_entitlement_acl_entries (
        tenant_id, entry_kind, entry_value, entitlement_version DESC
    );

CREATE INDEX evidence_document_route_claim_idx
    ON evidence.document_route_outbox (tenant_id, status, lease_until, created_at, event_id);
