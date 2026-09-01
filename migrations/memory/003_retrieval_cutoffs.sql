ALTER TABLE memory.propositions
    ADD COLUMN created_semantic_version bigint;

UPDATE memory.propositions AS proposition
SET created_semantic_version = created.semantic_version
FROM (
    SELECT action.tenant_id, action.created_proposition_id, min(commit.semantic_version) AS semantic_version
    FROM memory.memory_commit_actions AS action
    JOIN memory.memory_commits AS commit
      ON commit.tenant_id = action.tenant_id
     AND commit.commit_id = action.commit_id
    WHERE action.created_proposition_id IS NOT NULL
    GROUP BY action.tenant_id, action.created_proposition_id
) AS created
WHERE created.tenant_id = proposition.tenant_id
  AND created.created_proposition_id = proposition.proposition_id;

ALTER TABLE memory.propositions
    ALTER COLUMN created_semantic_version SET NOT NULL,
    ADD CHECK (created_semantic_version >= 1);

ALTER TABLE memory.proposition_evidence
    ADD COLUMN linked_semantic_version bigint;

UPDATE memory.proposition_evidence AS link
SET linked_semantic_version = CASE
    WHEN link.role = 'basis' THEN proposition.created_semantic_version
    ELSE versions.last_semantic_version
END
FROM memory.propositions AS proposition
JOIN memory.tenant_versions AS versions
  ON versions.tenant_id = proposition.tenant_id
WHERE proposition.tenant_id = link.tenant_id
  AND proposition.proposition_id = link.proposition_id;

ALTER TABLE memory.proposition_evidence
    ALTER COLUMN linked_semantic_version SET NOT NULL,
    ADD CHECK (linked_semantic_version >= 1);

ALTER TABLE memory.proposition_links
    ADD COLUMN created_semantic_version bigint;

UPDATE memory.proposition_links AS link
SET created_semantic_version = transition.semantic_version
FROM (
    SELECT action.tenant_id, action.target_proposition_id, action.created_proposition_id,
           min(commit.semantic_version) AS semantic_version
    FROM memory.memory_commit_actions AS action
    JOIN memory.memory_commits AS commit
      ON commit.tenant_id = action.tenant_id
     AND commit.commit_id = action.commit_id
    WHERE action.edit_kind = 'replace'
    GROUP BY action.tenant_id, action.target_proposition_id, action.created_proposition_id
) AS transition
WHERE transition.tenant_id = link.tenant_id
  AND transition.target_proposition_id = link.predecessor_id
  AND transition.created_proposition_id = link.successor_id;

ALTER TABLE memory.proposition_links
    ALTER COLUMN created_semantic_version SET NOT NULL,
    ADD CHECK (created_semantic_version >= 1);

ALTER TABLE memory.proposition_retirements
    ADD COLUMN retired_semantic_version bigint;

UPDATE memory.proposition_retirements AS retirement
SET retired_semantic_version = transition.semantic_version
FROM (
    SELECT action.tenant_id, action.target_proposition_id,
           min(commit.semantic_version) AS semantic_version
    FROM memory.memory_commit_actions AS action
    JOIN memory.memory_commits AS commit
      ON commit.tenant_id = action.tenant_id
     AND commit.commit_id = action.commit_id
    WHERE action.edit_kind = 'retire'
    GROUP BY action.tenant_id, action.target_proposition_id
) AS transition
WHERE transition.tenant_id = retirement.tenant_id
  AND transition.target_proposition_id = retirement.proposition_id;

ALTER TABLE memory.proposition_retirements
    ALTER COLUMN retired_semantic_version SET NOT NULL,
    ADD CHECK (retired_semantic_version >= 1);

CREATE INDEX memory_propositions_created_cutoff_idx
    ON memory.propositions (tenant_id, created_semantic_version, proposition_id);

COMMENT ON COLUMN memory.propositions.created_semantic_version IS
    'Canonical semantic cutoff at which the Proposition first became visible';
