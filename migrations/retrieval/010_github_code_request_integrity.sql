-- 009 is retained after local deployment. SQL CHECK must reject partial receipts,
-- rather than allow UNKNOWN when one of the custody fields is NULL.
ALTER TABLE retrieval.github_code_requests DROP CONSTRAINT github_code_requests_check;
ALTER TABLE retrieval.github_code_requests ADD CONSTRAINT github_code_requests_check CHECK (
    (object_key IS NULL AND content_digest IS NULL AND completed_at IS NULL)
    OR
    (object_key IS NOT NULL AND content_digest IS NOT NULL AND completed_at IS NOT NULL
        AND object_key ~ '^raw/v3/[a-f0-9]{64}$'
        AND content_digest ~ '^[a-f0-9]{64}$')
);
