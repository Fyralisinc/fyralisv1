"""Bounded, principal-aware Object populations for read-only identity review."""

import re
from collections import Counter
from difflib import SequenceMatcher
from math import log
from typing import Any

from psycopg import Cursor
from psycopg.rows import dict_row
from pydantic import Field

from fyralis.evidence import EvidenceReader
from fyralis.foundation import Contract, EvidenceId, ObjectId, PrincipalContext
from fyralis.objects.discovery import IdentityCandidate, IdentitySource
from fyralis.objects.payload import normalize_alias
from fyralis.objects.postgres import ConnectionFactory, ObjectRegistry, _reference_visible
from fyralis.objects.types import SourceReferenceInput


class IdentityReviewPopulation(Contract):
    registry_version: int
    evidence_sequence: int = Field(ge=0)
    candidates: tuple[IdentityCandidate, ...] = Field(max_length=8)
    source_references: tuple[tuple[ObjectId, tuple[SourceReferenceInput, ...]], ...]
    source_lengths: tuple[tuple[EvidenceId, int], ...]
    next_after_object_id: str | None
    has_more_objects: bool
    # A bounded population cannot establish that the whole registry is duplicate-free.
    coverage: str = (
        "up to eight Objects: two changed, two rotating, remaining ranked name/context slots; "
        "context scouting limited to 64 authorized source hits per representative"
    )


def _name_score(left: str, right: str, frequencies: Counter[str], count: int) -> float:
    if left == right:
        return 1.0
    a, b = re.findall(r"[^\W_]+", left), re.findall(r"[^\W_]+", right)
    if not a or not b:
        return 0.0
    if (len(a) > 1 and "".join(t[0] for t in a) == "".join(b)) or (
        len(b) > 1 and "".join(t[0] for t in b) == "".join(a)
    ):
        return 0.9
    # A shorter whole label may be the familiar name of an entity with an expanded label.
    if len(a) == 2 and set(b) < set(a) and len(right) >= 4:
        return 0.8
    weight = {t: log(1 + count / (1 + frequencies[t])) for t in set(a + b)}
    overlap = sum(weight[t] for t in set(a) & set(b)) / sum(weight.values())
    # Spelling is only a nomination signal; short labels need exact/abbreviation/context support.
    spelling = SequenceMatcher(None, left, right, autojunk=False).ratio()
    if min(len(left), len(right)) < 4 or spelling < 0.6:
        spelling = 0.0
    return max(overlap, spelling * 0.85)


def _context_text(text: str) -> str:
    lines = []
    for line in text.splitlines():
        if line.startswith(("#", "Participants:")):
            continue
        # Transcript speaker labels are recurring boilerplate, not entity continuity.
        line = re.sub(r"^[\w .'-]{1,80}:\s+", "", line)
        lines.append(line)
    return "\n".join(lines)[:4000]


def _context_neighbors(
    cur: Cursor[dict[str, Any]],
    principal: PrincipalContext,
    anchors: tuple[str, ...],
    text: str,
    names: list[str],
    frequencies: Counter[str],
) -> list[dict[str, Any]]:
    excluded = sorted({t for n in names for t in re.findall(r"[^\W_]+", n)})
    terms = [
        row["lexeme"]
        for row in cur.execute(
            "SELECT lexeme FROM unnest(to_tsvector('simple',%s)) "
            "WHERE length(lexeme) BETWEEN 3 AND 64 AND lexeme ~ '^[[:alnum:]]+$' "
            "AND NOT(lexeme=ANY(%s)) AND to_tsvector('english',lexeme)<>''::tsvector "
            "ORDER BY cardinality(positions) DESC,lexeme LIMIT 16",
            (text, excluded),
        ).fetchall()
    ]
    if len(terms) < 2:
        return []
    # Prefer known, distinctive entity terms. Requiring two of four terms keeps the existing
    # GIN prefilter selective; a broad OR followed by a text-vector filter scans most Evidence.
    terms.sort(key=lambda term: (frequencies[term] == 0, frequencies[term] or 10**9))
    terms = terms[:4]
    query = " | ".join(
        f"({left} & {right})" for i, left in enumerate(terms) for right in terms[i + 1 :]
    )
    tenant, actor, compartments = (
        str(principal.tenant_id),
        str(principal.principal_id),
        sorted(principal.compartments),
    )
    # Existing indexed Evidence search, then existing canonical associations. Never infer a binding.
    return cur.execute(
        "WITH hits AS MATERIALIZED ("
        "SELECT e.evidence_id,e.source_instance_id,e.author_locator,e.attributes,"
        "ts_rank_cd(to_tsvector('simple',e.content),to_tsquery('simple',%s),32) AS score "
        "FROM evidence.items e WHERE e.tenant_id=%s AND e.access_compartments <@ %s::text[] "
        "AND evidence.current_document_evidence_visible(e.tenant_id,e.evidence_id,%s,%s::text[]) "
        "AND to_tsvector('simple',e.content) @@ to_tsquery('simple',%s) "
        "ORDER BY score DESC,e.evidence_sequence DESC,e.evidence_id LIMIT 64), "
        "links AS ("
        "SELECT s.object_id,h.evidence_id,h.score FROM hits h "
        "JOIN objects.identity_definition_support s ON s.tenant_id=%s "
        "AND h.evidence_id=ANY(s.evidence_ids) UNION "
        "SELECT p.object_id,h.evidence_id,h.score FROM hits h "
        "JOIN objects.evidence_object_postings p ON p.tenant_id=%s "
        "AND p.evidence_id=h.evidence_id AND p.valid_until_binding_sequence IS NULL UNION "
        "SELECT r.object_id,h.evidence_id,h.score FROM hits h "
        "JOIN objects.identity_reference_support s ON s.tenant_id=%s "
        "AND h.evidence_id=ANY(s.evidence_ids) "
        "JOIN objects.object_source_refs r USING(tenant_id,source_reference_id) "
        "WHERE objects.identity_reference_visible(r.tenant_id,r.source_instance_id,"
        "r.reference_namespace,r.reference_value,%s,%s::text[]) UNION "
        "SELECT r.object_id,h.evidence_id,h.score FROM hits h "
        "JOIN objects.object_source_refs r ON r.tenant_id=%s "
        "AND r.source_instance_id=h.source_instance_id "
        "AND ((r.reference_namespace='author' AND r.reference_value=h.author_locator) "
        "OR h.attributes @> jsonb_build_array("
        "jsonb_build_array('source_primary_reference_namespace',r.reference_namespace),"
        "jsonb_build_array('source_primary_reference_value',r.reference_value))) "
        "WHERE objects.identity_reference_visible(r.tenant_id,r.source_instance_id,"
        "r.reference_namespace,r.reference_value,%s,%s::text[]) UNION "
        "SELECT r.object_id,h.evidence_id,h.score FROM hits h "
        "JOIN evidence.document_revision_sections sections ON sections.tenant_id=%s "
        "AND sections.evidence_id=h.evidence_id "
        "JOIN evidence.document_revisions d ON d.tenant_id=sections.tenant_id "
        "AND d.source_instance_id=sections.source_instance_id "
        "AND d.document_key=sections.document_key AND d.revision_key=sections.revision_key "
        "JOIN objects.object_source_refs r ON r.tenant_id=d.tenant_id "
        "AND r.source_instance_id=d.source_instance_id "
        "AND (starts_with(d.document_key,CASE r.reference_namespace "
        "WHEN 'notion.page.id' THEN 'notion:' WHEN 'fireflies.transcript.id' THEN 'fireflies:' "
        "END || r.reference_value || ':') "
        "OR (r.reference_namespace='web.url' AND d.source_locator=r.reference_value)) "
        "WHERE objects.identity_reference_visible(r.tenant_id,r.source_instance_id,"
        "r.reference_namespace,r.reference_value,%s,%s::text[])) "
        ", ranked AS (SELECT DISTINCT ON (l.object_id) l.object_id,l.evidence_id,l.score "
        "FROM links l JOIN objects.objects o ON o.tenant_id=%s AND o.object_id=l.object_id "
        "WHERE NOT(o.object_id=ANY(%s)) "
        "AND objects.identity_visible(o.tenant_id,o.object_id,%s,%s::text[]) "
        "AND NOT EXISTS (SELECT 1 FROM objects.object_merges m WHERE "
        "m.tenant_id=o.tenant_id AND m.source_object_id=o.object_id) "
        "ORDER BY l.object_id,l.score DESC,l.evidence_id) "
        "SELECT * FROM ranked ORDER BY score DESC,object_id LIMIT 32",
        (
            query,
            tenant,
            compartments,
            actor,
            compartments,
            query,
            tenant,
            tenant,
            tenant,
            actor,
            compartments,
            tenant,
            actor,
            compartments,
            tenant,
            actor,
            compartments,
            tenant,
            list(anchors),
            actor,
            compartments,
        ),
    ).fetchall()


def _support_rows(
    cur: Cursor[dict[str, Any]],
    principal: PrincipalContext,
    key: str,
    preferred: tuple[str, ...] = (),
) -> list[dict[str, Any]]:
    tenant = principal.tenant_id
    return cur.execute(
        "SELECT DISTINCT e.evidence_id,e.evidence_sequence,"
        "array_position(%s::text[],e.evidence_id) AS preference FROM evidence.items e "
        "WHERE e.tenant_id=%s AND e.access_compartments <@ %s::text[] "
        "AND evidence.current_document_evidence_visible(e.tenant_id,e.evidence_id,"
        "%s,%s::text[]) AND e.evidence_id IN ("
        "SELECT unnest(s.evidence_ids) FROM objects.identity_definition_support s "
        "WHERE s.tenant_id=%s AND s.object_id=%s UNION "
        "SELECT b.evidence_id FROM objects.current_evidence_bindings c "
        "JOIN objects.evidence_binding_decisions b USING(tenant_id,binding_id) "
        "JOIN objects.evidence_binding_objects bo USING(tenant_id,binding_id) "
        "WHERE bo.tenant_id=%s AND bo.object_id=%s UNION "
        "SELECT unnest(s.evidence_ids) FROM objects.identity_reference_support s "
        "JOIN objects.object_source_refs r USING(tenant_id,source_reference_id) "
        "WHERE r.tenant_id=%s AND r.object_id=%s "
        "AND objects.identity_reference_visible(r.tenant_id,r.source_instance_id,"
        "r.reference_namespace,r.reference_value,%s,%s::text[]) UNION "
        "SELECT authored.evidence_id FROM objects.object_source_refs r "
        "JOIN evidence.items authored ON authored.tenant_id=r.tenant_id "
        "AND authored.source_instance_id=r.source_instance_id "
        "AND authored.author_locator=r.reference_value "
        "WHERE r.tenant_id=%s AND r.object_id=%s "
        "AND r.reference_namespace='author' "
        "AND objects.identity_reference_visible(r.tenant_id,r.source_instance_id,"
        "r.reference_namespace,r.reference_value,%s,%s::text[]) UNION "
        "SELECT sections.evidence_id FROM objects.object_source_refs r "
        "JOIN evidence.document_revisions d ON d.tenant_id=r.tenant_id "
        "AND d.source_instance_id=r.source_instance_id "
        "AND (starts_with(d.document_key,CASE r.reference_namespace "
        "WHEN 'notion.page.id' THEN 'notion:' "
        "WHEN 'fireflies.transcript.id' THEN 'fireflies:' "
        "END || r.reference_value || ':') "
        "OR (r.reference_namespace='web.url' AND d.source_locator=r.reference_value)) "
        "JOIN evidence.document_revision_sections sections "
        "ON sections.tenant_id=d.tenant_id "
        "AND sections.source_instance_id=d.source_instance_id "
        "AND sections.document_key=d.document_key "
        "AND sections.revision_key=d.revision_key "
        "WHERE r.tenant_id=%s AND r.object_id=%s "
        "AND objects.identity_reference_visible(r.tenant_id,r.source_instance_id,"
        "r.reference_namespace,r.reference_value,%s,%s::text[]) UNION "
        "SELECT primary_source.evidence_id FROM objects.object_source_refs r "
        "JOIN evidence.items primary_source ON primary_source.tenant_id=r.tenant_id "
        "AND primary_source.source_instance_id=r.source_instance_id "
        "AND primary_source.attributes @> jsonb_build_array("
        "jsonb_build_array('source_primary_reference_namespace',r.reference_namespace),"
        "jsonb_build_array('source_primary_reference_value',r.reference_value)) "
        "WHERE r.tenant_id=%s AND r.object_id=%s "
        "AND objects.identity_reference_visible(r.tenant_id,r.source_instance_id,"
        "r.reference_namespace,r.reference_value,%s,%s::text[])) "
        "ORDER BY preference NULLS LAST,e.evidence_sequence DESC LIMIT 2",
        (
            list(preferred),
            str(tenant),
            sorted(principal.compartments),
            str(principal.principal_id),
            sorted(principal.compartments),
            str(tenant),
            key,
            str(tenant),
            key,
            str(tenant),
            key,
            str(principal.principal_id),
            sorted(principal.compartments),
            str(tenant),
            key,
            str(principal.principal_id),
            sorted(principal.compartments),
            str(tenant),
            key,
            str(principal.principal_id),
            sorted(principal.compartments),
            str(tenant),
            key,
            str(principal.principal_id),
            sorted(principal.compartments),
        ),
    ).fetchall()


class IdentityReviewReader:
    def __init__(
        self, connect: ConnectionFactory, evidence: EvidenceReader, objects: ObjectRegistry
    ) -> None:
        self._connect, self._evidence, self._objects = connect, evidence, objects

    def search_sources(
        self, principal: PrincipalContext, query: str, through_sequence: int
    ) -> tuple[IdentitySource, ...]:
        """Find additional Evidence, without asserting an Object association or identity."""
        if not query.strip() or len(query) > 300:
            raise ValueError("Use a nonempty keyword query of at most 300 characters")
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cur:
            cur.execute("SET TRANSACTION READ ONLY")
            rows = cur.execute(
                "SELECT e.evidence_id FROM evidence.items e WHERE e.tenant_id=%s "
                "AND e.evidence_sequence<=%s AND e.access_compartments <@ %s::text[] "
                "AND evidence.current_document_evidence_visible(e.tenant_id,e.evidence_id,"
                "%s,%s::text[]) "
                "AND to_tsvector('simple',e.content) @@ websearch_to_tsquery('simple',%s) "
                "ORDER BY ts_rank_cd(to_tsvector('simple',e.content),"
                "websearch_to_tsquery('simple',%s),32) DESC,e.evidence_sequence DESC "
                "LIMIT 4",
                (
                    str(principal.tenant_id),
                    through_sequence,
                    sorted(principal.compartments),
                    str(principal.principal_id),
                    sorted(principal.compartments),
                    query,
                    query,
                ),
            ).fetchall()
        sources = []
        for row in rows:
            value = self._evidence.get(
                principal.tenant_id, EvidenceId(row["evidence_id"]), principal
            )
            if value is None or value.evidence_sequence > through_sequence:
                continue
            c = value.candidate
            sources.append(
                IdentitySource(
                    evidence_id=value.evidence_id,
                    text=c.content[:1200],
                    source_instance_id=str(c.source_instance_id),
                    source_item_key=c.source_item_key,
                    revision_key=c.revision_key,
                    source_locator=c.source_locator,
                    source_updated_at=c.source_updated_at,
                    attributes=c.attributes,
                )
            )
        return tuple(sources)

    def read(
        self,
        principal: PrincipalContext,
        *,
        changed_after_version: int = 0,
        after_object_id: str = "",
    ) -> IdentityReviewPopulation:
        if changed_after_version < 0:
            raise ValueError("changed_after_version must be nonnegative")
        tenant = principal.tenant_id
        version = self._objects.object_registry_version(tenant)
        if changed_after_version > version:
            raise ValueError("changed_after_version exceeds the current Registry version")
        visible = (
            "o.tenant_id=%s AND objects.identity_visible(o.tenant_id,o.object_id,%s,%s) "
            "AND NOT EXISTS (SELECT 1 FROM objects.object_merges m WHERE "
            "m.tenant_id=o.tenant_id AND m.source_object_id=o.object_id)"
        )
        scope = (str(tenant), str(principal.principal_id), sorted(principal.compartments))
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cur:
            cur.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            sequence_row = cur.execute(
                "SELECT COALESCE(max(evidence_sequence),0) AS sequence "
                "FROM evidence.items WHERE tenant_id=%s",
                (str(tenant),),
            ).fetchone()
            assert sequence_row is not None
            evidence_sequence = sequence_row["sequence"]
            changed = cur.execute(
                "SELECT o.object_id FROM objects.objects o WHERE "
                + visible
                + " AND o.object_version>%s ORDER BY o.object_version DESC,o.object_id LIMIT 2",
                (*scope, changed_after_version),
            ).fetchall()
            rotating = cur.execute(
                "SELECT o.object_id FROM objects.objects o WHERE "
                + visible
                + " AND o.object_id>%s ORDER BY o.object_id LIMIT 3",
                (*scope, after_object_id),
            ).fetchall()
            anchors = tuple(dict.fromkeys(r["object_id"] for r in (*changed, *rotating[:2])))
            anchor_objects = {
                key: self._objects.get(tenant, ObjectId(key), principal) for key in anchors
            }
            catalog_rows = cur.execute(
                "SELECT o.object_id,o.object_kind,o.normalized_name AS label "
                "FROM objects.objects o WHERE " + visible + " UNION "
                "SELECT o.object_id,o.object_kind,a.normalized_alias AS label "
                "FROM objects.objects o JOIN objects.object_aliases a USING(tenant_id,object_id) "
                "WHERE " + visible + " AND objects.identity_alias_visible("
                "a.tenant_id,a.object_id,a.normalized_alias,%s,%s::text[])",
                (*scope, *scope, str(principal.principal_id), sorted(principal.compartments)),
            ).fetchall()
            labels: dict[str, list[str]] = {}
            kinds = {}
            for row in catalog_rows:
                labels.setdefault(row["object_id"], []).append(row["label"])
                kinds[row["object_id"]] = row["object_kind"]
            frequencies: Counter[str] = Counter()
            for group in labels.values():
                frequencies.update({t for label in group for t in re.findall(r"[^\W_]+", label)})
            ranked = []
            anchor_support: dict[str, list[dict[str, Any]]] = {}
            hints: dict[str, dict[str, float]] = {}
            for key, item in anchor_objects.items():
                if item is None:
                    continue
                anchor_kind = item.kind
                names = [normalize_alias(n) for n in (item.canonical_name, *item.aliases)]
                scores = {
                    target: max(
                        _name_score(left, right, frequencies, len(labels))
                        for left in names
                        for right in group
                    )
                    for target, group in labels.items()
                    if target not in anchors
                }
                support = _support_rows(cur, principal, key)
                anchor_support[key] = support
                texts = []
                for row in support:
                    record = self._evidence.get(tenant, EvidenceId(row["evidence_id"]), principal)
                    if record is not None:
                        texts.append(_context_text(record.candidate.content))
                contextual: dict[str, float] = {}
                if sum(score >= 0.5 for score in scores.values()) < 2:
                    for hit in _context_neighbors(
                        cur, principal, anchors, "\n".join(texts), names, frequencies
                    ):
                        target = hit["object_id"]
                        if target not in labels:
                            continue
                        contextual[target] = float(hit["score"])
                        hints.setdefault(target, {})[hit["evidence_id"]] = max(
                            hints.get(target, {}).get(hit["evidence_id"], 0), float(hit["score"])
                        )
                rank_scores = {
                    target: score + (0.03 if kinds[target] == item.kind else 0)
                    for target, score in scores.items()
                }
                ordered = sorted(scores, key=lambda target: (-rank_scores[target], target))
                ranked.append(
                    (
                        [target for target in ordered if scores[target] >= 0.5],
                        sorted(
                            contextual,
                            key=lambda target: (
                                kinds[target] != anchor_kind,
                                -contextual[target],
                                target,
                            ),
                        ),
                        [target for target in ordered if 0 < scores[target] < 0.5],
                    )
                )
            neighbors: list[str] = []
            neighbor_limit = 8 - len(anchors)
            while len(neighbors) < neighbor_limit:
                added = False
                for name_choices, context_choices, weak_choices in ranked:
                    order = (name_choices, context_choices, weak_choices)
                    for choices in order:
                        while choices and choices[0] in neighbors:
                            choices.pop(0)
                        if choices and len(neighbors) < neighbor_limit:
                            neighbors.append(choices.pop(0))
                            added = True
                            break
                if not added:
                    break
            keys = (*anchors, *neighbors)
            candidates = []
            references = []
            lengths: dict[EvidenceId, int] = {}
            for key in keys:
                item = self._objects.get(tenant, ObjectId(key), principal)
                if item is None:
                    continue
                chosen_support = anchor_support.get(key)
                if chosen_support is None:
                    preferred = tuple(
                        sorted(hints.get(key, {}), key=lambda eid: (-hints[key][eid], eid))
                    )
                    chosen_support = _support_rows(cur, principal, key, preferred)
                sources = []
                for row in chosen_support:
                    value = self._evidence.get(tenant, EvidenceId(row["evidence_id"]), principal)
                    if value is None:
                        continue
                    c = value.candidate
                    lengths[value.evidence_id] = len(c.content)
                    sources.append(
                        IdentitySource(
                            evidence_id=value.evidence_id,
                            text=c.content[:1200],
                            source_instance_id=str(c.source_instance_id),
                            source_item_key=c.source_item_key,
                            revision_key=c.revision_key,
                            source_locator=c.source_locator,
                            source_updated_at=c.source_updated_at,
                            attributes=c.attributes,
                        )
                    )
                candidates.append(
                    IdentityCandidate(
                        object_id=item.object_id,
                        name=item.canonical_name,
                        kind=item.kind,
                        aliases=item.aliases,
                        evidence=tuple(sources),
                    )
                )
                refs = cur.execute(
                    "SELECT source_instance_id,reference_namespace,reference_value "
                    "FROM objects.object_source_refs WHERE tenant_id=%s AND object_id=%s "
                    "ORDER BY source_instance_id,reference_namespace,reference_value LIMIT 8",
                    (str(tenant), key),
                ).fetchall()
                offered = tuple(
                    SourceReferenceInput(
                        source_instance_id=r["source_instance_id"],
                        namespace=r["reference_namespace"],
                        value=r["reference_value"],
                    )
                    for r in refs
                )
                references.append(
                    (
                        item.object_id,
                        tuple(
                            ref
                            for ref in offered
                            if _reference_visible(cur, tenant, ref, principal)
                        ),
                    )
                )
        if self._objects.object_registry_version(tenant) != version:
            raise ValueError("Registry changed during identity review preparation; prepare again")
        return IdentityReviewPopulation(
            registry_version=version,
            evidence_sequence=evidence_sequence,
            candidates=tuple(candidates),
            source_references=tuple(references),
            source_lengths=tuple(lengths.items()),
            next_after_object_id=rotating[1]["object_id"] if len(rotating) > 2 else None,
            has_more_objects=len(rotating) > 2,
        )
