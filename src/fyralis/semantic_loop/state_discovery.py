"""Exact, access-first State discovery with reusable vectors and frozen results."""

import hashlib
import json
import math
import re
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Any

from psycopg import Connection
from psycopg.rows import dict_row

from fyralis.foundation import (
    EvidenceId,
    ObjectId,
    PrincipalContext,
    RedactedProviderError,
    TenantId,
)
from fyralis.objects import (
    ObjectKind,
    normalize_alias,
    visible_identity_family_members,
    visible_identity_representatives,
    visible_identity_rows,
)
from fyralis.retrieval import EmbeddingTransport, RetrievalSnapshot
from fyralis.semantic_loop.object_states import (
    ConnectionFactory,
    DiscoveredStateEntry,
    ObjectLocalStateConflict,
    ObjectLocalStateEntryRecord,
    ObjectLocalStateSnapshot,
    ObjectLocalStateTarget,
    _entry_support_closure,
    _evidence_visible_at_snapshot,
    _state_context_objects,
    _state_record,
    _visible_entry_records_at_snapshot,
)

MAX_DISCOVERY_CANDIDATES = 4096
DISCOVERY_PAGE_SIZE = 64
_CACHE_CUTOFF = "statement_timestamp() - interval '30 days'"


def expire_discovery_results(connection: Connection[Any], tenant_id: TenantId, limit: int) -> int:
    """Retire a bounded batch of derived results without touching their source data or vectors."""
    return connection.execute(
        "DELETE FROM retrieval.state_discovery_results r USING ("
        "SELECT request_digest FROM retrieval.state_discovery_results "
        f"WHERE tenant_id=%s AND created_at <= {_CACHE_CUTOFF} "
        "ORDER BY created_at,request_digest LIMIT %s FOR UPDATE SKIP LOCKED"
        ") aged WHERE r.tenant_id=%s AND r.request_digest=aged.request_digest",
        (str(tenant_id), limit, str(tenant_id)),
    ).rowcount


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _vectors(
    transport: EmbeddingTransport, texts: tuple[str, ...]
) -> tuple[tuple[float, ...], ...]:
    try:
        vectors = transport.embed(texts)
    except RedactedProviderError as error:
        raise ObjectLocalStateConflict(
            f"State discovery embedding provider unavailable: {error}"
        ) from None
    except Exception:
        raise ObjectLocalStateConflict("State discovery embedding provider unavailable") from None
    if len(vectors) != len(texts):
        raise ObjectLocalStateConflict("State discovery vector count mismatch")
    for vector in vectors:
        if len(vector) != 512 or not all(math.isfinite(x) for x in vector) or not any(vector):
            raise ObjectLocalStateConflict("State discovery invalid vector")
    return vectors


@dataclass(frozen=True)
class _DiscoveryCorpus:
    rows: list[dict[str, Any]]
    entries: dict[str, ObjectLocalStateEntryRecord]
    texts: dict[str, str]
    vectors: dict[str, tuple[float, ...]]


_operation: ContextVar[dict[tuple[int, str], _DiscoveryCorpus] | None] = ContextVar(
    "state_discovery_operation", default=None
)


@contextmanager
def discovery_operation() -> Iterator[None]:
    """Share candidate work only within one context preparation.

    A later preparation or tool call must load a fresh authorized corpus. Query
    ranking, seed expansion, result budgets and final read checks remain separate.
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
                       object.object_version AS target_object_version,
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
                  AND object.created_registry_version<=%s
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
                page = visible_identity_rows(
                    cursor,
                    page,
                    tenant_id,
                    principal,
                    snapshot.evidence_cutoff_sequence,
                    alias_field="object_aliases",
                )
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
        # Keep interpretive participants labeled separately from source-grounded identities.
        ids = sorted(
            {
                str(x)
                for entry in visible
                for x in (*entry.full_support_grounded_object_ids, *entry.contextual_object_ids)
            }
        )
        cursor.execute(
            "SELECT object_id, canonical_name FROM objects.objects "
            "WHERE tenant_id=%s AND object_id=ANY(%s) AND created_registry_version<=%s",
            (str(tenant_id), ids, snapshot.object_cutoff_version),
        )
        names = {
            row["object_id"]: row["canonical_name"]
            for row in visible_identity_rows(
                cursor, cursor.fetchall(), tenant_id, principal, snapshot.evidence_cutoff_sequence
            )
        }
    text_by_id = {}
    for row in rows:
        entry = visible_by_id[row["candidate_id"]]
        participants = ", ".join(
            names[x] for x in entry.full_support_grounded_object_ids if x in names
        )
        contextual = ", ".join(names[x] for x in entry.contextual_object_ids if x in names)
        text_by_id[entry.entry_version_id] = (
            f"Owner: {row['canonical_name']}\nSource participants: {participants}\n"
            f"Contextual participants: {contextual}\n"
            f"{entry.dimension}: {entry.statement}"
        )
    texts = tuple(dict.fromkeys(text_by_id.values()))
    vectors_by_digest: dict[str, tuple[float, ...]] = {}
    with connect() as connection, connection.cursor() as cursor:
        cursor.execute(
            "SELECT text_digest, embedding FROM retrieval.state_text_embeddings "
            "WHERE tenant_id=%s AND model_digest=%s AND text_digest=ANY(%s)",
            (str(tenant_id), transport.model_digest, [_digest(text) for text in texts]),
        )
        vectors_by_digest = {row[0]: tuple(row[1]) for row in cursor.fetchall()}
    missing = tuple(text for text in texts if _digest(text) not in vectors_by_digest)
    for offset in range(0, len(missing), 100):
        batch = missing[offset : offset + 100]
        vectors = _vectors(transport, batch)
        with connect() as connection, connection.cursor() as cursor:
            for text, vector in zip(batch, vectors, strict=True):
                key = _digest(text)
                cursor.execute(
                    "INSERT INTO retrieval.state_text_embeddings VALUES (%s,%s,%s,%s) "
                    "ON CONFLICT DO NOTHING",
                    (str(tenant_id), transport.model_digest, key, list(vector)),
                )
                # Use the winning persisted vector if another request populated it concurrently.
                cursor.execute(
                    "SELECT embedding FROM retrieval.state_text_embeddings "
                    "WHERE tenant_id=%s AND model_digest=%s AND text_digest=%s",
                    (str(tenant_id), transport.model_digest, key),
                )
                stored = cursor.fetchone()
                assert stored is not None
                vectors_by_digest[key] = tuple(stored[0])
    return _DiscoveryCorpus(rows, visible_by_id, text_by_id, vectors_by_digest)


def _corpus(
    connect: ConnectionFactory,
    transport: EmbeddingTransport,
    tenant_id: TenantId,
    principal: PrincipalContext,
    snapshot: RetrievalSnapshot,
) -> _DiscoveryCorpus:
    operation = _operation.get()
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
    cursor: Any,
    tenant_id: TenantId,
    principal: PrincipalContext,
    snapshot: RetrievalSnapshot,
    result: ObjectLocalStateSnapshot,
) -> None:
    """Reauthorize each delivered result even when candidate work is shared."""
    identities = {item.object_id for item in result.targets} | {
        item.object_id for item in result.context_objects
    }
    if (
        set(
            visible_identity_representatives(
                cursor, tenant_id, principal, tuple(identities), snapshot.object_cutoff_version
            )
        )
        != identities
    ):
        raise ObjectLocalStateConflict("cached State discovery identity unavailable")
    alias_sets = [(item.object_id, item.aliases) for item in result.targets]
    alias_sets.extend((item.object_id, item.aliases) for item in result.context_objects)
    for identity, aliases in alias_sets:
        for alias in aliases:
            cursor.execute(
                "SELECT objects.identity_alias_visible(%s,%s,%s,%s,%s::text[])",
                (
                    str(tenant_id),
                    str(identity),
                    normalize_alias(alias),
                    str(principal.principal_id),
                    sorted(principal.compartments),
                ),
            )
            visibility = cursor.fetchone()
            if visibility is None or not visibility["identity_alias_visible"]:
                raise ObjectLocalStateConflict("cached State discovery alias unavailable")
    for hit in result.discovered_entries:
        if not _evidence_visible_at_snapshot(
            cursor,
            tenant_id,
            principal,
            snapshot,
            tuple(
                dict.fromkeys((*hit.entry.full_support_evidence_ids, *hit.neighboring_evidence_ids))
            ),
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
                "version": "state-discovery-v6-need-attribution",
                "model": transport.model_digest,
                "principal": principal.model_dump(mode="json"),
                # Discovery stores canonical IDs. Each caller issues its own scoped handles.
                "snapshot": snapshot.model_dump(mode="json", exclude={"scope_id"}),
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
            f"WHERE tenant_id=%s AND request_digest=%s AND created_at > {_CACHE_CUTOFF}",
            (str(tenant_id), request_digest),
        )
        cached = cursor.fetchone()
        if cached is not None:
            result = ObjectLocalStateSnapshot.model_validate_json(json.dumps(cached["result_json"]))
            _authorize_result(cursor, tenant_id, principal, snapshot, result)
            return result
    corpus = _corpus(connect, transport, tenant_id, principal, snapshot)
    rows, visible_by_id, text_by_id = corpus.rows, corpus.entries, corpus.texts
    vectors_by_digest = corpus.vectors
    with connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
        seed_object_ids = visible_identity_family_members(
            cursor, tenant_id, principal, seed_object_ids, snapshot.object_cutoff_version
        )
    query = _vectors(transport, (question,))[0] if question.strip() and rows else None
    query_norm = math.sqrt(sum(x * x for x in query)) if query else 1.0
    tokens = set(re.findall(r"\w+", question.casefold()))
    seeds = set(seed_object_ids)
    scores: dict[str, float] = {row["candidate_id"]: 0.0 for row in rows}
    semantic: list[tuple[float, str]] = []
    lexical: list[tuple[float, str]] = []
    structural: list[tuple[float, str]] = []
    for row in rows:
        key = row["candidate_id"]
        entry = visible_by_id[key]
        text = text_by_id[key]
        vector = vectors_by_digest[_digest(text)]
        if query:
            cosine = sum(a * b for a, b in zip(query, vector, strict=True)) / (
                query_norm * math.sqrt(sum(x * x for x in vector))
            )
            semantic.append((cosine, key))
        overlap = len(tokens & set(re.findall(r"\w+", text.casefold())))
        if overlap:
            lexical.append((float(overlap), key))
        if seeds & {
            ObjectId(row["object_id"]),
            *entry.full_support_grounded_object_ids,
            *entry.contextual_object_ids,
        }:
            structural.append((1.0, key))
    for pathway in (semantic, lexical, structural):
        previous_score = None
        rank = 0
        for position, (score, key) in enumerate(
            sorted(pathway, key=lambda item: (-item[0], item[1])), 1
        ):
            # Equal relevance must receive equal votes; IDs only break final ties.
            if score != previous_score:
                rank = position
                previous_score = score
            scores[key] += 1 / (60 + rank)
    ranked = sorted(rows, key=lambda row: (-scores[row["candidate_id"]], row["candidate_id"]))
    semantic_matches = {key for score, key in semantic if score > 0}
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
            DiscoveredStateEntry(
                object_id=owner,
                entry=entry,
                is_current=row["is_current"],
                semantic_query_digests=(_digest(question),)
                if row["candidate_id"] in semantic_matches
                else (),
            )
        )
    with connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
        representatives = visible_identity_representatives(
            cursor, tenant_id, principal, tuple(owners), snapshot.object_cutoff_version
        )
        if set(representatives) != owners:
            raise ObjectLocalStateConflict("cached State discovery identity unavailable")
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
                representative_object_id=(
                    representatives[owner] if representatives[owner] != owner else None
                ),
                object_version=head["target_object_version"],
                canonical_name=head["canonical_name"],
                aliases=tuple(head["object_aliases"]),
                object_kind=ObjectKind(head["object_kind"]),
                state_access_scope_digest=scopes[owner],
                write_scope="visible_support_only",
                current=_state_record(head, active_entries=entries),
            )
        )
    with connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
        expanded = []
        for hit in selected:
            cursor.execute(
                """
                SELECT entry.* FROM semantic_runs.object_local_state_entry_versions AS entry
                JOIN semantic_runs.object_local_state_effects AS formation
                  ON formation.tenant_id=entry.tenant_id
                 AND formation.effect_id=entry.formation_effect_id
                WHERE entry.tenant_id=%s AND entry.entry_id=%s
                  AND entry.entry_version IN (%s,%s)
                  AND formation.created_at<=%s AND formation.object_version<=%s
                ORDER BY entry.entry_version
            """,
                (
                    str(tenant_id),
                    hit.entry.entry_id,
                    hit.entry.entry_version - 1,
                    hit.entry.entry_version + 1,
                    snapshot.frozen_at,
                    snapshot.object_cutoff_version,
                ),
            )
            neighboring: list[EvidenceId] = []
            for neighbor in cursor.fetchall():
                support, _ = _entry_support_closure(cursor, tenant_id, neighbor)
                if _evidence_visible_at_snapshot(cursor, tenant_id, principal, snapshot, support):
                    neighboring.extend(support)
            expanded.append(
                hit.model_copy(
                    update={
                        "neighboring_evidence_ids": tuple(dict.fromkeys(neighboring)),
                    }
                )
            )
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
            "INSERT INTO retrieval.state_discovery_results (tenant_id, request_digest, result_json) "
            "VALUES (%s,%s,%s::jsonb) ON CONFLICT (tenant_id,request_digest) DO UPDATE "
            "SET result_json=excluded.result_json, created_at=excluded.created_at "
            f"WHERE state_discovery_results.created_at <= {_CACHE_CUTOFF} RETURNING 1",
            (str(tenant_id), request_digest, result.model_dump_json(exclude_unset=True)),
        )
        if cursor.fetchone() is not None:
            expire_discovery_results(connection, tenant_id, limit=1)
            return result
        # Another lookup published its current result first.
        stored = cursor.execute(
            "SELECT result_json FROM retrieval.state_discovery_results "
            "WHERE tenant_id=%s AND request_digest=%s",
            (str(tenant_id), request_digest),
        ).fetchone()
        assert stored is not None
        result = ObjectLocalStateSnapshot.model_validate_json(json.dumps(stored["result_json"]))
        _authorize_result(cursor, tenant_id, principal, snapshot, result)
        return result
