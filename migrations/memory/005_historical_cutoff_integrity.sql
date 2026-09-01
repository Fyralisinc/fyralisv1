DO $$
BEGIN
    IF EXISTS (
        SELECT 1
        FROM memory.proposition_evidence AS link
        WHERE link.role = 'corroborates'
          AND NOT EXISTS (
              SELECT 1
              FROM memory.memory_commit_actions AS action
              JOIN memory.memory_commits AS commit
                ON commit.tenant_id = action.tenant_id
               AND commit.commit_id = action.commit_id
              WHERE action.tenant_id = link.tenant_id
                AND action.target_proposition_id = link.proposition_id
                AND action.edit_kind = 'support'
                AND commit.committed_at = link.linked_at
          )
    ) OR EXISTS (
        -- Multiple Support commits may share a timestamp. They are safe only when existing
        -- versioned rows account for every durable commit and every row names a candidate commit.
        WITH groups AS (
            SELECT link.tenant_id, link.proposition_id, link.linked_at,
                   count(DISTINCT link.linked_semantic_version) AS stored_count,
                   (
                       SELECT count(DISTINCT candidate_commit.semantic_version)
                       FROM memory.memory_commit_actions AS candidate_action
                       JOIN memory.memory_commits AS candidate_commit
                         ON candidate_commit.tenant_id = candidate_action.tenant_id
                        AND candidate_commit.commit_id = candidate_action.commit_id
                       WHERE candidate_action.tenant_id = link.tenant_id
                         AND candidate_action.target_proposition_id = link.proposition_id
                         AND candidate_action.edit_kind = 'support'
                         AND candidate_commit.committed_at = link.linked_at
                   ) AS candidate_count,
                   bool_and(
                       EXISTS (
                           SELECT 1
                           FROM memory.memory_commit_actions AS matching_action
                           JOIN memory.memory_commits AS matching_commit
                             ON matching_commit.tenant_id = matching_action.tenant_id
                            AND matching_commit.commit_id = matching_action.commit_id
                           WHERE matching_action.tenant_id = link.tenant_id
                             AND matching_action.target_proposition_id = link.proposition_id
                             AND matching_action.edit_kind = 'support'
                             AND matching_commit.committed_at = link.linked_at
                             AND matching_commit.semantic_version =
                                 link.linked_semantic_version
                       )
                   ) AS every_link_matches
            FROM memory.proposition_evidence AS link
            WHERE link.role = 'corroborates'
            GROUP BY link.tenant_id, link.proposition_id, link.linked_at
        )
        SELECT 1
        FROM groups
        WHERE candidate_count > 1
          AND (NOT every_link_matches OR stored_count <> candidate_count)
    ) THEN
        RAISE EXCEPTION
            'cannot reconstruct a corroborating Evidence historical cutoff from durable commits';
    END IF;
END
$$;

WITH uniquely_reconstructed AS (
    SELECT link.tenant_id, link.proposition_id, link.linked_at,
           min(commit.semantic_version) AS semantic_version
    FROM memory.proposition_evidence AS link
    JOIN memory.memory_commit_actions AS action
      ON action.tenant_id = link.tenant_id
     AND action.target_proposition_id = link.proposition_id
     AND action.edit_kind = 'support'
    JOIN memory.memory_commits AS commit
      ON commit.tenant_id = action.tenant_id
     AND commit.commit_id = action.commit_id
     AND commit.committed_at = link.linked_at
    WHERE link.role = 'corroborates'
    GROUP BY link.tenant_id, link.proposition_id, link.linked_at
    HAVING count(DISTINCT commit.semantic_version) = 1
)
UPDATE memory.proposition_evidence AS link
SET linked_semantic_version = reconstructed.semantic_version
FROM uniquely_reconstructed AS reconstructed
WHERE reconstructed.tenant_id = link.tenant_id
  AND reconstructed.proposition_id = link.proposition_id
  AND reconstructed.linked_at = link.linked_at
  AND link.role = 'corroborates';

COMMENT ON COLUMN memory.proposition_evidence.linked_semantic_version IS
    'Durable commit version at which this Evidence link first became visible';
