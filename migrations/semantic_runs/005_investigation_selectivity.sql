ALTER TABLE semantic_runs.investigations
    ADD COLUMN frontier_contract_version smallint NOT NULL DEFAULT 1
        CHECK (frontier_contract_version IN (1, 2)),
    ADD COLUMN materiality text,
    ADD COLUMN resolution_need text,
    ADD COLUMN focus_object_ids text[] NOT NULL DEFAULT '{}',
    ADD COLUMN working_state text,
    ADD COLUMN next_needed text,
    ADD COLUMN state_evidence_ids text[] NOT NULL DEFAULT '{}',
    ADD COLUMN progress_count integer NOT NULL DEFAULT 0 CHECK (progress_count >= 0),
    ADD COLUMN no_progress_count integer NOT NULL DEFAULT 0 CHECK (no_progress_count >= 0),
    ADD COLUMN last_progress_evidence_sequence bigint
        CHECK (last_progress_evidence_sequence >= 1),
    ADD COLUMN resolution_search_document tsvector GENERATED ALWAYS AS (
        to_tsvector('simple', coalesce(resolution_need, ''))
    ) STORED;

ALTER TABLE semantic_runs.investigations
    ADD CONSTRAINT semantic_investigations_v2_complete CHECK (
        frontier_contract_version = 1
        OR (
            length(btrim(materiality)) BETWEEN 1 AND 1000
            AND length(btrim(resolution_need)) BETWEEN 1 AND 2000
            AND cardinality(focus_object_ids) >= 1
        )
    ),
    ADD CONSTRAINT semantic_investigations_working_state_complete CHECK (
        (working_state IS NULL AND next_needed IS NULL)
        OR (
            length(btrim(working_state)) BETWEEN 1 AND 2000
            AND length(btrim(next_needed)) BETWEEN 1 AND 2000
        )
    );

CREATE INDEX semantic_investigations_v2_resolution_search
    ON semantic_runs.investigations USING gin (resolution_search_document)
    WHERE status = 'open' AND frontier_contract_version = 2;

COMMENT ON COLUMN semantic_runs.investigations.frontier_contract_version IS
    'Version 2 requires materiality, resolution need and trusted focus Objects';
COMMENT ON COLUMN semantic_runs.investigations.working_state IS
    'Noncanonical provisional case summary; never Proposition or answer authority';
COMMENT ON COLUMN semantic_runs.investigations.state_evidence_ids IS
    'Visible Evidence references used to justify the current noncanonical working state';
