"""Fixed PostgreSQL handlers for deterministic Retrieval programs."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from fyralis.foundation import PrincipalContext, RunHandle, TenantId
from fyralis.retrieval._object_scope import ObjectConstraintScope
from fyralis.retrieval.algebra import (
    CandidateDomain,
    RetrievalPathway,
    RetrievalProgram,
)
from fyralis.retrieval.fusion import CandidateKey, CandidateReceipt, CandidateStableTieKey
from fyralis.retrieval.query import TimeRole
from fyralis.retrieval.types import RetrievalSnapshot

_LEXICAL_TOKEN = re.compile(r"[^\W_]+", re.UNICODE)
_OPAQUE_LEXICAL_TOKEN = re.compile(r"(?:[a-f0-9]{8,}|[a-z]\d[a-z0-9]{6,})", re.IGNORECASE)
_FOCUS_ISO_DATE = (
    r"\d{4}-\d{2}-\d{2}"
    r"(?:[T ]\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:\d{2})?)?"
)
_EVIDENCE_TIME_CLAUSE = re.compile(
    r"\b(?:(?:sources?|evidence|last)\s+)?"
    r"(?:publish(?:ed)?|created|creation time|updated|update time|modified|recorded|stored|"
    r"publication time|time)\s+"
    rf"(?:(?:between\s+{_FOCUS_ISO_DATE}\s+and\s+{_FOCUS_ISO_DATE})|"
    rf"(?:from\s+{_FOCUS_ISO_DATE}\s+to\s+{_FOCUS_ISO_DATE})|"
    rf"(?:(?:(?:on|at|before|after)\s+)?{_FOCUS_ISO_DATE})|"
    r"(?:(?:in\s+)?the\s+last\s+\d{1,3}\s+days?))",
    re.IGNORECASE,
)
_LEXICAL_STOP_WORDS = frozenset(
    {
        "a",
        "about",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "by",
        "did",
        "do",
        "does",
        "for",
        "from",
        "how",
        "in",
        "is",
        "it",
        "of",
        "on",
        "or",
        "say",
        "says",
        "the",
        "to",
        "was",
        "were",
        "what",
        "when",
        "where",
        "which",
        "who",
        "why",
        "with",
        "author",
        "channel",
        "content",
        "fireflies",
        "id",
        "jira",
        "message",
        "metadata",
        "notion",
        "record",
        "slack",
        "source",
        "thread",
        "timestamp",
        "url",
        "user",
    }
)

MAX_LEXICAL_SECTIONS_PER_DOCUMENT = 3
DOCUMENT_SECTION_CAP_OMISSION = "per-document section cap applied"
DOCUMENT_TITLE_NAVIGATION_OMISSION = "document title navigation returned one representative section"
OBJECT_CANDIDATE_WORK_CAP_OMISSION = "bounded Object posting window omitted older candidates"


@dataclass(frozen=True)
class ProgramExecution:
    program_id: str
    pathway: RetrievalPathway
    receipts: tuple[CandidateReceipt, ...]
    unavailable: bool = False
    omissions: tuple[str, ...] = ()


def execute_canonical_program(
    cursor: Any,
    tenant_id: TenantId,
    principal: PrincipalContext,
    snapshot: RetrievalSnapshot,
    program: RetrievalProgram,
    *,
    exact_ids: dict[RunHandle, str],
    object_scope: ObjectConstraintScope,
    max_candidates: int,
) -> ProgramExecution:
    """Execute one trusted typed program; model text is always a SQL parameter."""

    if not 1 <= max_candidates <= 200:
        raise ValueError("program candidate limit must be between 1 and 200")
    if program.short_circuits:
        return ProgramExecution(program.program_id, program.pathway, ())
    if program.pathway == RetrievalPathway.VECTOR:
        return ProgramExecution(
            program.program_id,
            program.pathway,
            (),
            unavailable=True,
            omissions=("vector program requires the pinned candidate backend",),
        )
    if program.candidate_domain == CandidateDomain.EVIDENCE:
        rows, query_omissions = _evidence_rows(
            cursor,
            tenant_id,
            principal,
            snapshot,
            program,
            exact_ids=exact_ids,
            object_scope=object_scope,
            max_candidates=max_candidates,
        )
    else:
        rows = _proposition_rows(
            cursor,
            tenant_id,
            principal,
            snapshot,
            program,
            exact_ids=exact_ids,
            object_scope=object_scope,
            max_candidates=max_candidates,
        )
        query_omissions = ()
    receipts = tuple(
        CandidateReceipt(
            need_id=program.need_id,
            program_id=program.program_id,
            pathway=program.pathway,
            candidate=CandidateKey(
                program.candidate_domain,
                str(
                    row[
                        "evidence_id"
                        if program.candidate_domain == CandidateDomain.EVIDENCE
                        else "proposition_id"
                    ]
                ),
            ),
            rank=rank,
            stable_tie_key=_stable_tie_key(program.candidate_domain, row),
            feature_codes=tuple(
                dict.fromkeys(
                    (
                        program.pathway.value,
                        program.relaxation.value,
                        *(
                            (row["document_match_kind"],)
                            if row.get("document_match_kind") is not None
                            else ()
                        ),
                    )
                )
            ),
        )
        for rank, row in enumerate(rows, start=1)
    )
    omissions = list(query_omissions)
    if any(row.get("document_match_count", 0) > MAX_LEXICAL_SECTIONS_PER_DOCUMENT for row in rows):
        omissions.append(DOCUMENT_SECTION_CAP_OMISSION)
    if any(row.get("document_match_kind") == "document_title_navigation" for row in rows):
        omissions.append(DOCUMENT_TITLE_NAVIGATION_OMISSION)
    return ProgramExecution(
        program.program_id,
        program.pathway,
        receipts,
        omissions=tuple(omissions),
    )


def _evidence_rows(
    cursor: Any,
    tenant_id: TenantId,
    principal: PrincipalContext,
    snapshot: RetrievalSnapshot,
    program: RetrievalProgram,
    *,
    exact_ids: dict[RunHandle, str],
    object_scope: ObjectConstraintScope,
    max_candidates: int,
) -> tuple[list[Any], tuple[str, ...]]:
    required_objects = tuple(dict.fromkeys((*program.hard_object_ids, *program.soft_object_ids)))
    required_sources = tuple(dict.fromkeys((*program.hard_source_ids, *program.soft_source_ids)))
    exact = tuple(exact_ids[handle] for handle in program.exact_handles if handle in exact_ids)
    if program.pathway == RetrievalPathway.EXACT and not exact:
        return [], ()
    where = [
        "item.tenant_id = %s",
        "item.evidence_sequence <= %s",
        "item.access_compartments <@ %s::text[]",
    ]
    parameters: list[object] = [
        str(tenant_id),
        snapshot.evidence_cutoff_sequence,
        sorted(principal.compartments),
    ]
    if program.pathway != RetrievalPathway.LEXICAL:
        where.append(
            "CASE WHEN NOT EXISTS ("
            "SELECT 1 FROM evidence.document_revision_sections AS document_section "
            "WHERE document_section.tenant_id=item.tenant_id "
            "AND document_section.evidence_id=item.evidence_id"
            ") THEN true ELSE evidence.document_evidence_visible_at("
            "item.tenant_id, item.evidence_id, %s, %s::text[], %s, %s) END"
        )
        parameters.extend(
            (
                str(principal.principal_id),
                sorted(principal.compartments),
                snapshot.document_catalog_version,
                snapshot.document_entitlement_version,
            )
        )
    if program.pathway == RetrievalPathway.EXACT and exact:
        where.append("item.evidence_id = ANY(%s::text[])")
        parameters.append(list(exact))
    if required_sources:
        where.append("item.source_instance_id = ANY(%s::text[])")
        parameters.append(list(required_sources))
    if program.hard_actor_locators:
        where.append("item.author_locator = ANY(%s::text[])")
        parameters.append(list(program.hard_actor_locators))
    if program.descriptor_text is not None:
        where.append(
            """
            EXISTS (
                SELECT 1 FROM evidence.source_descriptors AS descriptor
                WHERE descriptor.tenant_id = item.tenant_id
                  AND descriptor.source_instance_id = item.source_instance_id
                  AND descriptor.descriptor_version = item.source_descriptor_version
                  AND to_tsvector(
                      'simple',
                      descriptor.source_type || ' ' || descriptor.semantic_role || ' ' ||
                      descriptor.authority_notes || ' ' || descriptor.freshness_notes
                  ) @@ plainto_tsquery('simple', %s)
            )
            """
        )
        parameters.append(program.descriptor_text)
    _append_time(where, parameters, program)
    if required_objects:
        object_evidence_ids, object_window_truncated = _bounded_object_evidence_ids(
            cursor,
            tenant_id,
            principal,
            snapshot,
            object_scope,
            required_objects,
            max_candidates=max_candidates,
        )
        object_omissions = (OBJECT_CANDIDATE_WORK_CAP_OMISSION,) if object_window_truncated else ()
        if not object_evidence_ids:
            return [], object_omissions
        where.append("item.evidence_id = ANY(%s::text[])")
        parameters.append([str(item) for item in object_evidence_ids])
    else:
        object_omissions = ()
    if program.pathway == RetrievalPathway.LEXICAL:
        if program.full_text is None:
            raise ValueError("lexical Retrieval program requires full text")
        lexical_query = _lexical_websearch_query(program.full_text)
        return (
            _lexical_evidence_rows(
                cursor,
                tenant_id,
                principal,
                snapshot,
                where=where,
                parameters=parameters,
                lexical_query=lexical_query,
                question=program.full_text,
                focus_query=_lexical_focus_query(
                    program.full_text, has_time_constraint=bool(program.time_constraints)
                ),
                max_candidates=max_candidates,
            ),
            object_omissions,
        )
    elif program.pathway == RetrievalPathway.REVISION:
        where.append(
            "(item.predecessor_revision_key IS NOT NULL OR item.revision_order IS NOT NULL)"
        )
        if exact:
            where.append(
                """
                EXISTS (
                    SELECT 1 FROM evidence.items AS seed
                    WHERE seed.tenant_id = item.tenant_id
                      AND seed.evidence_id = ANY(%s::text[])
                      AND seed.source_instance_id = item.source_instance_id
                      AND seed.source_item_key = item.source_item_key
                )
                """
            )
            parameters.append(list(exact))
        order = _EVIDENCE_STABLE_ORDER
    elif program.pathway == RetrievalPathway.PROVENANCE:
        provenance_filter = (
            "EXISTS (SELECT 1 FROM memory.proposition_evidence AS link "
            "WHERE link.tenant_id = item.tenant_id AND link.evidence_id = item.evidence_id "
            "AND link.linked_semantic_version <= %s"
        )
        parameters.append(snapshot.semantic_cutoff_version)
        if exact:
            provenance_filter += " AND link.proposition_id = ANY(%s::text[])"
            parameters.append(list(exact))
        where.append(provenance_filter + ")")
        order = _EVIDENCE_STABLE_ORDER
    else:
        order = _EVIDENCE_STABLE_ORDER
    parameters.append(max_candidates)
    cursor.execute(
        f"""
        SELECT item.evidence_id,
               item.evidence_sequence,
               item.source_instance_id,
               item.source_item_key,
               item.revision_key
        FROM evidence.items AS item
        WHERE {" AND ".join(where)}
        ORDER BY {order}
        LIMIT %s
        """,
        tuple(parameters),
    )
    return list(cursor.fetchall()), object_omissions


def _bounded_object_evidence_ids(
    cursor: Any,
    tenant_id: TenantId,
    principal: PrincipalContext,
    snapshot: RetrievalSnapshot,
    object_scope: ObjectConstraintScope,
    required_objects: tuple[str, ...],
    *,
    max_candidates: int,
) -> tuple[tuple[str, ...], bool]:
    """Choose one bounded Object anchor, then verify other groups by Evidence ID."""

    work_limit = min(400, max(80, max_candidates * 4))
    groups = object_scope.groups_for(required_objects)
    if not groups:
        return (), False
    probe_limit = max(1, work_limit // len(groups))
    group_candidates: list[tuple[set[str], dict[str, int], bool]] = []
    truncated = False
    for group in groups:
        candidates: dict[str, int] = {}
        member_ids = [str(member_id) for member_id in group.member_ids]
        if len(member_ids) == 1:
            queried_member_ids = member_ids
            member_probe_limit = probe_limit
            group_truncated = False
        else:
            max_members = max(1, probe_limit // 2)
            queried_member_ids = member_ids[:max_members]
            member_probe_limit = max(1, probe_limit // (2 * len(queried_member_ids)))
            group_truncated = len(queried_member_ids) < len(member_ids)
        for member_id in queried_member_ids:
            cursor.execute(
                """
                WITH bounded AS MATERIALIZED (
                    SELECT posting.evidence_id, posting.evidence_sequence
                    FROM objects.evidence_object_postings AS posting
                    WHERE posting.tenant_id = %s
                      AND posting.object_id = %s
                      AND posting.evidence_sequence <= %s
                      AND posting.valid_from_binding_sequence <= %s
                      AND (
                          posting.valid_until_binding_sequence IS NULL
                          OR posting.valid_until_binding_sequence > %s
                      )
                    ORDER BY posting.evidence_sequence DESC, posting.evidence_id
                    LIMIT %s
                )
                SELECT bounded.evidence_id,
                       bounded.evidence_sequence,
                       (
                           evidence.access_compartments <@ %s::text[]
                           AND evidence.document_evidence_visible_at(
                               evidence.tenant_id,
                               evidence.evidence_id,
                               %s,
                               %s::text[],
                               %s,
                               %s
                           )
                       ) AS visible
                FROM bounded
                JOIN evidence.items AS evidence
                  ON evidence.tenant_id = %s
                 AND evidence.evidence_id = bounded.evidence_id
                ORDER BY bounded.evidence_sequence DESC, bounded.evidence_id
                """,
                (
                    str(tenant_id),
                    member_id,
                    snapshot.evidence_cutoff_sequence,
                    snapshot.binding_cutoff_sequence,
                    snapshot.binding_cutoff_sequence,
                    member_probe_limit + 1,
                    sorted(principal.compartments),
                    str(principal.principal_id),
                    sorted(principal.compartments),
                    snapshot.document_catalog_version,
                    snapshot.document_entitlement_version,
                    str(tenant_id),
                ),
            )
            rows = list(cursor.fetchall())
            group_truncated = group_truncated or len(rows) > member_probe_limit
            for row in rows[:member_probe_limit]:
                if not row["visible"]:
                    continue
                evidence_id = str(row["evidence_id"])
                candidates[evidence_id] = max(
                    candidates.get(evidence_id, 0), int(row["evidence_sequence"])
                )
        truncated = truncated or group_truncated
        group_candidates.append((set(candidates), candidates, group_truncated))

    anchor_index = min(
        range(len(group_candidates)),
        key=lambda index: (
            group_candidates[index][2],
            len(group_candidates[index][0]),
            index,
        ),
    )
    intersection, anchor_sequences, _ = group_candidates[anchor_index]
    if not intersection:
        return (), truncated

    for index, group in enumerate(groups):
        if index == anchor_index:
            continue
        cursor.execute(
            """
            SELECT DISTINCT posting.evidence_id
            FROM objects.evidence_object_postings AS posting
            WHERE posting.tenant_id = %s
              AND posting.evidence_id = ANY(%s::text[])
              AND posting.object_id = ANY(%s::text[])
              AND posting.evidence_sequence <= %s
              AND posting.valid_from_binding_sequence <= %s
              AND (
                  posting.valid_until_binding_sequence IS NULL
                  OR posting.valid_until_binding_sequence > %s
              )
            """,
            (
                str(tenant_id),
                sorted(intersection),
                [str(member_id) for member_id in group.member_ids],
                snapshot.evidence_cutoff_sequence,
                snapshot.binding_cutoff_sequence,
                snapshot.binding_cutoff_sequence,
            ),
        )
        intersection.intersection_update(str(row["evidence_id"]) for row in cursor.fetchall())
        if not intersection:
            return (), truncated

    return (
        tuple(sorted(intersection, key=lambda item: (-anchor_sequences[item], item))),
        truncated,
    )


def _lexical_evidence_rows(
    cursor: Any,
    tenant_id: TenantId,
    principal: PrincipalContext,
    snapshot: RetrievalSnapshot,
    *,
    where: list[str],
    parameters: list[object],
    lexical_query: str,
    max_candidates: int,
    focus_query: str | None = None,
    question: str = "",
) -> list[Any]:
    """Rank section content separately from one bounded document-title navigation hit."""

    cursor.execute(
        f"""
        WITH title_documents AS MATERIALIZED (
            SELECT section.evidence_id,
                   section.source_instance_id AS document_source_id,
                   section.document_key,
                   section.revision_key AS document_revision_key,
                   ts_rank_cd(
                       to_tsvector('simple', revision.title),
                       websearch_to_tsquery('simple', %s)
                   ) AS lexical_rank
            FROM evidence.document_heads AS head
            JOIN evidence.document_revision_sections AS section
              ON section.tenant_id = head.tenant_id
             AND section.source_instance_id = head.source_instance_id
             AND section.document_key = head.document_key
             AND section.revision_key = head.current_revision_key
             AND section.ordinal = 1
            JOIN evidence.document_revisions AS revision
              ON revision.tenant_id = section.tenant_id
             AND revision.source_instance_id = section.source_instance_id
             AND revision.document_key = section.document_key
             AND revision.revision_key = section.revision_key
            WHERE head.tenant_id = %s
              AND head.is_active
              AND head.catalog_version <= %s
              AND to_tsvector('simple', revision.title)
                  @@ websearch_to_tsquery('simple', %s)
        ), unfiltered_content_matches AS MATERIALIZED (
            SELECT item.tenant_id,item.evidence_id,item.evidence_sequence,item.source_instance_id,
                   item.source_item_key,item.revision_key,
                   item.content_search_document AS query_document
            FROM evidence.items AS item
            WHERE item.content_search_document
                  @@ websearch_to_tsquery('simple', %s)
              AND {" AND ".join(where)}
        ), candidate_document_members AS MATERIALIZED (
            SELECT DISTINCT section.tenant_id,section.source_instance_id,section.document_key,
                            section.revision_key,section.evidence_id
            FROM evidence.document_revision_sections section
            JOIN (
                SELECT evidence_id FROM unfiltered_content_matches
                UNION SELECT evidence_id FROM title_documents
            ) candidate ON candidate.evidence_id=section.evidence_id
            WHERE section.tenant_id=%s
        ), candidate_document_keys AS MATERIALIZED (
            SELECT DISTINCT source_instance_id,document_key FROM candidate_document_members
        ), document_heads_at_cutoff AS MATERIALIZED (
            SELECT DISTINCT ON (source_instance_id,document_key)
                   tenant_id,source_instance_id,document_key,revision_key,is_active
            FROM evidence.document_head_transitions
            WHERE tenant_id=%s AND catalog_version<=%s
              AND (source_instance_id,document_key) IN (
                  SELECT source_instance_id,document_key FROM candidate_document_keys
              )
            ORDER BY source_instance_id,document_key,catalog_version DESC
        ), visible_document_heads AS MATERIALIZED (
            -- The pinned arrival and ACL policy can be calculated once per document.
            SELECT head.* FROM document_heads_at_cutoff head
            JOIN LATERAL (
                SELECT entitlement.* FROM evidence.document_entitlement_transitions entitlement
                WHERE entitlement.tenant_id=head.tenant_id
                  AND entitlement.source_instance_id=head.source_instance_id
                  AND entitlement.document_key=head.document_key
                  AND entitlement.entitlement_version<=%s
                ORDER BY entitlement.entitlement_version DESC LIMIT 1
            ) entitlement ON true
            WHERE head.is_active AND entitlement.is_active AND (
                entitlement.tenant_visible OR EXISTS (
                    SELECT 1 FROM evidence.document_entitlement_acl_entries acl
                    WHERE acl.tenant_id=entitlement.tenant_id
                      AND acl.source_instance_id=entitlement.source_instance_id
                      AND acl.document_key=entitlement.document_key
                      AND acl.entitlement_version=entitlement.entitlement_version
                      AND ((acl.entry_kind='principal' AND acl.entry_value=%s)
                        OR (acl.entry_kind='group' AND acl.entry_value=ANY(%s::text[])))
                )
            )
        ), arrival_visible_document_evidence AS MATERIALIZED (
            SELECT DISTINCT section.tenant_id,section.evidence_id FROM visible_document_heads head
            JOIN candidate_document_members section
              ON section.tenant_id=head.tenant_id
             AND section.source_instance_id=head.source_instance_id
             AND section.document_key=head.document_key
             AND section.revision_key=head.revision_key
        ), hidden_media_documents AS MATERIALIZED (
            SELECT evidence_id FROM evidence.hidden_media_evidence_ids(
                %s, ARRAY(SELECT evidence_id FROM arrival_visible_document_evidence), %s::text[]
            ) AS hidden(evidence_id)
        ), visible_document_evidence AS MATERIALIZED (
            -- Fresh source authority can narrow an otherwise readable snapshot.
            SELECT visible.evidence_id FROM arrival_visible_document_evidence visible
            JOIN evidence.items item USING (tenant_id,evidence_id)
            JOIN evidence.source_descriptors descriptor
              ON (descriptor.tenant_id,descriptor.source_instance_id,descriptor.descriptor_version)
                 = (item.tenant_id,item.source_instance_id,item.source_descriptor_version)
            LEFT JOIN hidden_media_documents hidden USING (evidence_id)
            WHERE hidden.evidence_id IS NULL AND CASE
                WHEN descriptor.source_type IN ('github', 'notion')
                  OR item.source_instance_id='fyralis:jagadamba-receivables-case:v1'
                  OR EXISTS (
                      SELECT 1 FROM evidence.evidence_authorization_heads authority
                      WHERE authority.tenant_id=item.tenant_id
                        AND authority.evidence_id=item.evidence_id
                  ) OR EXISTS (
                      SELECT 1 FROM candidate_document_members member
                      WHERE member.evidence_id=item.evidence_id
                        AND member.source_instance_id IN (
                            'fyralis:staff-collections-case:v1', 'fyralis:staff-workflow-record:v1'
                        )
                  )
                THEN evidence.document_evidence_visible_at(
                    item.tenant_id,item.evidence_id,%s,%s::text[],%s,%s
                ) ELSE evidence.current_native_source_authority_valid(item.tenant_id,item.evidence_id)
            END
        ), content_matches AS MATERIALIZED (
            SELECT item.*,ts_rank_cd(
                item.query_document,websearch_to_tsquery('simple', %s)
            ) AS lexical_rank
            FROM unfiltered_content_matches item
            WHERE CASE WHEN NOT EXISTS (
                SELECT 1 FROM evidence.document_revision_sections document_section
                WHERE document_section.tenant_id=item.tenant_id
                  AND document_section.evidence_id=item.evidence_id
            ) THEN true ELSE EXISTS (
                SELECT 1 FROM visible_document_evidence visible
                WHERE visible.evidence_id=item.evidence_id
            ) END
        ), query_terms AS (
            SELECT plainto_tsquery('simple', term) AS term_query
            FROM unnest(%s::text[]) AS term
        ), term_frequencies AS MATERIALIZED (
            SELECT terms.term_query, count(*) AS frequency
            FROM query_terms AS terms
            JOIN content_matches AS matches ON matches.query_document @@ terms.term_query
            GROUP BY terms.term_query
        ), document_items AS (
            SELECT section.evidence_id,
                   section.source_instance_id AS document_source_id,
                   section.document_key,
                   section.revision_key AS document_revision_key,
                   section.ordinal AS document_section_ordinal,
                   (position(
                       ' ' || btrim(regexp_replace(
                           lower(revision.title), '[^[:alnum:]]+', ' ', 'g'
                       )) || ' '
                       IN %s
                   ) > 0) AS named_document
            FROM evidence.document_heads AS head
            JOIN evidence.document_revision_sections AS section
              ON section.tenant_id = head.tenant_id
             AND section.source_instance_id = head.source_instance_id
             AND section.document_key = head.document_key
             AND section.revision_key = head.current_revision_key
            JOIN evidence.document_revisions AS revision
              ON revision.tenant_id = section.tenant_id
             AND revision.source_instance_id = section.source_instance_id
             AND revision.document_key = section.document_key
             AND revision.revision_key = section.revision_key
            WHERE head.tenant_id = %s
              AND head.is_active
              AND head.catalog_version <= %s
        ), content_candidates AS (
            SELECT item.evidence_id,
                   item.evidence_sequence,
                   item.source_instance_id,
                   item.source_item_key,
                   item.revision_key,
                   document.document_source_id,
                   document.document_key,
                   document.document_revision_key,
                   document.document_section_ordinal,
                   item.lexical_rank,
                   item.query_document,
                   CASE WHEN document.named_document THEN 3 ELSE 2 END AS match_priority
            FROM content_matches AS item
            LEFT JOIN document_items AS document
              ON document.evidence_id = item.evidence_id
        ), ranked_content AS (
            SELECT candidate.*,
                   row_number() OVER (
                       PARTITION BY
                           COALESCE(candidate.document_source_id, candidate.evidence_id),
                           COALESCE(candidate.document_key, candidate.evidence_id),
                           COALESCE(candidate.document_revision_key, candidate.evidence_id)
                       ORDER BY candidate.lexical_rank DESC,
                                candidate.document_section_ordinal,
                                candidate.evidence_sequence DESC,
                                candidate.source_instance_id,
                                candidate.source_item_key,
                                candidate.revision_key,
                                candidate.evidence_id
                   ) AS document_rank,
                   count(*) OVER (
                       PARTITION BY
                           COALESCE(candidate.document_source_id, candidate.evidence_id),
                           COALESCE(candidate.document_key, candidate.evidence_id),
                           COALESCE(candidate.document_revision_key, candidate.evidence_id)
                   ) AS document_match_count
            FROM content_candidates AS candidate
        ), title_navigation AS (
            SELECT item.evidence_id,
                   item.evidence_sequence,
                   item.source_instance_id,
                   item.source_item_key,
                   item.revision_key,
                   document.lexical_rank,
                   'document_title_navigation'::text AS document_match_kind,
                   1::bigint AS document_match_count,
                   1 AS match_priority
            FROM evidence.items AS item
            JOIN title_documents AS document
              ON document.evidence_id = item.evidence_id
            WHERE {" AND ".join(where)}
              AND (CASE WHEN NOT EXISTS (
                SELECT 1 FROM evidence.document_revision_sections document_section
                WHERE document_section.tenant_id=item.tenant_id
                  AND document_section.evidence_id=item.evidence_id
            ) THEN true ELSE EXISTS (
                SELECT 1 FROM visible_document_evidence visible
                WHERE visible.evidence_id=item.evidence_id
            ) END)
              AND NOT EXISTS (
                  SELECT 1
                  FROM content_candidates AS content
                  WHERE content.document_source_id = document.document_source_id
                    AND content.document_key = document.document_key
                    AND content.document_revision_key = document.document_revision_key
              )
        ), candidates AS (
            SELECT candidate.evidence_id,
                   candidate.evidence_sequence,
                   candidate.source_instance_id,
                   candidate.source_item_key,
                   candidate.revision_key,
                   candidate.lexical_rank,
                   candidate.query_document,
                   'document_section_match'::text AS document_match_kind,
                   candidate.document_match_count,
                   candidate.match_priority
            FROM ranked_content AS candidate
            WHERE candidate.document_key IS NULL
               OR candidate.document_rank <= %s
            UNION ALL
            SELECT navigation.evidence_id,
                   navigation.evidence_sequence,
                   navigation.source_instance_id,
                   navigation.source_item_key,
                   navigation.revision_key,
                   navigation.lexical_rank,
                   NULL::tsvector AS query_document,
                   navigation.document_match_kind,
                   navigation.document_match_count,
                   navigation.match_priority
            FROM title_navigation AS navigation
        )
        SELECT candidate.evidence_id,
               candidate.evidence_sequence,
               candidate.source_instance_id,
               candidate.source_item_key,
               candidate.revision_key,
               candidate.document_match_kind,
               candidate.document_match_count
        FROM candidates AS candidate
        ORDER BY candidate.match_priority DESC,
                 (SELECT min(terms.frequency)
                  FROM term_frequencies AS terms
                  WHERE candidate.query_document @@ terms.term_query) ASC NULLS LAST,
                 candidate.lexical_rank DESC,
                 candidate.evidence_sequence DESC,
                 candidate.source_instance_id,
                 candidate.source_item_key,
                 candidate.revision_key,
                 candidate.evidence_id
        LIMIT %s
        """,
        (
            lexical_query,
            str(tenant_id),
            snapshot.document_catalog_version,
            lexical_query,
            lexical_query,
            *parameters,
            str(tenant_id),
            str(tenant_id),
            snapshot.document_catalog_version,
            snapshot.document_entitlement_version,
            str(principal.principal_id),
            sorted(principal.compartments),
            str(tenant_id),
            sorted(principal.compartments),
            str(principal.principal_id),
            sorted(principal.compartments),
            snapshot.document_catalog_version,
            snapshot.document_entitlement_version,
            lexical_query,
            re.findall(r'"([^"]+)"', focus_query or lexical_query),
            " " + " ".join(_LEXICAL_TOKEN.findall(question.casefold())) + " ",
            str(tenant_id),
            snapshot.document_catalog_version,
            *parameters,
            MAX_LEXICAL_SECTIONS_PER_DOCUMENT,
            max_candidates,
        ),
    )
    return list(cursor.fetchall())


def _proposition_rows(
    cursor: Any,
    tenant_id: TenantId,
    principal: PrincipalContext,
    snapshot: RetrievalSnapshot,
    program: RetrievalProgram,
    *,
    exact_ids: dict[RunHandle, str],
    object_scope: ObjectConstraintScope,
    max_candidates: int,
) -> list[Any]:
    required_objects = tuple(dict.fromkeys((*program.hard_object_ids, *program.soft_object_ids)))
    required_sources = tuple(dict.fromkeys((*program.hard_source_ids, *program.soft_source_ids)))
    exact = tuple(exact_ids[handle] for handle in program.exact_handles if handle in exact_ids)
    if program.pathway == RetrievalPathway.EXACT and not exact:
        return []
    where = [
        "proposition.tenant_id = %s",
        "proposition.created_semantic_version <= %s",
        "proposition.access_compartments <@ %s::text[]",
        "NOT EXISTS ("
        "SELECT 1 FROM memory.proposition_evidence AS hidden_basis "
        "WHERE hidden_basis.tenant_id = proposition.tenant_id "
        "AND hidden_basis.proposition_id = proposition.proposition_id "
        "AND hidden_basis.role = 'basis' "
        "AND hidden_basis.linked_semantic_version <= %s "
        "AND NOT evidence.document_evidence_visible_at("
        "hidden_basis.tenant_id, hidden_basis.evidence_id, %s, %s::text[], %s, %s))",
    ]
    parameters: list[object] = [
        str(tenant_id),
        snapshot.semantic_cutoff_version,
        sorted(principal.compartments),
        snapshot.semantic_cutoff_version,
        str(principal.principal_id),
        sorted(principal.compartments),
        snapshot.document_catalog_version,
        snapshot.document_entitlement_version,
    ]
    if program.pathway in (RetrievalPathway.EXACT, RetrievalPathway.LIFECYCLE) and exact:
        where.append("proposition.proposition_id = ANY(%s::text[])")
        parameters.append(list(exact))
    if required_objects:
        group_ids, member_group_ids, member_ids = _object_group_arrays(
            object_scope, required_objects
        )
        where.append(
            """
            (
                SELECT count(DISTINCT required.representative_id)
                FROM memory.proposition_objects AS linked
                JOIN unnest(%s::text[], %s::text[])
                     AS required(representative_id, member_id)
                  ON required.member_id = linked.object_id
                WHERE linked.tenant_id = proposition.tenant_id
                  AND linked.proposition_id = proposition.proposition_id
            ) = cardinality(%s::text[])
            """
        )
        parameters.extend((member_group_ids, member_ids, group_ids))
    evidence_filters: list[str] = []
    evidence_parameters: list[object] = []
    if required_sources:
        evidence_filters.append("evidence.source_instance_id = ANY(%s::text[])")
        evidence_parameters.append(list(required_sources))
    if program.hard_actor_locators:
        evidence_filters.append("evidence.author_locator = ANY(%s::text[])")
        evidence_parameters.append(list(program.hard_actor_locators))
    if program.descriptor_text is not None:
        evidence_filters.append(
            """
            EXISTS (
                SELECT 1 FROM evidence.source_descriptors AS descriptor
                WHERE descriptor.tenant_id = evidence.tenant_id
                  AND descriptor.source_instance_id = evidence.source_instance_id
                  AND descriptor.descriptor_version = evidence.source_descriptor_version
                  AND to_tsvector(
                      'simple',
                      descriptor.source_type || ' ' || descriptor.semantic_role || ' ' ||
                      descriptor.authority_notes || ' ' || descriptor.freshness_notes
                  ) @@ plainto_tsquery('simple', %s)
            )
            """
        )
        evidence_parameters.append(program.descriptor_text)
    _append_time(evidence_filters, evidence_parameters, program, alias="evidence")
    if evidence_filters:
        basis_filter = "AND link.role = 'basis'" if program.time_constraints else ""
        where.append(
            f"""
            EXISTS (
                SELECT 1
                FROM memory.proposition_evidence AS link
                JOIN evidence.items AS evidence
                  ON evidence.tenant_id = link.tenant_id
                 AND evidence.evidence_id = link.evidence_id
                WHERE link.tenant_id = proposition.tenant_id
                  AND link.proposition_id = proposition.proposition_id
                  {basis_filter}
                  AND link.linked_semantic_version <= %s
                  AND evidence.evidence_sequence <= %s
                  AND evidence.access_compartments <@ %s::text[]
                  AND evidence.document_evidence_visible_at(
                      evidence.tenant_id, evidence.evidence_id,
                      %s, %s::text[], %s, %s
                  )
                  AND """
            + " AND ".join(evidence_filters)
            + ")"
        )
        parameters.extend(
            (
                snapshot.semantic_cutoff_version,
                snapshot.evidence_cutoff_sequence,
                sorted(principal.compartments),
                str(principal.principal_id),
                sorted(principal.compartments),
                snapshot.document_catalog_version,
                snapshot.document_entitlement_version,
                *evidence_parameters,
            )
        )
    if not program.include_historical:
        where.extend(
            (
                "NOT EXISTS (SELECT 1 FROM memory.proposition_links AS successor "
                "WHERE successor.tenant_id = proposition.tenant_id "
                "AND successor.predecessor_id = proposition.proposition_id "
                "AND successor.created_semantic_version <= %s)",
                "NOT EXISTS (SELECT 1 FROM memory.proposition_retirements AS retirement "
                "WHERE retirement.tenant_id = proposition.tenant_id "
                "AND retirement.proposition_id = proposition.proposition_id "
                "AND retirement.retired_semantic_version <= %s)",
            )
        )
        parameters.extend((snapshot.semantic_cutoff_version, snapshot.semantic_cutoff_version))
    if program.pathway == RetrievalPathway.LEXICAL:
        if program.full_text is None:
            raise ValueError("lexical Retrieval program requires full text")
        lexical_query = _lexical_websearch_query(program.full_text)
        where.append(
            "to_tsvector('simple', proposition.meaning) @@ websearch_to_tsquery('simple', %s)"
        )
        parameters.append(lexical_query)
        order = (
            "ts_rank_cd(to_tsvector('simple', proposition.meaning), "
            "websearch_to_tsquery('simple', %s)) DESC, " + _PROPOSITION_STABLE_ORDER
        )
        parameters.append(lexical_query)
    elif program.pathway == RetrievalPathway.PROVENANCE:
        provenance_filter = (
            "EXISTS (SELECT 1 FROM memory.proposition_evidence AS basis "
            "WHERE basis.tenant_id = proposition.tenant_id "
            "AND basis.proposition_id = proposition.proposition_id "
            "AND basis.linked_semantic_version <= %s"
        )
        parameters.append(snapshot.semantic_cutoff_version)
        if exact:
            provenance_filter += " AND basis.evidence_id = ANY(%s::text[])"
            parameters.append(list(exact))
        where.append(provenance_filter + ")")
        order = _PROPOSITION_STABLE_ORDER
    else:
        order = _PROPOSITION_STABLE_ORDER
    parameters.append(max_candidates)
    cursor.execute(
        f"""
        SELECT proposition.proposition_id,
               proposition.created_semantic_version,
               proposition.normalized_meaning,
               (
                   SELECT max(basis_evidence.evidence_sequence)
                   FROM memory.proposition_evidence AS stable_basis
                   JOIN evidence.items AS basis_evidence
                     ON basis_evidence.tenant_id = stable_basis.tenant_id
                    AND basis_evidence.evidence_id = stable_basis.evidence_id
                   WHERE stable_basis.tenant_id = proposition.tenant_id
                     AND stable_basis.proposition_id = proposition.proposition_id
                     AND stable_basis.role = 'basis'
               ) AS stable_evidence_sequence
        FROM memory.propositions AS proposition
        WHERE {" AND ".join(where)}
        ORDER BY {order}
        LIMIT %s
        """,
        tuple(parameters),
    )
    return list(cursor.fetchall())


_EVIDENCE_STABLE_ORDER = (
    "item.evidence_sequence DESC, item.source_instance_id, item.source_item_key, "
    "item.revision_key, item.evidence_id"
)
_PROPOSITION_STABLE_ORDER = (
    "stable_evidence_sequence DESC, proposition.normalized_meaning, proposition.proposition_id"
)


def _stable_tie_key(domain: CandidateDomain, row: Any) -> CandidateStableTieKey:
    if domain == CandidateDomain.EVIDENCE:
        return (
            -int(row["evidence_sequence"]),
            (
                str(row["source_instance_id"]),
                str(row["source_item_key"]),
                str(row["revision_key"]),
            ),
        )
    return (
        -int(row["stable_evidence_sequence"]),
        (str(row["normalized_meaning"]),),
    )


def _object_group_arrays(
    object_scope: ObjectConstraintScope,
    required_objects: tuple[str, ...],
) -> tuple[list[str], list[str], list[str]]:
    groups = object_scope.groups_for(required_objects)
    group_ids = [str(group.representative_id) for group in groups]
    member_group_ids: list[str] = []
    member_ids: list[str] = []
    for group in groups:
        for member_id in group.member_ids:
            member_group_ids.append(str(group.representative_id))
            member_ids.append(str(member_id))
    return group_ids, member_group_ids, member_ids


def _lexical_focus_query(value: str, *, has_time_constraint: bool = False) -> str | None:
    """Rank by names or a dated query's topic, without narrowing lexical recall."""
    topical = _EVIDENCE_TIME_CLAUSE.sub(" ", value) if has_time_constraint else value
    instructions = {
        "find",
        "read",
        "show",
        "open",
        "fetch",
        "include",
        "return",
        "identify",
        "determine",
        "trace",
        "search",
        "compare",
        "check",
        "use",
        "does",
        "is",
        "what",
        "which",
        "how",
        "january",
        "february",
        "march",
        "april",
        "may",
        "june",
        "july",
        "august",
        "september",
        "october",
        "november",
        "december",
    }
    names = " ".join(
        token
        for token in _LEXICAL_TOKEN.findall(topical)
        if any(c.isupper() for c in token) and token.casefold() not in instructions
    )
    named_focus = _lexical_websearch_query(names)
    if named_focus:
        return named_focus
    if topical != value:
        topical = re.sub(
            r"^\s*(?:find|read|show|fetch|retrieve)\b", "", topical, flags=re.IGNORECASE
        )
        return _lexical_websearch_query(topical) or None
    return None


def _lexical_websearch_query(value: str) -> str:
    candidates: dict[str, int] = {}
    for position, item in enumerate(_LEXICAL_TOKEN.findall(value)):
        token = item.casefold()
        if (
            len(token) < 2
            or token in _LEXICAL_STOP_WORDS
            or _OPAQUE_LEXICAL_TOKEN.fullmatch(token)
            or (
                len(token) >= 12
                and any(character.isalpha() for character in token)
                and any(character.isdigit() for character in token)
            )
        ):
            continue
        candidates.setdefault(token, position)
    return " OR ".join(f'"{term}"' for term in candidates)


def _append_time(
    where: list[str],
    parameters: list[object],
    program: RetrievalProgram,
    *,
    alias: str = "item",
) -> None:
    columns = {
        TimeRole.RECORDED: "recorded_at",
        TimeRole.SOURCE_CREATED: "source_created_at",
        TimeRole.SOURCE_UPDATED: "source_updated_at",
    }
    for constraint in program.time_constraints:
        if constraint.role == TimeRole.ANY_EVIDENCE_TIME:
            alternatives: list[str] = []
            alternative_parameters: list[object] = []
            for role in (
                TimeRole.RECORDED,
                TimeRole.SOURCE_CREATED,
                TimeRole.SOURCE_UPDATED,
            ):
                clauses: list[str] = []
                column = f"{alias}.{columns[role]}"
                if constraint.start is not None:
                    clauses.append(f"{column} {'>=' if constraint.start_inclusive else '>'} %s")
                    alternative_parameters.append(constraint.start)
                if constraint.end is not None:
                    clauses.append(f"{column} {'<=' if constraint.end_inclusive else '<'} %s")
                    alternative_parameters.append(constraint.end)
                alternatives.append("(" + " AND ".join(clauses) + ")")
            where.append("(" + " OR ".join(alternatives) + ")")
            parameters.extend(alternative_parameters)
            continue
        column = f"{alias}.{columns[constraint.role]}"
        if constraint.start is not None:
            where.append(f"{column} {'>=' if constraint.start_inclusive else '>'} %s")
            parameters.append(constraint.start)
        if constraint.end is not None:
            where.append(f"{column} {'<=' if constraint.end_inclusive else '<'} %s")
            parameters.append(constraint.end)
