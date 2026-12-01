-- Preserve canonical content identity while current provider deletion fences serving/claims.
-- The mailbox owner, not historical raw replay or projector uptime, owns availability.
DO $migration$
DECLARE
    definition text;
    marker text := $marker$              AND managed.snapshot->'selected_scope_ids' ? mailbox.attribute_value$marker$;
    replacement text := $body$              AND managed.snapshot->'selected_scope_ids' ? mailbox.attribute_value
              AND EXISTS (
                  SELECT 1 FROM evidence.document_revision_attributes message_id
                  JOIN evidence.document_revision_attributes thread_id
                    ON thread_id.tenant_id=message_id.tenant_id AND thread_id.source_instance_id=message_id.source_instance_id
                   AND thread_id.document_key=message_id.document_key AND thread_id.revision_key=message_id.revision_key
                   AND thread_id.attribute_key='gmail_thread_id'
                  JOIN connector_runtime.current_gmail_mailbox_state message_head
                    ON message_head.tenant_id=native.tenant_id AND message_head.source_instance_id=native.source_instance_id
                   AND message_head.connector_installation_id=native.connector_installation_id
                   AND message_head.installation_generation=native.installation_generation
                   AND message_head.mailbox_address=mailbox.attribute_value
                   AND message_head.message_id=message_id.attribute_value
                  JOIN connector_runtime.gmail_mailbox_state_revisions message_state
                    ON message_state.tenant_id=message_head.tenant_id AND message_state.source_instance_id=message_head.source_instance_id
                   AND message_state.connector_installation_id=message_head.connector_installation_id
                   AND message_state.installation_generation=message_head.installation_generation
                   AND message_state.mailbox_address=message_head.mailbox_address AND message_state.message_id=message_head.message_id
                   AND message_state.history_id=message_head.history_id AND message_state.revision_digest=message_head.revision_digest
                  WHERE message_id.tenant_id=head.tenant_id AND message_id.source_instance_id=head.source_instance_id
                    AND message_id.document_key=head.document_key AND message_id.revision_key=head.current_revision_key
                    AND message_id.attribute_key='gmail_message_id'
                    AND message_state.lifecycle_state='active'
                    AND message_state.thread_id=thread_id.attribute_value
              )$body$;
BEGIN
    SELECT pg_get_functiondef('evidence.current_native_source_authority_valid(text,text)'::regprocedure) INTO definition;
    IF (length(definition)-length(replace(definition,marker,'')))/length(marker) <> 1 THEN
        RAISE EXCEPTION 'Gmail mailbox authority entry differs from approved contract';
    END IF;
    EXECUTE replace(definition,marker,replacement);
END
$migration$;
