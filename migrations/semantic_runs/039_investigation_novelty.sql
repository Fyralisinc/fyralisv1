-- Supersession preserves unanswered uncertainty and immutable opening/reuse receipts.
ALTER TABLE semantic_runs.investigations
    DROP CONSTRAINT investigations_status_check;
ALTER TABLE semantic_runs.investigations
    ADD CONSTRAINT investigations_status_check
    CHECK (status IN ('open', 'resolved', 'rejected', 'expired', 'superseded')),
    ADD COLUMN superseded_by_investigation_id text,
    ADD CONSTRAINT investigation_supersession_target FOREIGN KEY
        (tenant_id, superseded_by_investigation_id)
        REFERENCES semantic_runs.investigations (tenant_id, investigation_id),
    ADD CONSTRAINT investigation_supersession_lifecycle CHECK (
        (status = 'superseded') = (superseded_by_investigation_id IS NOT NULL)
        AND investigation_id IS DISTINCT FROM superseded_by_investigation_id
    );

CREATE TABLE semantic_runs.investigation_opening_admissions (
    tenant_id text NOT NULL,
    semantic_run_id text NOT NULL,
    effect_ordinal integer NOT NULL CHECK (effect_ordinal >= 1),
    effect_digest text NOT NULL,
    investigation_id text NOT NULL,
    disposition text NOT NULL CHECK (disposition IN ('opened', 'reused')),
    PRIMARY KEY (tenant_id, semantic_run_id, effect_ordinal),
    FOREIGN KEY (tenant_id, semantic_run_id)
      REFERENCES semantic_runs.runs (tenant_id, semantic_run_id),
    FOREIGN KEY (tenant_id, investigation_id)
      REFERENCES semantic_runs.investigations (tenant_id, investigation_id)
);
