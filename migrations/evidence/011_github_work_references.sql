-- Index the referenced work independently of a URL's spelling in the prose.
CREATE FUNCTION evidence.github_work_reference_keys(original text)
RETURNS text[]
LANGUAGE sql IMMUTABLE STRICT PARALLEL SAFE
RETURN ARRAY(
    SELECT DISTINCT key
    FROM regexp_matches(
        original,
        'https?://(?:www\.)?github\.com/([a-z0-9_.-]+/[a-z0-9_.-]+)/(pull|issues)/([1-9][0-9]{0,11})(?![a-z0-9_-])',
        'gi'
    ) AS link(parts)
    CROSS JOIN LATERAL unnest(ARRAY[
        lower(parts[1]) || '/' || lower(parts[2]) || '/' || parts[3],
        lower(parts[2]) || '/' || parts[3]
    ]) AS ref(key)
    ORDER BY key
);

CREATE INDEX evidence_items_github_work_reference_idx
    ON evidence.items USING gin (
        evidence.github_work_reference_keys(content || E'\n' || source_locator)
    );
