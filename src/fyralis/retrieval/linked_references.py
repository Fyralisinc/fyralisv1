"""Resolve work referenced by original records before ranking topical passages."""

import re
from collections import defaultdict
from dataclasses import dataclass
from typing import Any

from fyralis.foundation import HandleKind, PrincipalContext, RunHandle, TenantId
from fyralis.retrieval.errors import RetrievalNotFound, RetrievalSourceReferenceError
from fyralis.retrieval.types import SearchRequest, make_run_handle

_REPOSITORY = r"[a-z0-9_.-]+/[a-z0-9_.-]+"
_NUMBER = r"[1-9][0-9]{0,11}(?![\w-])"
_LINKED_GITHUB = re.compile(
    rf"\b(?:links?(?:\s+to)?|linking\s+to|references?|referencing|cites?|citing)\s+<?"
    rf"https?://(?:www\.)?github\.com/(?P<repo>{_REPOSITORY})/"
    rf"(?P<kind>pull|issues)/(?P<number>{_NUMBER})(?![/#?])",
    re.IGNORECASE,
)
_WORK_KEY = re.compile(
    rf"\b(?P<kind>(?:github\s+)?(?:pull\s+requests?|prs?)|github\s+issues?)\s+"
    rf"(?:(?P<repo>{_REPOSITORY})(?:\s+#?|#)|#?)(?P<number>{_NUMBER})",
    re.IGNORECASE,
)
_CHANNEL = re.compile(r"(?<!\w)#([a-z][a-z0-9_-]*)\b", re.IGNORECASE)


@dataclass(frozen=True)
class LinkedWorkReference:
    key: str
    suffix: str
    source_type: str | None
    channel: str | None
    explicit_link: bool


def linked_work_references(question: str) -> tuple[LinkedWorkReference, ...]:
    """Use the same repository-scoped key for a work link and its written reference."""
    slack = bool(re.search(r"\b(?:slack|messages?)\b", question, re.IGNORECASE))
    channel = _CHANNEL.search(question) if slack else None
    links = tuple(_LINKED_GITHUB.finditer(question))
    matches = links or tuple(_WORK_KEY.finditer(question))
    references = []
    for match in matches:
        kind = "issues" if "issue" in match["kind"].casefold() else "pull"
        suffix = f"{kind}/{match['number']}"
        repository = match["repo"]
        references.append(
            LinkedWorkReference(
                key=f"{repository.casefold()}/{suffix}" if repository else suffix,
                suffix=suffix,
                source_type="slack" if slack else None,
                channel=channel[1].casefold() if channel else None,
                explicit_link=bool(links),
            )
        )
    unique = tuple(dict.fromkeys(references))
    return unique if len(unique) <= 3 else ()


def read_linked_work_originals(
    cursor: Any,
    tenant_id: TenantId,
    principal: PrincipalContext,
    request: SearchRequest,
    questions: tuple[str, ...],
) -> dict[str, tuple[RunHandle, ...]]:
    """Resolve all linked references in one snapshot-bound, authorized candidate query."""
    reads = [
        (question, reference)
        for question in questions
        for reference in linked_work_references(question)
    ]
    if not reads:
        return {}
    snapshot = request.snapshot
    compartments = sorted(principal.compartments)
    cursor.execute(
        """
        WITH requested AS (
            SELECT *
            FROM unnest(%s::text[], %s::text[], %s::text[], %s::text[])
              WITH ORDINALITY AS ref(lookup_key, suffix, source_type, channel, ordinal)
        ), matches AS MATERIALIZED (
            SELECT DISTINCT ref.ordinal, item.evidence_id, item.evidence_sequence, identity.key
            FROM requested ref
            JOIN evidence.items item ON item.tenant_id=%s AND item.evidence_sequence<=%s
             AND evidence.github_work_reference_keys(item.content || E'\n' || item.source_locator)
                 @> ARRAY[ref.lookup_key]
            CROSS JOIN LATERAL unnest(
                evidence.github_work_reference_keys(item.content || E'\n' || item.source_locator)
            ) AS identity(key)
            WHERE right(identity.key, length(ref.suffix) + 1)='/' || ref.suffix
              AND (ref.lookup_key=ref.suffix OR identity.key=ref.lookup_key)
              AND item.access_compartments <@ %s::text[]
              AND evidence.document_evidence_visible_at(
                  item.tenant_id, item.evidence_id, %s, %s::text[], %s, %s
              )
              AND (ref.source_type IS NULL OR EXISTS (
                  SELECT 1 FROM evidence.source_descriptors descriptor
                  WHERE descriptor.tenant_id=item.tenant_id
                    AND descriptor.source_instance_id=item.source_instance_id
                    AND descriptor.descriptor_version=item.source_descriptor_version
                    AND descriptor.source_type=ref.source_type
              ))
              AND (ref.channel IS NULL OR
                   lower(btrim(split_part(item.content, E'\n', 1), E' \r')) =
                     'slack channel: ' || ref.channel)
        ), grouped AS (
            SELECT ordinal, min(key)<>max(key) AS ambiguous
            FROM matches GROUP BY ordinal
        ), ranked AS (
            SELECT ordinal, evidence_id,
                   row_number() OVER (
                       PARTITION BY ordinal ORDER BY evidence_sequence DESC, evidence_id
                   ) AS position
            FROM matches
        )
        SELECT ranked.ordinal, ranked.evidence_id, grouped.ambiguous
        FROM ranked JOIN grouped USING (ordinal)
        WHERE ranked.position<=%s
        ORDER BY ranked.ordinal, ranked.position
        """,
        (
            [ref.key for _, ref in reads],
            [ref.suffix for _, ref in reads],
            [ref.source_type for _, ref in reads],
            [ref.channel for _, ref in reads],
            str(tenant_id),
            snapshot.evidence_cutoff_sequence,
            compartments,
            str(principal.principal_id),
            compartments,
            snapshot.document_catalog_version,
            snapshot.document_entitlement_version,
            min(200, max(20, request.budget.max_results * 4)),
        ),
    )
    hits = defaultdict(list)
    for row in cursor.fetchall():
        if row["ambiguous"]:
            raise RetrievalSourceReferenceError(
                "This work reference matches more than one repository. Specify the repository.",
                code="ambiguous_source_reference",
            )
        hits[row["ordinal"]].append(row["evidence_id"])
    by_question = defaultdict(list)
    for ordinal, (question, reference) in enumerate(reads, 1):
        matched = hits[ordinal]
        if not matched and reference.explicit_link:
            raise RetrievalNotFound("Requested source is not available in the authorized snapshot")
        by_question[question].append(matched)
    return {
        question: tuple(
            make_run_handle(tenant_id, snapshot, HandleKind.EVIDENCE, evidence_id)
            for evidence_id in dict.fromkeys(
                evidence_id for batch in batches for evidence_id in batch
            )
        )
        for question, batches in by_question.items()
        if all(batches)
    }
