ALTER TABLE semantic_runs.searches
    ADD COLUMN replay_payload_version integer,
    ADD COLUMN replay_payload jsonb,
    ADD COLUMN tool_result_digest char(64),
    ADD COLUMN elapsed_milliseconds integer;

ALTER TABLE semantic_runs.searches
    ADD CONSTRAINT searches_replay_payload_shape CHECK (
        (replay_payload_version IS NULL AND replay_payload IS NULL
         AND tool_result_digest IS NULL AND elapsed_milliseconds IS NULL)
        OR
        (replay_payload_version = 1 AND replay_payload IS NOT NULL
         AND tool_result_digest IS NOT NULL
         AND elapsed_milliseconds IS NOT NULL AND elapsed_milliseconds >= 0)
    );

COMMENT ON COLUMN semantic_runs.searches.replay_payload IS
    'Content-free canonical reference recipe for exact access-checked inline Search replay';
COMMENT ON COLUMN semantic_runs.searches.tool_result_digest IS
    'Digest of the compact model-visible inline Search result';
COMMENT ON COLUMN semantic_runs.searches.elapsed_milliseconds IS
    'Elapsed time of the trusted Search execution, excluding provider reasoning';
