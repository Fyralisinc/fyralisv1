-- Explicit operator identity corrections reuse append-only merge lineage. Original Objects,
-- historical snapshots, and ordinary same-kind merge semantics remain unchanged.
ALTER TABLE objects.object_merges ADD COLUMN correction_support jsonb
    CHECK (correction_support IS NULL OR jsonb_typeof(correction_support) = 'object');
