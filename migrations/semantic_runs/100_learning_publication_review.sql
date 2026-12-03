-- Publication admission may need a new decision after immutable research acknowledgement.
-- This journal is independent of the pre-ack repair_journal and contains no rewritten research.
ALTER TABLE semantic_runs.attempts ADD COLUMN publication_review jsonb;
ALTER TABLE semantic_runs.attempts ADD CONSTRAINT learning_publication_review_shape CHECK (
    (publication_review IS NULL OR (
        jsonb_typeof(publication_review)='object'
        AND publication_review->>'version'='1'
        AND publication_review->>'status' IN ('pending','inflight','completed','failed')
        AND publication_review ? 'research_digest'
        AND publication_review ? 'request_json'
        AND publication_review ? 'request_digest'
    )) IS TRUE
);
