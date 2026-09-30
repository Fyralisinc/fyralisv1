-- Current identity decisions use an Evidence-local key instead of a text position.
-- Historical mention-bound decisions and their receipts remain readable.
ALTER TABLE objects.evidence_binding_decisions
    ADD COLUMN decision_key text,
    ADD COLUMN subject text;
ALTER TABLE objects.evidence_binding_decisions
    ALTER COLUMN mention_text DROP NOT NULL,
    ALTER COLUMN mention_start DROP NOT NULL,
    ALTER COLUMN mention_end DROP NOT NULL;
ALTER TABLE objects.evidence_binding_decisions
    ADD CONSTRAINT evidence_binding_decision_anchor_kind CHECK (
        (decision_key IS NULL AND subject IS NULL AND mention_text IS NOT NULL
         AND mention_start IS NOT NULL AND mention_end IS NOT NULL)
        OR
        (decision_key IS NOT NULL AND length(btrim(decision_key)) > 0
         AND subject IS NOT NULL AND length(btrim(subject)) > 0
         AND mention_text IS NULL AND mention_start IS NULL AND mention_end IS NULL)
    );

ALTER TABLE objects.current_evidence_bindings
    ADD COLUMN decision_key text;
ALTER TABLE objects.current_evidence_bindings
    DROP CONSTRAINT current_evidence_bindings_pkey;
ALTER TABLE objects.current_evidence_bindings
    ALTER COLUMN mention_start DROP NOT NULL,
    ALTER COLUMN mention_end DROP NOT NULL;
ALTER TABLE objects.current_evidence_bindings
    ADD CONSTRAINT current_evidence_bindings_anchor_kind CHECK (
        (decision_key IS NULL AND mention_start IS NOT NULL AND mention_end IS NOT NULL)
        OR
        (decision_key IS NOT NULL AND length(btrim(decision_key)) > 0
         AND mention_start IS NULL AND mention_end IS NULL)
    );
CREATE UNIQUE INDEX current_evidence_bindings_mention_key
    ON objects.current_evidence_bindings (tenant_id, evidence_id, mention_start, mention_end)
    WHERE decision_key IS NULL;
CREATE UNIQUE INDEX current_evidence_bindings_decision_key
    ON objects.current_evidence_bindings (tenant_id, evidence_id, decision_key)
    WHERE decision_key IS NOT NULL;

ALTER TABLE objects.evidence_object_postings
    ALTER COLUMN mention_start DROP NOT NULL,
    ALTER COLUMN mention_end DROP NOT NULL;
