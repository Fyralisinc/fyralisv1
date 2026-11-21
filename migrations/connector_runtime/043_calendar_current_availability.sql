-- Calendar-list removal and known ACL collection loss fence current service reads.
-- Cancellation remains an explicit coordination document, not calendar removal.
DO $migration$
DECLARE
    definition text;
    marker text := $marker$AND entitlement.source_acl_version='google-calendar-grounding-only-v1:' || native.authority_digest$marker$;
    replacement text := $body$AND EXISTS (
                  SELECT 1 FROM evidence.document_revision_attributes subject
                  JOIN evidence.document_revision_attributes calendar
                    ON calendar.tenant_id=subject.tenant_id
                   AND calendar.source_instance_id=subject.source_instance_id
                   AND calendar.document_key=subject.document_key
                   AND calendar.revision_key=subject.revision_key
                   AND calendar.attribute_key='google_calendar_calendar_id'
                  JOIN connector_runtime.current_google_calendar_lifecycle provider_head
                    ON provider_head.tenant_id=native.tenant_id
                   AND provider_head.source_instance_id=native.source_instance_id
                   AND provider_head.connector_installation_id=native.connector_installation_id
                   AND provider_head.installation_generation=native.installation_generation
                   AND provider_head.credential_subject=subject.attribute_value
                   AND provider_head.calendar_id=calendar.attribute_value
                   AND provider_head.collection='calendar_list'
                   AND provider_head.item_id=provider_head.calendar_id
                  JOIN connector_runtime.google_calendar_lifecycle_revisions provider_revision ON provider_revision.tenant_id=provider_head.tenant_id
                   AND provider_revision.source_instance_id=provider_head.source_instance_id
                   AND provider_revision.connector_installation_id=provider_head.connector_installation_id
                   AND provider_revision.installation_generation=provider_head.installation_generation
                   AND provider_revision.credential_subject=provider_head.credential_subject
                   AND provider_revision.collection=provider_head.collection
                   AND provider_revision.calendar_id=provider_head.calendar_id
                   AND provider_revision.item_id=provider_head.item_id
                   AND provider_revision.collection_version=provider_head.collection_version
                   AND provider_revision.revision_digest=provider_head.revision_digest
                  WHERE subject.tenant_id=head.tenant_id
                    AND subject.source_instance_id=head.source_instance_id
                    AND subject.document_key=head.document_key
                    AND subject.revision_key=head.current_revision_key
                    AND subject.attribute_key='google_calendar_credential_subject'
                    AND provider_revision.lifecycle_state='active'
                    AND NOT EXISTS (
                        SELECT 1 FROM connector_runtime.current_google_calendar_lifecycle acl_head
                        JOIN connector_runtime.google_calendar_lifecycle_revisions acl_revision USING (
                          tenant_id,source_instance_id,connector_installation_id,installation_generation,
                          credential_subject,collection,calendar_id,item_id,collection_version,revision_digest
                        )
                        WHERE acl_head.tenant_id=provider_head.tenant_id
                          AND acl_head.source_instance_id=provider_head.source_instance_id
                          AND acl_head.connector_installation_id=provider_head.connector_installation_id
                          AND acl_head.installation_generation=provider_head.installation_generation
                          AND acl_head.credential_subject=provider_head.credential_subject
                          AND acl_head.calendar_id=provider_head.calendar_id
                          AND acl_head.collection='acl' AND acl_head.item_id='@collection'
                          AND acl_revision.lifecycle_state='unavailable'
                    )
              )
              AND entitlement.source_acl_version='google-calendar-grounding-only-v1:' || native.authority_digest$body$;
BEGIN
    SELECT pg_get_functiondef('evidence.current_native_source_authority_valid(text,text)'::regprocedure) INTO definition;
    IF position(marker IN definition)=0 THEN
        RAISE EXCEPTION 'Calendar native current authority differs from approved contract';
    END IF;
    EXECUTE replace(definition,marker,replacement);
END
$migration$;
