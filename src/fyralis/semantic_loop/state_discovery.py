"""Exact, access-first State discovery with reusable vectors and frozen results."""

import hashlib
import json
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Any

from psycopg import Cursor
from psycopg.rows import dict_row

from fyralis.foundation import ObjectId, PrincipalContext, TenantId
from fyralis.objects import ObjectKind, normalize_alias
from fyralis.retrieval import EmbeddingTransport, RetrievalSnapshot, rank_fusion_score
from fyralis.semantic_loop.object_states import (
    ConnectionFactory,
    DiscoveredStateEntry,
    ObjectLocalStateConflict,
    ObjectLocalStateContextObject,
    ObjectLocalStateEntryRecord,
    ObjectLocalStateSnapshot,
    ObjectLocalStateTarget,
    _entry_support_closure,
    _evidence_visible_at_snapshot,
    _state_context_objects,
    _state_record,
    _support_ancestors,
    _visible_entry_records_at_snapshot,
    _visible_evidence_ids,
)
from fyralis.semantic_loop.state_embeddings import (
    cached_state_vectors,
    cosine_similarity,
    vector_norm,
)

MAX_DISCOVERY_CANDIDATES = 4096
DISCOVERY_PAGE_SIZE = 64


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


@dataclass
class _DiscoveryCorpus:
    rows: list[dict[str, Any]]
    entries: dict[str, ObjectLocalStateEntryRecord]
    texts: dict[str, str]
    vectors: dict[str, tuple[float, ...]]
    norms: dict[str, float]


_operation: ContextVar[dict[tuple[int, str], _DiscoveryCorpus] | None] = ContextVar(
    "state_discovery_operation", default=None
)


@contextmanager
def discovery_operation() -> Iterator[None]:
    """Share one authorized candidate read only within a context preparation.

    Never reuse this corpus on a later tool call or after identity admission. Each
    new operation reauthorizes; per-question ranking and selected support checks stay
    unchanged. Context-local ownership prevents concurrent preparations sharing data.
    """
    token = _operation.set({})
    try:
        yield
    finally:
        _operation.reset(token)


def _load_corpus(
    connect: ConnectionFactory,
    transport: EmbeddingTransport,
    tenant_id: TenantId,
    principal: PrincipalContext,
    snapshot: RetrievalSnapshot,
) -> _DiscoveryCorpus:
    with connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
        rows: list[dict[str, Any]] = []
        visible_by_id: dict[str, ObjectLocalStateEntryRecord] = {}
        # Stream before hydration; authorization precedes the work bound. Never prune ranking.
        with connection.cursor(
            name="state_discovery_candidates", row_factory=dict_row
        ) as candidates:
            candidates.execute(
                """
                WITH heads AS (
                    SELECT DISTINCT ON (object_id, access_scope_digest) *
                    FROM semantic_runs.object_local_state_effects
                    WHERE tenant_id=%s AND created_at<=%s AND object_version<=%s
                      AND state_contract_version=2
                    ORDER BY object_id, access_scope_digest, state_version DESC
                )
                SELECT heads.*, entry.entry_version_id AS candidate_id,
                       entry.entry_version_id=ANY(heads.active_entry_version_ids) AS is_current,
                       object.canonical_name, object.object_kind,
                       COALESCE(aliases.aliases, ARRAY[]::text[]) AS object_aliases
                FROM heads
                JOIN semantic_runs.object_local_state_entry_versions AS entry
                  ON entry.tenant_id=heads.tenant_id AND entry.object_id=heads.object_id
                 AND entry.access_scope_digest=heads.access_scope_digest
                JOIN semantic_runs.object_local_state_effects AS formation
                  ON formation.tenant_id=entry.tenant_id
                 AND formation.effect_id=entry.formation_effect_id
                JOIN objects.objects AS object
                  ON object.tenant_id=heads.tenant_id AND object.object_id=heads.object_id
                LEFT JOIN LATERAL (
                    SELECT array_agg(alias.alias ORDER BY alias.normalized_alias) AS aliases
                    FROM objects.object_aliases AS alias
                    WHERE alias.tenant_id=object.tenant_id AND alias.object_id=object.object_id
                      AND alias.created_registry_version<=%s
                      AND objects.identity_alias_visible(
                          alias.tenant_id,alias.object_id,alias.normalized_alias,%s,%s::text[])
                ) AS aliases ON TRUE
                WHERE objects.identity_visible(object.tenant_id,object.object_id,%s,%s::text[])
                  AND entry.statement IS NOT NULL AND entry.dimension IS NOT NULL
                  AND formation.created_at<=%s AND formation.object_version<=%s
                  AND NOT EXISTS (
                      SELECT 1 FROM objects.object_merges AS merge
                      WHERE merge.tenant_id=heads.tenant_id
                        AND merge.source_object_id=heads.object_id
                        AND merge.object_registry_version<=%s
                  )
                ORDER BY heads.object_id, entry.entry_version_id
            """,
                (
                    str(tenant_id),
                    snapshot.frozen_at,
                    snapshot.object_cutoff_version,
                    snapshot.object_cutoff_version,
                    str(principal.principal_id),
                    sorted(principal.compartments),
                    str(principal.principal_id),
                    sorted(principal.compartments),
                    snapshot.frozen_at,
                    snapshot.object_cutoff_version,
                    snapshot.object_cutoff_version,
                ),
            )
            while page := candidates.fetchmany(DISCOVERY_PAGE_SIZE):
                visible = _visible_entry_records_at_snapshot(
                    cursor,
                    tenant_id,
                    principal,
                    snapshot,
                    tuple(row["candidate_id"] for row in page),
                )
                visible_by_id.update((entry.entry_version_id, entry) for entry in visible)
                if len(visible_by_id) > MAX_DISCOVERY_CANDIDATES:
                    raise ObjectLocalStateConflict(
                        f"exact State discovery exceeds the {MAX_DISCOVERY_CANDIDATES} "
                        "authorized-candidate work bound"
                    )
                rows.extend(row for row in page if row["candidate_id"] in visible_by_id)
        visible = tuple(visible_by_id.values())
        # Names are only drawn from the support-grounded identities of authorized entries.
        ids = sorted({str(x) for entry in visible for x in entry.full_support_grounded_object_ids})
        cursor.execute(
            "SELECT object_id, canonical_name FROM objects.objects "
            "WHERE tenant_id=%s AND object_id=ANY(%s) AND created_registry_version<=%s",
            (str(tenant_id), ids, snapshot.object_cutoff_version),
        )
        names = {row["object_id"]: row["canonical_name"] for row in cursor.fetchall()}
    text_by_id = {}
    for row in rows:
        entry = visible_by_id[row["candidate_id"]]
        participants = ", ".join(
            names[x] for x in entry.full_support_grounded_object_ids if x in names
        )
        text_by_id[entry.entry_version_id] = (
            f"Owner: {row['canonical_name']}\nParticipants: {participants}\n"
            f"{entry.dimension}: {entry.statement}"
        )
    texts = tuple(dict.fromkeys(text_by_id.values()))
    vectors = cached_state_vectors(connect, transport, tenant_id, texts)
    vectors_by_digest = {_digest(text): vector for text, vector in zip(texts, vectors, strict=True)}
    return _DiscoveryCorpus(
        rows,
        visible_by_id,
        text_by_id,
        vectors_by_digest,
        {key: vector_norm(value) for key, value in vectors_by_digest.items()},
    )


def _corpus(
    connect: ConnectionFactory,
    transport: EmbeddingTransport,
    tenant_id: TenantId,
    principal: PrincipalContext,
    snapshot: RetrievalSnapshot,
) -> _DiscoveryCorpus:
    operation = _operation.get()
    # Query text, seeds and selection limits do not change the candidate universe.
    # Database, tenant, reader, complete snapshot and vector model do.
    key = (
        id(connect),
        json.dumps(
            {
                "tenant": str(tenant_id),
                "principal": principal.model_dump(mode="json"),
                "snapshot": snapshot.model_dump(mode="json"),
                "model": transport.model_digest,
            },
            sort_keys=True,
        ),
    )
    if operation is not None and key in operation:
        return operation[key]
    value = _load_corpus(connect, transport, tenant_id, principal, snapshot)
    if operation is not None:
        operation[key] = value
    return value


def _authorize_result(
    cursor: Cursor[dict[str, Any]],
    tenant_id: TenantId,
    principal: PrincipalContext,
    snapshot: RetrievalSnapshot,
    result: ObjectLocalStateSnapshot,
) -> None:
    """Authorize the exact result freshly, with batched identity/alias/support checks."""
    records: tuple[ObjectLocalStateTarget | ObjectLocalStateContextObject, ...] = (
        *result.targets,
        *result.context_objects,
    )
    identities = {str(item.object_id) for item in records}
    if identities:
        cursor.execute(
            "SELECT object_id FROM objects.objects WHERE tenant_id=%s "
            "AND object_id=ANY(%s::text[]) "
            "AND objects.identity_visible(tenant_id,object_id,%s,%s::text[])",
            (
                str(tenant_id),
                sorted(identities),
                str(principal.principal_id),
                sorted(principal.compartments),
            ),
        )
        if {row["object_id"] for row in cursor.fetchall()} != identities:
            raise ObjectLocalStateConflict("cached State discovery identity unavailable")
    aliases = sorted(
        {
            (str(item.object_id), normalize_alias(alias))
            for item in records
            for alias in item.aliases
        }
    )
    if aliases:
        cursor.execute(
            "SELECT object_id, alias FROM unnest(%s::text[],%s::text[]) "
            "AS issued(object_id,alias) WHERE "
            "objects.identity_alias_visible(%s,object_id,alias,%s,%s::text[])",
            (
                [owner for owner, _ in aliases],
                [alias for _, alias in aliases],
                str(tenant_id),
                str(principal.principal_id),
                sorted(principal.compartments),
            ),
        )
        if {(row["object_id"], row["alias"]) for row in cursor.fetchall()} != set(aliases):
            raise ObjectLocalStateConflict("cached State discovery alias unavailable")
    support_ids = tuple(
        dict.fromkeys(
            evidence_id
            for hit in result.discovered_entries
            for evidence_id in (*hit.entry.full_support_evidence_ids, *hit.neighboring_evidence_ids)
        )
    )
    if support_ids and not _evidence_visible_at_snapshot(
        cursor, tenant_id, principal, snapshot, support_ids
    ):
        raise ObjectLocalStateConflict("cached State discovery support unavailable")


def discover_state(
    connect: ConnectionFactory,
    transport: EmbeddingTransport,
    tenant_id: TenantId,
    principal: PrincipalContext,
    snapshot: RetrievalSnapshot,
    question: str,
    *,
    seed_object_ids: tuple[ObjectId, ...],
    max_objects: int,
    max_entries: int,
    max_characters: int,
) -> ObjectLocalStateSnapshot:
    if transport.dimensions != 512:
        raise ValueError("State discovery requires 512-dimensional embeddings")
    request_digest = _digest(
        json.dumps(
            {
                "version": "state-discovery-v4",
                "model": transport.model_digest,
                "principal": principal.model_dump(mode="json"),
                "snapshot": snapshot.model_dump(mode="json"),
                "question": question,
                "seeds": list(seed_object_ids),
                "budget": [max_objects, max_entries, max_characters],
            },
            sort_keys=True,
        )
    )
    with connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
        cursor.execute(
            "SELECT result_json FROM retrieval.state_discovery_results "
            "WHERE tenant_id=%s AND request_digest=%s",
            (str(tenant_id), request_digest),
        )
        cached = cursor.fetchone()
        if cached is not None:
            result = ObjectLocalStateSnapshot.model_validate_json(json.dumps(cached["result_json"]))
            _authorize_result(cursor, tenant_id, principal, snapshot, result)
            return result
    corpus = _corpus(connect, transport, tenant_id, principal, snapshot)
    rows, visible_by_id, text_by_id = corpus.rows, corpus.entries, corpus.texts
    vectors_by_digest, norms_by_digest = corpus.vectors, corpus.norms
    query = (
        cached_state_vectors(connect, transport, tenant_id, (question,))[0]
        if question.strip() and rows
        else None
    )
    query_norm = None if query is None else vector_norm(query)
    seeds = set(seed_object_ids)
    ranks: dict[str, list[int]] = {row["candidate_id"]: [] for row in rows}
    semantic: list[tuple[float, str]] = []
    structural: list[tuple[float, str]] = []
    for row in rows:
        key = row["candidate_id"]
        entry = visible_by_id[key]
        text = text_by_id[key]
        vector = vectors_by_digest[_digest(text)]
        if query:
            cosine = cosine_similarity(
                query, vector, left_norm=query_norm, right_norm=norms_by_digest[_digest(text)]
            )
            if cosine > 0:
                semantic.append((cosine, key))
        if seeds & {ObjectId(row["object_id"]), *entry.full_support_grounded_object_ids}:
            structural.append((1.0, key))
    for pathway in (semantic, structural):
        previous_score = None
        rank = 0
        for position, (score, key) in enumerate(
            sorted(pathway, key=lambda item: (-item[0], item[1])), 1
        ):
            # Equal relevance must receive equal votes; IDs only break final ties.
            if score != previous_score:
                rank = position
                previous_score = score
            ranks[key].append(rank)
    scores = {key: rank_fusion_score(values) for key, values in ranks.items()}
    ranked = sorted(rows, key=lambda row: (-scores[row["candidate_id"]], row["candidate_id"]))
    selected: list[DiscoveredStateEntry] = []
    owners: set[ObjectId] = set()
    characters = 0
    omissions: set[str] = set()
    # Avoid issuing conflicting current heads for one owner from distinct access scopes.
    scopes: dict[ObjectId, str] = {}
    for row in ranked:
        if scores[row["candidate_id"]] == 0:
            continue
        entry = visible_by_id[row["candidate_id"]]
        owner = ObjectId(row["object_id"])
        cost = len(entry.statement) + len(entry.dimension or "")
        if entry.capability is not None:
            cost += len(entry.capability.model_dump_json())
        if (
            len(selected) >= max_entries
            or characters + cost > max_characters
            or (owner not in owners and len(owners) >= max_objects)
        ):
            omissions.add("result_budget")
            continue
        if owner in scopes and scopes[owner] != row["access_scope_digest"]:
            omissions.add("alternate_access_scope")
            continue
        scopes[owner] = row["access_scope_digest"]
        owners.add(owner)
        characters += cost
        selected.append(
            DiscoveredStateEntry(object_id=owner, entry=entry, is_current=row["is_current"])
        )
    targets = []
    for owner in sorted(owners, key=str):
        head = next(
            row
            for row in rows
            if row["object_id"] == owner and row["access_scope_digest"] == scopes[owner]
        )
        entries = tuple(hit.entry for hit in selected if hit.object_id == owner and hit.is_current)
        targets.append(
            ObjectLocalStateTarget(
                object_id=owner,
                object_version=head["object_version"],
                canonical_name=head["canonical_name"],
                aliases=tuple(head["object_aliases"]),
                object_kind=ObjectKind(head["object_kind"]),
                state_access_scope_digest=scopes[owner],
                write_scope="visible_support_only",
                current=_state_record(head, active_entries=entries),
            )
        )
    with connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
        neighbors: dict[str, list[dict[str, Any]]] = {}
        if selected:
            cursor.execute(
                """SELECT picked.selected_id, entry.*
                FROM unnest(%s::text[],%s::text[],%s::int[])
                     AS picked(selected_id,entry_id,entry_version)
                JOIN semantic_runs.object_local_state_entry_versions AS entry
                  ON entry.tenant_id=%s AND entry.entry_id=picked.entry_id
                 AND entry.entry_version IN (picked.entry_version-1,picked.entry_version+1)
                JOIN semantic_runs.object_local_state_effects AS formation
                  ON formation.tenant_id=entry.tenant_id
                 AND formation.effect_id=entry.formation_effect_id
                WHERE formation.created_at<=%s AND formation.object_version<=%s
                ORDER BY picked.selected_id,entry.entry_version
                """,
                (
                    [hit.entry.entry_version_id for hit in selected],
                    [hit.entry.entry_id for hit in selected],
                    [hit.entry.entry_version for hit in selected],
                    str(tenant_id),
                    snapshot.frozen_at,
                    snapshot.object_cutoff_version,
                ),
            )
            neighbor_rows = cursor.fetchall()
            ancestors = _support_ancestors(cursor, tenant_id, neighbor_rows)
            support_by_version = {
                row["entry_version_id"]: _entry_support_closure(cursor, tenant_id, row, ancestors)[
                    0
                ]
                for row in neighbor_rows
            }
            support_ids = tuple(
                dict.fromkeys(
                    evidence_id
                    for support in support_by_version.values()
                    for evidence_id in support
                )
            )
            visible_support = (
                _visible_evidence_ids(cursor, tenant_id, principal, support_ids, snapshot=snapshot)
                if support_ids
                else set()
            )
            for row in neighbor_rows:
                if set(support_by_version[row["entry_version_id"]]) <= visible_support:
                    neighbors.setdefault(row["selected_id"], []).append(row)
        else:
            support_by_version = {}
        expanded = [
            hit.model_copy(
                update={
                    "neighboring_evidence_ids": tuple(
                        dict.fromkeys(
                            evidence_id
                            for row in neighbors.get(hit.entry.entry_version_id, ())
                            for evidence_id in support_by_version[row["entry_version_id"]]
                        )
                    )
                }
            )
            for hit in selected
        ]
        result = ObjectLocalStateSnapshot(
            access_scope_digest=snapshot.access_scope_digest,
            targets=tuple(targets),
            context_objects=_state_context_objects(
                cursor, tenant_id, snapshot, tuple(targets), principal
            ),
            discovered_entries=tuple(expanded),
            discovery_omissions=tuple(sorted(omissions)),
        )
        _authorize_result(cursor, tenant_id, principal, snapshot, result)
        cursor.execute(
            "INSERT INTO retrieval.state_discovery_results VALUES (%s,%s,%s::jsonb) "
            "ON CONFLICT DO NOTHING",
            (str(tenant_id), request_digest, result.model_dump_json(exclude_unset=True)),
        )
        cursor.execute(
            "SELECT result_json FROM retrieval.state_discovery_results "
            "WHERE tenant_id=%s AND request_digest=%s",
            (str(tenant_id), request_digest),
        )
        stored = cursor.fetchone()
        assert stored is not None
        return ObjectLocalStateSnapshot.model_validate_json(json.dumps(stored["result_json"]))
