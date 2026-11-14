-- Full regular-file metadata remains inventoried even when content is not acquired.
ALTER TABLE retrieval.github_code_files ADD COLUMN exclusion_reason text
    CHECK (exclusion_reason IS NULL OR exclusion_reason = 'file_too_large');
ALTER TABLE retrieval.github_code_files ADD CONSTRAINT github_code_file_coverage_size CHECK (
    (exclusion_reason IS NULL AND byte_size <= 1000000)
    OR (exclusion_reason IS NOT NULL AND exclusion_reason = 'file_too_large' AND byte_size > 1000000)
);
