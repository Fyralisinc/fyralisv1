"""Frozen pre-repair lexical SQL oracle: protects ranking and membership independently."""

from fyralis.semantic_loop.object_states import (
    MAX_QUESTION_STATE_ENTRIES,
    _question_state_phrases,
    _question_state_tsquery,
)
from fyralis.semantic_loop.question_intent import recent_company_question, state_retrieval_question


def original_rows(
    cursor,
    tenant_id,
    principal,
    snapshot,
    question,
    seed_object_ids=(),
    candidate_entry_version_ids=(),
):
    question = state_retrieval_question(question)
    recent_company = recent_company_question(question)
    tsquery = _question_state_tsquery(question)
    question_phrases = _question_state_phrases(question)
    cursor.execute(
        r"""
        WITH identity_objects AS MATERIALIZED (
            SELECT object.*, objects.native_identity_display_name(
                object.tenant_id,object.object_id,%s,%s,%s) AS display_name
            FROM objects.objects object WHERE object.tenant_id=%s
              AND object.created_registry_version<=%s
        ), named_objects AS (
            SELECT object.object_id
            FROM identity_objects AS object
            WHERE object.tenant_id = %s
              AND object.created_registry_version <= %s
              AND CASE WHEN object.display_name=object.canonical_name
                  THEN object.normalized_name
                  ELSE lower(regexp_replace(btrim(object.display_name),'\s+',' ','g'))
                  END = ANY(%s::text[])
              AND objects.identity_visible(object.tenant_id,object.object_id,%s,%s::text[])
            UNION
            SELECT alias.object_id
            FROM objects.object_aliases AS alias
            WHERE alias.tenant_id = %s
              AND alias.created_registry_version <= %s
              AND alias.normalized_alias = ANY(%s::text[])
              AND objects.identity_alias_visible(
                  alias.tenant_id,alias.object_id,alias.normalized_alias,%s,%s::text[])
        ), latest AS (
            SELECT DISTINCT ON (effect.access_scope_digest, effect.object_id) effect.*
            FROM semantic_runs.object_local_state_effects AS effect
            WHERE effect.tenant_id = %s
              AND effect.created_at <= %s
              AND effect.state_contract_version = 2
              AND effect.object_version <= %s
            ORDER BY effect.access_scope_digest, effect.object_id,
                     effect.state_version DESC
        ), active_memberships AS MATERIALIZED (
            SELECT latest.tenant_id, latest.effect_id, membership.entry_version_id
            FROM latest
            JOIN LATERAL unnest(latest.active_entry_version_ids)
                 AS membership(entry_version_id) ON TRUE
        ), candidates AS (
            SELECT latest.*,
                   object.object_kind,
                   object.object_version AS target_object_version,
                   object.display_name AS canonical_name,
                   aliases.aliases AS object_aliases,
                   entry.entry_id AS candidate_entry_id,
                   entry.entry_version_id AS candidate_entry_version_id,
                   CASE WHEN %s THEN (
                       SELECT max(coalesce(e.source_updated_at, e.source_created_at))
                       FROM evidence.items e
                       WHERE e.tenant_id = entry.tenant_id
                         AND e.evidence_id = ANY(entry.basis_evidence_ids)
                         AND NOT EXISTS (
                             SELECT 1 FROM jsonb_array_elements(e.attributes) AS flag
                             WHERE flag->>0 = 'quality.ambiguous_event_time'
                               AND lower(flag->>1) IN ('1', 'true', 'yes')
                         )
                   ) END AS source_time,
                   latest.object_id = ANY(%s::text[]) AS seeded,
                   latest.object_id IN (SELECT object_id FROM named_objects) AS named,
                   ts_rank_cd(
                       to_tsvector('english', entry.dimension),
                       CASE WHEN %s = '' THEN NULL::tsquery
                            ELSE to_tsquery('english', %s) END
                   ) AS dimension_rank,
                   ts_rank_cd(
                       to_tsvector(
                           'english',
                           concat_ws(
                               ' ',
                               object.display_name,
                               aliases.aliases,
                               entry.dimension,
                               entry.statement
                           )
                       ),
                       CASE
                           WHEN %s = '' THEN NULL::tsquery
                           ELSE to_tsquery('english', %s)
                       END
                   ) AS lexical_rank
            FROM latest
            JOIN active_memberships AS membership
              ON membership.tenant_id = latest.tenant_id
             AND membership.effect_id = latest.effect_id
            JOIN semantic_runs.object_local_state_entry_versions AS entry
              ON entry.tenant_id = latest.tenant_id
             AND entry.entry_version_id = membership.entry_version_id
            JOIN identity_objects AS object
              ON object.tenant_id = latest.tenant_id
             AND object.object_id = latest.object_id
            LEFT JOIN LATERAL (
                SELECT array_agg(
                    alias.alias ORDER BY alias.normalized_alias
                ) AS aliases
                FROM objects.object_aliases AS alias
                WHERE alias.tenant_id = object.tenant_id
                  AND alias.object_id = object.object_id
                  AND alias.created_registry_version <= %s
                  AND objects.identity_alias_visible(
                      alias.tenant_id,alias.object_id,alias.normalized_alias,%s,%s::text[])
            ) AS aliases ON TRUE
            WHERE objects.identity_visible(object.tenant_id,object.object_id,%s,%s::text[])
              AND entry.dimension IS NOT NULL
              AND entry.statement IS NOT NULL
              AND (
                  %s OR entry.entry_version_id=ANY(%s)
                  OR latest.object_id = ANY(%s::text[])
                  OR latest.object_id IN (SELECT object_id FROM named_objects)
                  OR entry.grounded_object_ids && ARRAY(SELECT object_id FROM named_objects)
                  OR entry.contextual_object_ids &&
                     ARRAY(SELECT object_id FROM named_objects)
                  OR (
                      %s <> ''
                      AND to_tsvector(
                          'english',
                          concat_ws(
                              ' ',
                              object.display_name,
                              aliases.aliases,
                              entry.dimension,
                              entry.statement
                          )
                      ) @@ to_tsquery('english', %s)
                  )
              )
        )
        SELECT *
        FROM candidates
        ORDER BY source_time DESC NULLS LAST,
                 array_position(%s::text[],candidate_entry_version_id) ASC NULLS LAST,
                 named DESC, seeded DESC,
                 lexical_rank DESC, dimension_rank DESC,
                 created_at DESC, access_scope_digest,
                 object_id, candidate_entry_id
        LIMIT %s
        """,
        (
            str(principal.principal_id),
            sorted(principal.compartments),
            snapshot.evidence_cutoff_sequence,
            str(tenant_id),
            snapshot.object_cutoff_version,
            str(tenant_id),
            snapshot.object_cutoff_version,
            list(question_phrases),
            str(principal.principal_id),
            sorted(principal.compartments),
            str(tenant_id),
            snapshot.object_cutoff_version,
            list(question_phrases),
            str(principal.principal_id),
            sorted(principal.compartments),
            str(tenant_id),
            snapshot.frozen_at,
            snapshot.object_cutoff_version,
            recent_company,
            [str(item) for item in seed_object_ids],
            tsquery,
            tsquery,
            tsquery,
            tsquery,
            snapshot.object_cutoff_version,
            str(principal.principal_id),
            sorted(principal.compartments),
            str(principal.principal_id),
            sorted(principal.compartments),
            recent_company,
            list(candidate_entry_version_ids),
            [str(item) for item in seed_object_ids],
            tsquery,
            tsquery,
            list(candidate_entry_version_ids),
            MAX_QUESTION_STATE_ENTRIES * 4,
        ),
    )
    return cursor.fetchall()
