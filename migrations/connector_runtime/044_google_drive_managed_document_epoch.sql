-- Source-owned mutable authorization may reattest unchanged immutable Drive content.
-- The document owner verifies the exact semantic manifest before issuing this selected epoch.
DO $migration$
DECLARE
    definition text;
    previous_guard text := $previous$    IF EXISTS (
        SELECT 1 FROM evidence.items item
        JOIN evidence.source_descriptors descriptor
          ON descriptor.tenant_id=item.tenant_id AND descriptor.source_instance_id=item.source_instance_id
         AND descriptor.descriptor_version=item.source_descriptor_version
        JOIN evidence.document_revision_sections section
          ON section.tenant_id=item.tenant_id AND section.evidence_id=item.evidence_id
        JOIN evidence.document_revision_attributes connector
          ON connector.tenant_id=section.tenant_id AND connector.source_instance_id=section.source_instance_id
         AND connector.document_key=section.document_key AND connector.revision_key=section.revision_key
         AND connector.attribute_key='google_drive_connector_installation_id'
        LEFT JOIN connector_runtime.source_connection_snapshots managed
          ON managed.tenant_id=item.tenant_id AND managed.connector_installation_id=connector.attribute_value
        WHERE item.tenant_id=requested_tenant AND item.evidence_id=requested_evidence
          AND descriptor.source_type='google_drive'
          AND (managed.connector_installation_id IS NOT NULL OR EXISTS (
              SELECT 1 FROM evidence.document_revision_attributes marker
              WHERE marker.tenant_id=section.tenant_id AND marker.source_instance_id=section.source_instance_id
                AND marker.document_key=section.document_key AND marker.revision_key=section.revision_key
                AND marker.attribute_key='google_drive_native_authority_reference'
          ))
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
             AND digest.attribute_key='google_drive_authority_digest'
            JOIN evidence.document_revision_attributes generation
              ON generation.tenant_id=head.tenant_id AND generation.source_instance_id=head.source_instance_id
             AND generation.document_key=head.document_key AND generation.revision_key=head.current_revision_key
             AND generation.attribute_key='google_drive_installation_generation'
            JOIN evidence.document_revision_attributes connector
              ON connector.tenant_id=head.tenant_id AND connector.source_instance_id=head.source_instance_id
             AND connector.document_key=head.document_key AND connector.revision_key=head.current_revision_key
             AND connector.attribute_key='google_drive_connector_installation_id'
            JOIN evidence.document_revision_attributes native_scope
              ON native_scope.tenant_id=head.tenant_id AND native_scope.source_instance_id=head.source_instance_id
             AND native_scope.document_key=head.document_key AND native_scope.revision_key=head.current_revision_key
             AND native_scope.attribute_key='google_drive_selected_root_file_id'
            JOIN evidence.document_revision_attributes native_reference
              ON native_reference.tenant_id=head.tenant_id AND native_reference.source_instance_id=head.source_instance_id
             AND native_reference.document_key=head.document_key AND native_reference.revision_key=head.current_revision_key
             AND native_reference.attribute_key='google_drive_native_authority_reference'
            JOIN evidence.document_revision_attributes primary_reference
              ON primary_reference.tenant_id=head.tenant_id AND primary_reference.source_instance_id=head.source_instance_id
             AND primary_reference.document_key=head.document_key AND primary_reference.revision_key=head.current_revision_key
             AND primary_reference.attribute_key='source_primary_reference_value'
            JOIN evidence.document_revision_attributes native_selection
              ON native_selection.tenant_id=head.tenant_id AND native_selection.source_instance_id=head.source_instance_id
             AND native_selection.document_key=head.document_key AND native_selection.revision_key=head.current_revision_key
             AND native_selection.attribute_key='google_drive_native_selection_digest'
            JOIN connector_runtime.current_google_drive_document_state selected
              ON selected.tenant_id=head.tenant_id AND selected.source_instance_id=head.source_instance_id
             AND selected.connector_installation_id=connector.attribute_value
             AND selected.installation_generation::text=generation.attribute_value
             AND selected.file_id=primary_reference.attribute_value
             AND selected.selection_digest=native_selection.attribute_value
            JOIN connector_runtime.google_drive_document_state selected_state
              ON selected_state.tenant_id=selected.tenant_id AND selected_state.source_instance_id=selected.source_instance_id
             AND selected_state.connector_installation_id=selected.connector_installation_id
             AND selected_state.installation_generation=selected.installation_generation
             AND selected_state.file_id=selected.file_id AND selected_state.selection_digest=selected.selection_digest
            JOIN connector_runtime.current_google_drive_root_custody selected_root
              ON selected_root.tenant_id=selected_state.tenant_id AND selected_root.source_instance_id=selected_state.source_instance_id
             AND selected_root.connector_installation_id=selected_state.connector_installation_id
             AND selected_root.installation_generation=selected_state.installation_generation
             AND selected_root.root_file_id=selected_state.root_file_id
             AND selected_root.stable_inventory_digest=selected_state.stable_inventory_digest
             AND selected_root.receipt_digest=selected_state.root_receipt_digest
            JOIN connector_runtime.ingestion_installations native
              ON native.tenant_id=head.tenant_id AND native.source_instance_id=head.source_instance_id
             AND native.connector_installation_id=connector.attribute_value
             AND native.installation_generation::text=generation.attribute_value
             AND native.authority_digest=digest.attribute_value
             AND native.source_type='google_drive' AND native.enabled AND NOT native.paused
            JOIN LATERAL (
                SELECT installation_generation,snapshot FROM connector_runtime.source_connection_snapshots latest
                WHERE latest.tenant_id=native.tenant_id AND latest.connector_installation_id=native.connector_installation_id
                ORDER BY installation_generation DESC LIMIT 1
            ) managed ON managed.installation_generation=native.installation_generation
            WHERE section.tenant_id=requested_tenant AND section.evidence_id=requested_evidence
              AND head.is_active AND entitlement_head.is_active
              AND managed.snapshot->>'state' IN ('active','healthy')
              AND managed.snapshot->>'authority_reference'=native_reference.attribute_value
              AND managed.snapshot->'secret_reference'->>'secret_id' IS NOT NULL
              AND managed.snapshot->'selected_scope_ids' ? native_scope.attribute_value
              AND managed.snapshot->'secret_reference'->>'secret_id'=native.credential_reference
              AND selected_state.root_file_id=native_scope.attribute_value
              AND selected_state.selection_payload->>'authority_digest'=native.authority_digest
              AND entitlement.source_acl_version='google-drive-v1:'
                  || (selected_state.selection_payload->'permission_receipt'->>'permissions_digest')
                  || ':' || selected_state.permission_policy_digest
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
                        JOIN objects.objects object ON object.tenant_id=target.tenant_id AND object.object_id=target.object_id AND object.object_kind='document'
                        JOIN objects.object_source_refs reference ON reference.tenant_id=object.tenant_id AND reference.object_id=object.object_id
                         AND reference.source_instance_id=head.source_instance_id AND reference.reference_namespace='google_drive.file.id'
                         AND reference.reference_value=primary_reference.attribute_value
                        WHERE binding.tenant_id=sibling.tenant_id AND binding.evidence_id=sibling.evidence_id
                          AND 1=(SELECT count(*) FROM objects.evidence_binding_objects exact_target WHERE exact_target.tenant_id=binding.tenant_id AND exact_target.binding_id=binding.binding_id)
                    )
              )
        );
    END IF;
$previous$;
    current_guard text := $current$    IF EXISTS (
        SELECT 1 FROM evidence.items item
        JOIN evidence.source_descriptors descriptor
          ON descriptor.tenant_id=item.tenant_id AND descriptor.source_instance_id=item.source_instance_id
         AND descriptor.descriptor_version=item.source_descriptor_version
        JOIN evidence.document_revision_sections section
          ON section.tenant_id=item.tenant_id AND section.evidence_id=item.evidence_id
        JOIN evidence.document_revision_attributes connector
          ON connector.tenant_id=section.tenant_id AND connector.source_instance_id=section.source_instance_id
         AND connector.document_key=section.document_key AND connector.revision_key=section.revision_key
         AND connector.attribute_key='google_drive_connector_installation_id'
        LEFT JOIN connector_runtime.source_connection_snapshots managed
          ON managed.tenant_id=item.tenant_id AND managed.connector_installation_id=connector.attribute_value
        WHERE item.tenant_id=requested_tenant AND item.evidence_id=requested_evidence
          AND descriptor.source_type='google_drive'
          AND (managed.connector_installation_id IS NOT NULL OR EXISTS (
              SELECT 1 FROM evidence.document_revision_attributes marker
              WHERE marker.tenant_id=section.tenant_id AND marker.source_instance_id=section.source_instance_id
                AND marker.document_key=section.document_key AND marker.revision_key=section.revision_key
                AND marker.attribute_key='google_drive_native_authority_reference'
          ))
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
            JOIN evidence.document_revision_attributes connector
              ON connector.tenant_id=head.tenant_id AND connector.source_instance_id=head.source_instance_id
             AND connector.document_key=head.document_key AND connector.revision_key=head.current_revision_key
             AND connector.attribute_key='google_drive_connector_installation_id'
            JOIN evidence.document_revision_attributes primary_reference
              ON primary_reference.tenant_id=head.tenant_id AND primary_reference.source_instance_id=head.source_instance_id
             AND primary_reference.document_key=head.document_key AND primary_reference.revision_key=head.current_revision_key
             AND primary_reference.attribute_key='source_primary_reference_value'
            JOIN connector_runtime.current_google_drive_document_state selected
              ON selected.tenant_id=head.tenant_id AND selected.source_instance_id=head.source_instance_id
             AND selected.connector_installation_id=connector.attribute_value
             AND selected.file_id=primary_reference.attribute_value
            JOIN connector_runtime.google_drive_document_state selected_state
              ON selected_state.tenant_id=selected.tenant_id AND selected_state.source_instance_id=selected.source_instance_id
             AND selected_state.connector_installation_id=selected.connector_installation_id
             AND selected_state.installation_generation=selected.installation_generation
             AND selected_state.file_id=selected.file_id AND selected_state.selection_digest=selected.selection_digest
            JOIN connector_runtime.current_google_drive_root_custody selected_root
              ON selected_root.tenant_id=selected_state.tenant_id AND selected_root.source_instance_id=selected_state.source_instance_id
             AND selected_root.connector_installation_id=selected_state.connector_installation_id
             AND selected_root.installation_generation=selected_state.installation_generation
             AND selected_root.root_file_id=selected_state.root_file_id
             AND selected_root.stable_inventory_digest=selected_state.stable_inventory_digest
             AND selected_root.receipt_digest=selected_state.root_receipt_digest
            JOIN connector_runtime.ingestion_installations native
              ON native.tenant_id=head.tenant_id AND native.source_instance_id=head.source_instance_id
             AND native.connector_installation_id=connector.attribute_value
             AND native.installation_generation=selected.installation_generation
             AND native.authority_digest=selected_state.selection_payload->>'authority_digest'
             AND native.source_type='google_drive' AND native.enabled AND NOT native.paused
            JOIN LATERAL (
                SELECT installation_generation,snapshot FROM connector_runtime.source_connection_snapshots latest
                WHERE latest.tenant_id=native.tenant_id AND latest.connector_installation_id=native.connector_installation_id
                ORDER BY installation_generation DESC LIMIT 1
            ) managed ON managed.installation_generation=native.installation_generation
            WHERE section.tenant_id=requested_tenant AND section.evidence_id=requested_evidence
              AND head.is_active AND entitlement_head.is_active
              AND managed.snapshot->>'state' IN ('active','healthy')
              AND managed.snapshot->'secret_reference'->>'secret_id' IS NOT NULL
              AND managed.snapshot->'selected_scope_ids' ? selected_state.root_file_id
              AND managed.snapshot->'secret_reference'->>'secret_id'=native.credential_reference
              AND selected_state.selection_payload->>'authority_digest'=native.authority_digest
              AND entitlement.source_acl_version='google-drive-managed-v1:'
                  || native.authority_digest || ':' || selected.selection_digest || ':'
                  || (managed.snapshot->>'authority_reference')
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
                        JOIN objects.objects object ON object.tenant_id=target.tenant_id AND object.object_id=target.object_id AND object.object_kind='document'
                        JOIN objects.object_source_refs reference ON reference.tenant_id=object.tenant_id AND reference.object_id=object.object_id
                         AND reference.source_instance_id=head.source_instance_id AND reference.reference_namespace='google_drive.file.id'
                         AND reference.reference_value=primary_reference.attribute_value
                        WHERE binding.tenant_id=sibling.tenant_id AND binding.evidence_id=sibling.evidence_id
                          AND 1=(SELECT count(*) FROM objects.evidence_binding_objects exact_target WHERE exact_target.tenant_id=binding.tenant_id AND exact_target.binding_id=binding.binding_id)
                    )
              )
        );
    END IF;
$current$;
BEGIN
    SELECT pg_get_functiondef('evidence.current_native_source_authority_valid(text,text)'::regprocedure) INTO definition;
    IF position(previous_guard IN definition)=0 THEN
        RAISE EXCEPTION 'Drive native guard differs from its frozen current-selection contract';
    END IF;
    EXECUTE replace(definition,previous_guard,current_guard);
END
$migration$;
