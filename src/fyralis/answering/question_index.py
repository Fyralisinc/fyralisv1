"""Derived question vectors in the existing State embedding cache.

Preparation is explicit. Interactive lookup embeds only the question, never a cold
company corpus. Rankings nominate current State versions; native readers authorize
those versions and their complete support before any answer can be released.
"""

import hashlib
import math
import re
from collections import Counter
from collections.abc import Callable
from threading import Lock
from typing import Any

from psycopg import Connection

from fyralis.foundation import PrincipalContext, TenantId
from fyralis.retrieval import EmbeddingTransport, RetrievalSnapshot
from fyralis.semantic_loop import PostgresObjectLocalStateStore, explicit_month_days
from fyralis.semantic_loop import validate_state_vectors as _vectors

ConnectionFactory = Callable[[], Connection[Any]]

_PREFIX = "ask-question-v1\n"


def _key(text: str) -> str:
    return hashlib.sha256((_PREFIX + text).encode()).hexdigest()


def _answer_text(question: str, statement: str) -> str:
    return "Answer context:\n" + question + "\n" + statement


def _unit(vector: tuple[float, ...]) -> tuple[float, ...]:
    norm = math.sqrt(math.sumprod(vector, vector))
    return tuple(x / norm for x in vector)


# Near matches that change requested scope must go to reasoning. These are guards,
# not a claim that cosine distance proves entailment. The matched question is public.
_SCOPE = frozenset(
    [
        "all",
        "every",
        "any",
        "only",
        "current",
        "latest",
        "now",
        "today",
        "historical",
        "before",
        "after",
        "between",
        "since",
        "until",
        "not",
        "never",
        "no",
        "completed",
        "complete",
        "approved",
        "approve",
        "proposed",
        "propose",
        "rejected",
        "reject",
        "planned",
        "plan",
        "delivered",
        "deliver",
        "implemented",
        "implement",
        "verified",
        "confirmed",
        "agreed",
        "accepted",
        "signed",
        "issued",
        "actual",
        "achieved",
        "expected",
        "forecast",
        "remaining",
        "still",
        "unresolved",
        "open",
        "closed",
        "why",
        "who",
        "when",
        "how",
        "what",
        "which",
        "and",
        "or",
        "whether",
        "if",
    ]
)


def compatible_question(question: str, candidate: str) -> bool:
    def words(text: str) -> list[str]:
        return re.findall(r"[a-z]+(?:-[0-9]+)?|[0-9]+", text.casefold())

    q, c = words(question), words(candidate)
    # Preserve dates, ticket numbers, negation, tense, quantifiers and task relation.
    if [x for x in q if any(v.isdigit() for v in x)] != [
        x for x in c if any(v.isdigit() for v in x)
    ]:
        return False
    if Counter("what" if x == "which" else x for x in q if x in _SCOPE) != Counter(
        "what" if x == "which" else x for x in c if x in _SCOPE
    ):
        return False
    if set(q) & {"is", "are", "does", "did", "was", "were"} != set(c) & {
        "is",
        "are",
        "does",
        "did",
        "was",
        "were",
    }:
        return False

    # Entity order matters for subject/object roles. Preserve proper names and acronyms.
    def entities(text: str) -> list[str]:
        return [
            x.casefold()
            for x in re.findall(r"\b[A-Z][\w-]*\b", text)
            if x.casefold()
            not in {
                "what",
                "which",
                "how",
                "why",
                "who",
                "when",
                "the",
                "a",
                "an",
                "can",
                "could",
                "please",
            }
        ]

    return entities(question) == entities(candidate)


class QuestionIndex:
    def __init__(self, connect: ConnectionFactory, transport: EmbeddingTransport) -> None:
        if transport.dimensions != 512:
            raise ValueError("Ask question index requires existing 512-dimensional embeddings")
        self._connect, self._transport = connect, transport
        self._lock = Lock()
        self._catalog: dict[
            str,
            tuple[
                Any,
                tuple[
                    tuple[
                        str,
                        str,
                        tuple[float, ...],
                        tuple[float, ...] | None,
                        frozenset[tuple[int, int]],
                    ],
                    ...,
                ],
            ],
        ] = {}

    def _cached(
        self, tenant: TenantId, texts: tuple[str, ...], *, prepare: bool
    ) -> dict[str, tuple[float, ...]]:
        keys = {_key(text): text for text in texts}
        with self._connect() as c:
            rows = c.execute(
                """
                SELECT text_digest, embedding FROM retrieval.state_text_embeddings WHERE
                tenant_id=%s AND model_digest=%s AND text_digest=ANY(%s)
                """,
                (str(tenant), self._transport.model_digest, list(keys)),
            ).fetchall()
        vectors = {key: tuple(value) for key, value in rows}
        missing = tuple(text for key, text in keys.items() if key not in vectors)
        if missing and prepare:
            for start in range(0, len(missing), 100):
                batch = missing[start : start + 100]
                result = _vectors(self._transport, batch)
                with self._connect() as c:
                    for text, vector in zip(batch, result, strict=True):
                        c.execute(
                            """
                            INSERT INTO retrieval.state_text_embeddings
                            VALUES (%s,%s,%s,%s) ON CONFLICT
                            DO NOTHING
                            """,
                            (str(tenant), self._transport.model_digest, _key(text), list(vector)),
                        )
                        vectors[_key(text)] = vector
        return vectors

    def prepare(
        self,
        tenant: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        states: PostgresObjectLocalStateStore,
    ) -> dict[str, int]:
        records = states.lookup_answers(tenant, principal, snapshot, "", all_current=True)
        questions = {r.entry.dimension for r in records if r.entry.dimension}
        texts = tuple(
            sorted(
                questions
                | {
                    _answer_text(r.entry.dimension, r.entry.statement)
                    for r in records
                    if r.entry.dimension
                }
            )
        )
        vectors = self._cached(tenant, texts, prepare=True)
        self._catalog.pop(str(tenant), None)
        return {"authorized_questions": len(questions), "prepared_vectors": len(vectors)}

    def warm(self, tenant: TenantId) -> None:
        """Load only prepared vectors before readiness; this performs no inference."""
        with self._lock, self._connect() as c:
            stamp = c.execute(
                """
                    SELECT count(*),max(created_at) FROM
                    semantic_runs.object_local_state_effects WHERE tenant_id=%s
                    """,
                (str(tenant),),
            ).fetchone()
            cached = self._catalog.get(str(tenant))
            if cached is None or cached[0] != stamp:
                rows = c.execute(
                    """
                        WITH heads AS (SELECT DISTINCT ON (object_id,access_scope_digest)
                        tenant_id,object_id,access_scope_digest,active_entry_version_ids
                        FROM semantic_runs.object_local_state_effects WHERE tenant_id=%s AND
                        state_contract_version=2 ORDER BY
                        object_id,access_scope_digest,state_version DESC) SELECT DISTINCT
                        e.entry_version_id,e.dimension,e.statement FROM heads h JOIN
                        semantic_runs.object_local_state_entry_versions e ON
                        e.tenant_id=h.tenant_id AND e.object_id=h.object_id AND
                        e.access_scope_digest=h.access_scope_digest AND
                        e.entry_version_id=ANY(h.active_entry_version_ids) WHERE e.dimension IS
                        NOT NULL
                        """,
                    (str(tenant),),
                ).fetchall()
                vectors = self._cached(
                    tenant,
                    tuple(
                        text for _, q, statement in rows for text in (q, _answer_text(q, statement))
                    ),
                    prepare=False,
                )
                corpus = tuple(
                    (
                        entry,
                        q,
                        _unit(vectors[_key(q)]),
                        (
                            _unit(vectors[_key(_answer_text(q, statement))])
                            if _key(_answer_text(q, statement)) in vectors
                            else None
                        ),
                        explicit_month_days(q + " " + statement),
                    )
                    for entry, q, statement in rows
                    if _key(q) in vectors
                )
                self._catalog[str(tenant)] = (stamp, corpus)
            corpus = self._catalog[str(tenant)][1]

    def nominate(
        self,
        tenant: TenantId,
        question: str,
        *,
        answer_context: bool = False,
        limit: int = 8,
    ) -> tuple[tuple[str, str, float], ...]:
        self.warm(tenant)
        with self._lock:
            corpus = self._catalog[str(tenant)][1]
        if not corpus:
            return ()
        query = self._cached(tenant, (question,), prepare=True)
        vector = _unit(query[_key(question)])
        dates = explicit_month_days(question)
        scores = [
            (
                entry,
                q,
                max(
                    math.sumprod(vector, v),
                    math.sumprod(vector, answer) if answer_context and answer is not None else -1,
                ),
                dates,
            )
            for entry, q, v, answer, dates in corpus
        ]
        # Full-answer similarity is discovery only. Direct equivalence uses
        # question vectors alone. Dates are soft hints, never time authority.
        scores.sort(
            key=lambda r: (
                -(r[2] + (0.15 if dates & r[3] else 0)),
                r[0],
            )
        )
        ranked = [(entry, q, score) for entry, q, score, _ in scores]
        return tuple(ranked[:limit])

    def equivalent(self, tenant: TenantId, question: str) -> tuple[str, str] | None:
        ranked = self.nominate(tenant, question)
        if not ranked:
            return None
        entry, candidate, score = ranked[0]
        # Different statements for the same question remain ambiguous downstream.
        runner_up = next((r[2] for r in ranked[1:] if r[1] != candidate), 0.0)
        if score < 0.94 or score - runner_up < 0.04 or not compatible_question(question, candidate):
            return None
        return entry, candidate
