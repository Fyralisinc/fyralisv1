-- Governed transcript child publication precedes parent checkpoint completion. Keep its
-- exact immutable receipt, separately from discovery/index raw_capture_attempts.
CREATE TABLE connector_runtime.fireflies_transcript_custody (
    tenant_id text NOT NULL,
    source_instance_id text NOT NULL,
    connector_installation_id text NOT NULL,
    installation_generation bigint NOT NULL CHECK (installation_generation >= 1),
    capture_id text NOT NULL CHECK (capture_id ~ '^[a-f0-9]{32}$'),
    transcript_id text NOT NULL,
    raw_content_digest text NOT NULL CHECK (raw_content_digest ~ '^[a-f0-9]{64}$'),
    captured_at timestamptz NOT NULL,
    raw_message text NOT NULL,
    raw_message_digest text NOT NULL CHECK (raw_message_digest ~ '^[a-f0-9]{64}$'),
    status text NOT NULL CHECK (status IN ('prepared','complete')),
    receipt_digest text CHECK (receipt_digest ~ '^[a-f0-9]{64}$'),
    receipt_payload jsonb,
    CHECK ((status='prepared' AND receipt_digest IS NULL AND receipt_payload IS NULL)
           OR (status='complete' AND receipt_digest IS NOT NULL AND receipt_payload IS NOT NULL)),
    PRIMARY KEY (tenant_id,source_instance_id,connector_installation_id,installation_generation,capture_id)
);

-- Fireflies retains the existing canonical document and entitlement owner.
-- Dispatch before planning source metadata; current authority must hold at every read/claim.
DO $migration$
DECLARE
    definition text;
    marker text := E'BEGIN\n    IF EXISTS (';
    replacement text := $body$BEGIN
    IF EXISTS (
        SELECT 1 FROM evidence.items item
        JOIN evidence.source_descriptors descriptor
          ON descriptor.tenant_id=item.tenant_id AND descriptor.source_instance_id=item.source_instance_id
         AND descriptor.descriptor_version=item.source_descriptor_version
        WHERE item.tenant_id=requested_tenant AND item.evidence_id=requested_evidence
          AND descriptor.source_type='fireflies'
    ) THEN
      IF EXISTS (
        SELECT 1 FROM connector_runtime.source_connection_snapshots managed
        WHERE managed.tenant_id=requested_tenant AND (
          EXISTS (
            SELECT 1 FROM connector_runtime.ingestion_installations native
            JOIN evidence.items item ON item.tenant_id=native.tenant_id
              AND item.source_instance_id=native.source_instance_id
            WHERE item.tenant_id=requested_tenant AND item.evidence_id=requested_evidence
              AND native.connector_installation_id=managed.connector_installation_id
              AND native.source_type='fireflies'
          ) OR EXISTS (
            SELECT 1 FROM evidence.document_revision_sections section
            JOIN evidence.document_revision_attributes connector
              ON connector.tenant_id=section.tenant_id AND connector.source_instance_id=section.source_instance_id
             AND connector.document_key=section.document_key AND connector.revision_key=section.revision_key
             AND connector.attribute_key='fireflies_connector_installation_id'
            WHERE section.tenant_id=requested_tenant AND section.evidence_id=requested_evidence
              AND connector.attribute_value=managed.connector_installation_id
          )
        )
      ) THEN
        RETURN 1 = (
            SELECT count(*) FROM evidence.document_revision_sections section
            JOIN evidence.document_heads head
              ON head.tenant_id=section.tenant_id AND head.source_instance_id=section.source_instance_id
             AND head.document_key=section.document_key AND head.current_revision_key=section.revision_key
            JOIN evidence.document_entitlement_heads entitlement_head
              ON entitlement_head.tenant_id=head.tenant_id AND entitlement_head.source_instance_id=head.source_instance_id
             AND entitlement_head.document_key=head.document_key
            JOIN evidence.document_entitlement_transitions entitlement
              ON entitlement.tenant_id=entitlement_head.tenant_id AND entitlement.source_instance_id=entitlement_head.source_instance_id
             AND entitlement.document_key=entitlement_head.document_key AND entitlement.entitlement_version=entitlement_head.entitlement_version
            JOIN evidence.document_revision_attributes digest
              ON digest.tenant_id=head.tenant_id AND digest.source_instance_id=head.source_instance_id
             AND digest.document_key=head.document_key AND digest.revision_key=head.current_revision_key
             AND digest.attribute_key='fireflies_authority_digest'
            JOIN evidence.document_revision_attributes generation
              ON generation.tenant_id=head.tenant_id AND generation.source_instance_id=head.source_instance_id
             AND generation.document_key=head.document_key AND generation.revision_key=head.current_revision_key
             AND generation.attribute_key='fireflies_installation_generation'
            JOIN evidence.document_revision_attributes connector
              ON connector.tenant_id=head.tenant_id AND connector.source_instance_id=head.source_instance_id
             AND connector.document_key=head.document_key AND connector.revision_key=head.current_revision_key
             AND connector.attribute_key='fireflies_connector_installation_id'
            JOIN evidence.document_revision_attributes provider_user
              ON provider_user.tenant_id=head.tenant_id AND provider_user.source_instance_id=head.source_instance_id
             AND provider_user.document_key=head.document_key AND provider_user.revision_key=head.current_revision_key
             AND provider_user.attribute_key='fireflies_expected_user_id'
            JOIN evidence.document_revision_attributes primary_reference
              ON primary_reference.tenant_id=head.tenant_id AND primary_reference.source_instance_id=head.source_instance_id
             AND primary_reference.document_key=head.document_key AND primary_reference.revision_key=head.current_revision_key
             AND primary_reference.attribute_key='source_primary_reference_value'
            JOIN connector_runtime.ingestion_installations native
              ON native.tenant_id=head.tenant_id AND native.source_instance_id=head.source_instance_id
             AND native.connector_installation_id=connector.attribute_value
             AND native.source_type='fireflies' AND native.enabled AND NOT native.paused
            JOIN LATERAL (
                SELECT installation_generation,snapshot FROM connector_runtime.source_connection_snapshots latest
                WHERE latest.tenant_id=native.tenant_id AND latest.connector_installation_id=native.connector_installation_id
                ORDER BY installation_generation DESC LIMIT 1
            ) managed ON managed.installation_generation=native.installation_generation
            WHERE section.tenant_id=requested_tenant AND section.evidence_id=requested_evidence
              AND head.is_active AND entitlement_head.is_active
              AND managed.snapshot->>'state' IN ('active','healthy')
              AND managed.snapshot->>'authority_reference'=provider_user.attribute_value
              AND managed.snapshot->'secret_reference'->>'secret_id' IS NOT NULL
              AND jsonb_array_length(managed.snapshot->'selected_scope_ids')=1
              AND (managed.snapshot->'selected_scope_ids' ? 'coverage:principal_accessible'
                   OR managed.snapshot->'selected_scope_ids' ? 'coverage:enterprise_super_admin_team')
              AND split_part(entitlement.source_acl_version,':',1)='fireflies-managed-v1'
              AND split_part(entitlement.source_acl_version,':',2)=native.authority_digest
              AND EXISTS (
                  SELECT 1 FROM connector_runtime.fireflies_transcript_custody capture
                  WHERE capture.tenant_id=native.tenant_id AND capture.source_instance_id=native.source_instance_id
                    AND capture.connector_installation_id=native.connector_installation_id
                    AND capture.installation_generation=native.installation_generation
                    AND capture.status='complete'
                    AND capture.receipt_payload->>'resource_kind'='fireflies_transcript'
                    AND capture.receipt_payload->>'resource_id'=primary_reference.attribute_value
                    AND capture.raw_content_digest=split_part(entitlement.source_acl_version,':',3)
                    AND capture.captured_at=entitlement.observed_at
              )
              AND EXISTS (
                  SELECT 1 FROM evidence.document_entitlement_acl_entries acl
                  WHERE acl.tenant_id=entitlement_head.tenant_id AND acl.source_instance_id=entitlement_head.source_instance_id
                    AND acl.document_key=entitlement_head.document_key AND acl.entitlement_version=entitlement_head.entitlement_version
                    AND acl.entry_kind='principal' AND acl.entry_value='fireflies-grounding:' || native.authority_digest
              )
              AND NOT EXISTS (
                  SELECT 1 FROM evidence.document_revision_sections sibling
                  WHERE sibling.tenant_id=head.tenant_id AND sibling.source_instance_id=head.source_instance_id
                    AND sibling.document_key=head.document_key AND sibling.revision_key=head.current_revision_key
                    AND NOT EXISTS (
                        SELECT 1 FROM objects.current_evidence_bindings binding
                        JOIN objects.evidence_binding_decisions decision
                          ON decision.tenant_id=binding.tenant_id AND decision.binding_id=binding.binding_id AND decision.resolution_kind='resolved'
                        JOIN objects.evidence_binding_objects target
                          ON target.tenant_id=binding.tenant_id AND target.binding_id=binding.binding_id
                        JOIN objects.objects object ON object.tenant_id=target.tenant_id AND object.object_id=target.object_id AND object.object_kind='meeting'
                        JOIN objects.object_source_refs reference ON reference.tenant_id=object.tenant_id AND reference.object_id=object.object_id
                         AND reference.source_instance_id=head.source_instance_id AND reference.reference_namespace='fireflies.transcript.id'
                         AND reference.reference_value=primary_reference.attribute_value
                        WHERE binding.tenant_id=sibling.tenant_id AND binding.evidence_id=sibling.evidence_id
                          AND 1=(SELECT count(*) FROM objects.evidence_binding_objects exact_target WHERE exact_target.tenant_id=binding.tenant_id AND exact_target.binding_id=binding.binding_id)
                    )
              )
        );
      END IF;
    END IF;
    IF EXISTS ($body$;
BEGIN
    SELECT pg_get_functiondef('evidence.current_native_source_authority_valid(text,text)'::regprocedure) INTO definition;
    IF position(marker IN definition)=0 THEN
        RAISE EXCEPTION 'native authority entry differs from approved document contract';
    END IF;
    EXECUTE replace(definition,marker,replacement);
END
$migration$;
