-- Attribution preserves the author association without asserting referent equality.
-- Historical decisions are immutable; no inference from free-text reasons is backfilled.
ALTER TABLE objects.evidence_binding_decisions
    DROP CONSTRAINT evidence_binding_decisions_resolution_kind_check;
ALTER TABLE objects.evidence_binding_decisions
    ADD CONSTRAINT evidence_binding_decisions_resolution_kind_check
    CHECK (resolution_kind IN ('resolved', 'ambiguous', 'unresolved', 'attributed'));
