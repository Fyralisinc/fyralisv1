-- Preserve the original one-per-Evidence intake route; explicit recovery gets a linked route.
ALTER TABLE evidence.route_outbox
    ADD COLUMN reassessment_of_event_id text,
    ADD COLUMN reassessment_command_id text,
    ADD CONSTRAINT route_reassessment_origin_fk
        FOREIGN KEY (tenant_id, reassessment_of_event_id)
        REFERENCES evidence.route_outbox (tenant_id, event_id),
    ADD CONSTRAINT route_reassessment_pair_check CHECK (
        (reassessment_of_event_id IS NULL) = (reassessment_command_id IS NULL)
    ),
    DROP CONSTRAINT route_outbox_tenant_id_evidence_id_key;

CREATE UNIQUE INDEX route_outbox_original_evidence_idx
    ON evidence.route_outbox (tenant_id, evidence_id)
    WHERE reassessment_of_event_id IS NULL;
CREATE UNIQUE INDEX route_outbox_reassessment_command_idx
    ON evidence.route_outbox (tenant_id, reassessment_command_id, evidence_id)
    WHERE reassessment_command_id IS NOT NULL;
