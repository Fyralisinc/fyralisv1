ALTER TABLE entity_resolution.extraction_receipts
    ADD COLUMN diagnostics_json jsonb NOT NULL DEFAULT '[]'::jsonb
    CHECK (jsonb_typeof(diagnostics_json) = 'array');

COMMENT ON COLUMN entity_resolution.extraction_receipts.diagnostics_json IS
    'Bounded versioned extraction diagnostics; never canonical identity authority';
