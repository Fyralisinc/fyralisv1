ALTER TABLE semantic_runs.investigations
    ADD COLUMN state_access_compartments text[] NOT NULL DEFAULT '{}';

UPDATE semantic_runs.investigations AS inquiry
SET state_access_compartments = ARRAY(
    SELECT DISTINCT compartment
    FROM evidence.items AS evidence,
         unnest(evidence.access_compartments) AS compartment
    WHERE evidence.tenant_id = inquiry.tenant_id
      AND evidence.evidence_id = ANY(inquiry.state_evidence_ids)
    ORDER BY compartment
);

COMMENT ON COLUMN semantic_runs.investigations.state_access_compartments IS
    'Monotonic restrictions derived from continuation and settlement Evidence; combined with immutable opening access on every principal-facing read';
