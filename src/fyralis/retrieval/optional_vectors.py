import hashlib
import math
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from psycopg import Connection
from psycopg.rows import dict_row

from fyralis.foundation import EvidenceId, ObjectId, PrincipalContext, PropositionId, TenantId
from fyralis.retrieval._object_scope import resolve_object_scope
from fyralis.retrieval.api import EmbeddingTransport
from fyralis.retrieval.types import (
    CandidateBackendResult,
    CandidateBackendSnapshot,
    PropositionCandidateHit,
    RetrievalSnapshot,
)

ConnectionFactory = Callable[[], Connection[Any]]
EMBEDDING_DIMENSIONS = 512
_DIGEST = re.compile(r"^[a-f0-9]{64}$")


@dataclass(frozen=True)
class EmbeddingProjectionResult:
    generation_id: str
    target_semantic_version: int
    target_evidence_sequence: int
    embedded_propositions: int
    embedded_evidence: int


@dataclass(frozen=True)
class EmbeddingGenerationTarget:
    generation_id: str
    target_semantic_version: int
    target_evidence_sequence: int
    status: str


class EmbeddingGenerationInterrupted(RuntimeError):
    """Raised between durable batches when the owning lifecycle asks the build to stop."""


class EmbeddingGenerationSuperseded(RuntimeError):
    """Raised when a complete generation is older than the already-active cutoff."""


class PostgresEmbeddingIndex:
    """Retrieval-owned pgvector projection for Evidence and Proposition candidates."""

    def __init__(
        self,
        connect: ConnectionFactory,
        transport: EmbeddingTransport,
    ) -> None:
        if transport.dimensions != EMBEDDING_DIMENSIONS:
            raise ValueError(f"embedding transport must produce {EMBEDDING_DIMENSIONS} dimensions")
        if not transport.model_id.strip():
            raise ValueError("embedding transport model_id cannot be blank")
        if _DIGEST.fullmatch(transport.model_digest) is None:
            raise ValueError("embedding transport model_digest must be a lowercase SHA-256 digest")
        self._connect = connect
        self._transport = transport

    def refresh_generation(
        self,
        tenant_id: TenantId,
        generation_id: str,
        *,
        batch_size: int = 100,
        continue_requested: Callable[[], bool] | None = None,
    ) -> EmbeddingProjectionResult:
        if not generation_id.strip():
            raise ValueError("embedding generation_id cannot be blank")
        if not 1 <= batch_size <= 1_000:
            raise ValueError("embedding batch_size must be between 1 and 1000")
        target = self.prepare_generation(tenant_id, generation_id)
        target_semantic = target.target_semantic_version
        target_evidence = target.target_evidence_sequence
        status = target.status
        if status == "retiring":
            raise ValueError("retiring embedding generations are immutable")
        if status == "building":
            self._copy_active_embeddings(
                tenant_id,
                generation_id,
                target_semantic,
                target_evidence,
            )
        embedded_propositions = 0
        while True:
            self._require_continuation(continue_requested)
            rows = self._missing_propositions(tenant_id, generation_id, target_semantic, batch_size)
            if not rows:
                break
            if status == "active":
                raise ValueError(
                    "active embedding generation is immutable; refresh a new generation"
                )
            texts = tuple(row["meaning"] for row in rows)
            vectors = self._validated_embeddings(texts)
            with self._connect() as connection, connection.transaction():
                for row, vector in zip(rows, vectors, strict=True):
                    connection.execute(
                        """
                        INSERT INTO retrieval.proposition_embeddings (
                            tenant_id, generation_id, proposition_id, meaning_digest,
                            created_semantic_version, embedding
                        ) VALUES (%s, %s, %s, %s, %s, %s::vector)
                        ON CONFLICT (tenant_id, generation_id, proposition_id) DO NOTHING
                        """,
                        (
                            str(tenant_id),
                            generation_id,
                            row["proposition_id"],
                            hashlib.sha256(row["meaning"].encode()).hexdigest(),
                            row["created_semantic_version"],
                            _vector_literal(vector),
                        ),
                    )
            embedded_propositions += len(rows)

        embedded_evidence = 0
        while True:
            self._require_continuation(continue_requested)
            rows = self._missing_evidence(tenant_id, generation_id, target_evidence, batch_size)
            if not rows:
                break
            if status == "active":
                raise ValueError(
                    "active embedding generation is immutable; refresh a new generation"
                )
            vectors = self._validated_embeddings(tuple(row["content"] for row in rows))
            with self._connect() as connection, connection.transaction():
                for row, vector in zip(rows, vectors, strict=True):
                    connection.execute(
                        """
                        INSERT INTO retrieval.evidence_embeddings (
                            tenant_id, generation_id, evidence_id, content_digest,
                            evidence_sequence, embedding
                        ) VALUES (%s, %s, %s, %s, %s, %s::vector)
                        ON CONFLICT (tenant_id, generation_id, evidence_id) DO NOTHING
                        """,
                        (
                            str(tenant_id),
                            generation_id,
                            row["evidence_id"],
                            hashlib.sha256(row["content"].encode()).hexdigest(),
                            row["evidence_sequence"],
                            _vector_literal(vector),
                        ),
                    )
            embedded_evidence += len(rows)

        self._require_continuation(continue_requested)
        with self._connect() as connection, connection.transaction():
            missing = connection.execute(
                """
                SELECT EXISTS (
                    SELECT 1
                    FROM memory.propositions AS proposition
                    WHERE proposition.tenant_id = %s
                      AND proposition.created_semantic_version <= %s
                      AND NOT EXISTS (
                          SELECT 1
                          FROM retrieval.proposition_embeddings AS embedding
                          WHERE embedding.tenant_id = proposition.tenant_id
                            AND embedding.generation_id = %s
                            AND embedding.proposition_id = proposition.proposition_id
                      )
                ) OR EXISTS (
                    SELECT 1
                    FROM evidence.items AS evidence
                    WHERE evidence.tenant_id = %s
                      AND evidence.evidence_sequence <= %s
                      AND NOT EXISTS (
                          SELECT 1
                          FROM retrieval.evidence_embeddings AS embedding
                          WHERE embedding.tenant_id = evidence.tenant_id
                            AND embedding.generation_id = %s
                            AND embedding.evidence_id = evidence.evidence_id
                      )
                )
                """,
                (
                    str(tenant_id),
                    target_semantic,
                    generation_id,
                    str(tenant_id),
                    target_evidence,
                    generation_id,
                ),
            ).fetchone()
            if missing is None or bool(missing[0]):
                raise RuntimeError("embedding generation did not reach its target cutoff")
            connection.execute(
                """
                UPDATE retrieval.embedding_generations
                SET indexed_semantic_version = GREATEST(indexed_semantic_version, %s),
                    indexed_evidence_sequence = GREATEST(indexed_evidence_sequence, %s)
                WHERE tenant_id = %s AND generation_id = %s
                """,
                (target_semantic, target_evidence, str(tenant_id), generation_id),
            )
        return EmbeddingProjectionResult(
            generation_id=generation_id,
            target_semantic_version=target_semantic,
            target_evidence_sequence=target_evidence,
            embedded_propositions=embedded_propositions,
            embedded_evidence=embedded_evidence,
        )

    def prepare_generation(
        self, tenant_id: TenantId, generation_id: str
    ) -> EmbeddingGenerationTarget:
        if not generation_id.strip():
            raise ValueError("embedding generation_id cannot be blank")
        target_semantic, target_evidence, status = self._ensure_generation(tenant_id, generation_id)
        return EmbeddingGenerationTarget(
            generation_id=generation_id,
            target_semantic_version=target_semantic,
            target_evidence_sequence=target_evidence,
            status=status,
        )

    @property
    def model_id(self) -> str:
        return self._transport.model_id

    @property
    def model_digest(self) -> str:
        return self._transport.model_digest

    @property
    def dimensions(self) -> int:
        return self._transport.dimensions

    def activate_generation(
        self,
        tenant_id: TenantId,
        generation_id: str,
        *,
        replaces_generation_id: str | None = None,
    ) -> None:
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute(
                "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
                (f"embedding-active:{tenant_id}",),
            )
            cursor.execute(
                """
                SELECT generation.*
                FROM retrieval.embedding_generations AS generation
                WHERE generation.tenant_id = %s AND generation.generation_id = %s
                FOR UPDATE OF generation
                """,
                (str(tenant_id), generation_id),
            )
            row = cursor.fetchone()
            if row is None:
                raise ValueError("embedding generation does not exist")
            if (
                row["model_id"] != self._transport.model_id
                or row["model_digest"] != self._transport.model_digest
                or int(row["dimensions"]) != self._transport.dimensions
            ):
                raise ValueError("embedding generation belongs to a different model configuration")
            if int(row["indexed_semantic_version"]) < int(row["target_semantic_version"]):
                raise ValueError("embedding generation is incomplete and cannot be activated")
            if int(row["indexed_evidence_sequence"]) < int(row["target_evidence_sequence"]):
                raise ValueError("embedding generation is incomplete and cannot be activated")
            cursor.execute(
                """
                SELECT generation_id, indexed_semantic_version, indexed_evidence_sequence
                FROM retrieval.embedding_generations
                WHERE tenant_id = %s AND status = 'active'
                FOR UPDATE
                """,
                (str(tenant_id),),
            )
            active = cursor.fetchone()
            if replaces_generation_id is not None and (
                active is None or active["generation_id"] != replaces_generation_id
            ):
                raise EmbeddingGenerationSuperseded(
                    "the generation selected for rebuild is no longer active"
                )
            if active is not None and active["generation_id"] != generation_id:
                active_semantic = int(active["indexed_semantic_version"])
                active_evidence = int(active["indexed_evidence_sequence"])
                candidate_semantic = int(row["indexed_semantic_version"])
                candidate_evidence = int(row["indexed_evidence_sequence"])
                if replaces_generation_id == active["generation_id"]:
                    if candidate_semantic < active_semantic or candidate_evidence < active_evidence:
                        raise ValueError("a rebuild cannot reduce the active embedding cutoff")
                elif (
                    active_semantic >= candidate_semantic and active_evidence >= candidate_evidence
                ):
                    raise EmbeddingGenerationSuperseded(
                        "a newer or equal embedding cutoff is already active"
                    )
                if active_semantic > candidate_semantic or active_evidence > candidate_evidence:
                    raise ValueError("embedding generation cutoffs are not monotonically ordered")
            cursor.execute(
                """
                UPDATE retrieval.embedding_generations
                SET status = 'retiring'
                WHERE tenant_id = %s AND status = 'active' AND generation_id <> %s
                """,
                (str(tenant_id), generation_id),
            )
            cursor.execute(
                """
                UPDATE retrieval.embedding_generations
                SET status = 'active', activated_at = COALESCE(activated_at, now())
                WHERE tenant_id = %s AND generation_id = %s
                """,
                (str(tenant_id), generation_id),
            )

    def freeze_generation(
        self,
        tenant_id: TenantId,
        snapshot: RetrievalSnapshot,
    ) -> CandidateBackendSnapshot | None:
        with self._connect() as connection, connection.transaction():
            row = connection.execute(
                """
                SELECT generation_id, model_id, model_digest, dimensions,
                       indexed_semantic_version, indexed_evidence_sequence
                FROM retrieval.embedding_generations
                WHERE tenant_id = %s
                  AND status = 'active'
                  AND model_id = %s
                  AND model_digest = %s
                  AND dimensions = %s
                  AND indexed_semantic_version >= %s
                  AND indexed_evidence_sequence >= %s
                """,
                (
                    str(tenant_id),
                    self._transport.model_id,
                    self._transport.model_digest,
                    self._transport.dimensions,
                    snapshot.semantic_cutoff_version,
                    snapshot.evidence_cutoff_sequence,
                ),
            ).fetchone()
        if row is None:
            return None
        return CandidateBackendSnapshot(
            generation_id=row[0],
            model_id=row[1],
            model_digest=row[2],
            dimensions=int(row[3]),
            indexed_semantic_version=int(row[4]),
            indexed_evidence_sequence=int(row[5]),
        )

    def search_candidates(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        query: str,
        snapshot: RetrievalSnapshot,
        *,
        include_historical: bool,
        required_object_ids: tuple[ObjectId, ...],
        max_candidates: int,
    ) -> CandidateBackendResult:
        if principal.tenant_id != tenant_id:
            raise ValueError("embedding retrieval cannot cross tenants")
        if not 1 <= max_candidates <= 200:
            raise ValueError("max_candidates must be between 1 and 200")
        pin = snapshot.candidate_backend
        if pin is None:
            raise ValueError("embedding retrieval requires a pinned generation")
        if (
            pin.model_id != self._transport.model_id
            or pin.model_digest != self._transport.model_digest
            or pin.dimensions != self._transport.dimensions
        ):
            raise ValueError("pinned generation does not match the embedding transport")
        query_vector = self._validated_embeddings((query,))[0]
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute("SET LOCAL hnsw.iterative_scan = strict_order")
            cursor.execute(
                """
                SELECT generation_id, model_id, model_digest, dimensions,
                       indexed_semantic_version, indexed_evidence_sequence
                FROM retrieval.embedding_generations
                WHERE tenant_id = %s AND generation_id = %s
                """,
                (str(tenant_id), pin.generation_id),
            )
            generation = cursor.fetchone()
            if generation is None or (
                generation["model_id"] != pin.model_id
                or generation["model_digest"] != pin.model_digest
                or int(generation["dimensions"]) != pin.dimensions
                or int(generation["indexed_semantic_version"]) < snapshot.semantic_cutoff_version
                or int(generation["indexed_evidence_sequence"]) < snapshot.evidence_cutoff_sequence
            ):
                raise RuntimeError("pinned embedding generation is unavailable")
            object_scope = resolve_object_scope(
                cursor,
                tenant_id,
                snapshot.object_cutoff_version,
                required_object_ids,
                principal=principal,
                evidence_cutoff_sequence=snapshot.evidence_cutoff_sequence,
            )
            groups = object_scope.groups_for(required_object_ids)
            required = [str(group.representative_id) for group in groups]
            member_group_ids = [
                str(group.representative_id) for group in groups for _ in group.member_ids
            ]
            member_ids = [str(member) for group in groups for member in group.member_ids]
            cursor.execute(
                """
                WITH query_vector AS (SELECT %s::vector(512) AS embedding)
                SELECT candidate.proposition_id,
                       1 - (candidate.embedding <=> query_vector.embedding) AS similarity
                FROM retrieval.proposition_embeddings AS candidate
                JOIN memory.propositions AS proposition
                  ON proposition.tenant_id = candidate.tenant_id
                 AND proposition.proposition_id = candidate.proposition_id
                CROSS JOIN query_vector
                WHERE candidate.tenant_id = %s
                  AND candidate.generation_id = %s
                  AND candidate.created_semantic_version <= %s
                  AND proposition.access_compartments <@ %s::text[]
                  AND NOT EXISTS (
                      SELECT 1
                      FROM memory.proposition_evidence AS hidden_basis
                      WHERE hidden_basis.tenant_id = proposition.tenant_id
                        AND hidden_basis.proposition_id = proposition.proposition_id
                        AND hidden_basis.role = 'basis'
                        AND hidden_basis.linked_semantic_version <= %s
                        AND NOT evidence.document_evidence_visible_at(
                            hidden_basis.tenant_id,
                            hidden_basis.evidence_id,
                            %s,
                            %s::text[],
                            %s,
                            %s
                        )
                  )
                  AND (
                      cardinality(%s::text[]) = 0
                      OR (
                          SELECT count(DISTINCT required.representative_id)
                          FROM memory.proposition_objects AS linked
                          JOIN unnest(%s::text[], %s::text[])
                               AS required(representative_id, member_id)
                            ON required.member_id = linked.object_id
                          WHERE linked.tenant_id = proposition.tenant_id
                            AND linked.proposition_id = proposition.proposition_id
                      ) = cardinality(%s::text[])
                  )
                  AND (
                      %s
                      OR (
                          NOT EXISTS (
                              SELECT 1 FROM memory.proposition_links AS successor
                              WHERE successor.tenant_id = proposition.tenant_id
                                AND successor.predecessor_id = proposition.proposition_id
                                AND successor.created_semantic_version <= %s
                          )
                          AND NOT EXISTS (
                              SELECT 1 FROM memory.proposition_retirements AS retirement
                              WHERE retirement.tenant_id = proposition.tenant_id
                                AND retirement.proposition_id = proposition.proposition_id
                                AND retirement.retired_semantic_version <= %s
                          )
                      )
                  )
                ORDER BY candidate.embedding <=> query_vector.embedding
                LIMIT %s
                """,
                (
                    _vector_literal(query_vector),
                    str(tenant_id),
                    pin.generation_id,
                    snapshot.semantic_cutoff_version,
                    sorted(principal.compartments),
                    snapshot.semantic_cutoff_version,
                    str(principal.principal_id),
                    sorted(principal.compartments),
                    snapshot.document_catalog_version,
                    snapshot.document_entitlement_version,
                    required,
                    member_group_ids,
                    member_ids,
                    required,
                    include_historical,
                    snapshot.semantic_cutoff_version,
                    snapshot.semantic_cutoff_version,
                    max_candidates,
                ),
            )
            proposition_rows = cursor.fetchall()
            cursor.execute(
                """
                WITH query_vector AS (SELECT %s::vector(512) AS embedding)
                SELECT candidate.evidence_id,
                       1 - (candidate.embedding <=> query_vector.embedding) AS similarity
                FROM retrieval.evidence_embeddings AS candidate
                JOIN evidence.items AS evidence
                  ON evidence.tenant_id = candidate.tenant_id
                 AND evidence.evidence_id = candidate.evidence_id
                CROSS JOIN query_vector
                WHERE candidate.tenant_id = %s
                  AND candidate.generation_id = %s
                  AND candidate.evidence_sequence <= %s
                  AND evidence.access_compartments <@ %s::text[]
                  AND evidence.document_evidence_visible_at(
                      evidence.tenant_id,
                      evidence.evidence_id,
                      %s,
                      %s::text[],
                      %s,
                      %s
                  )
                  AND (
                      cardinality(%s::text[]) = 0
                      OR (
                          SELECT count(DISTINCT required.representative_id)
                          FROM unnest(%s::text[], %s::text[])
                               AS required(representative_id, member_id)
                          JOIN objects.evidence_object_postings AS posting
                            ON posting.tenant_id = evidence.tenant_id
                           AND posting.evidence_id = evidence.evidence_id
                           AND posting.object_id = required.member_id
                           AND posting.valid_from_binding_sequence <= %s
                           AND (
                               posting.valid_until_binding_sequence IS NULL
                               OR posting.valid_until_binding_sequence > %s
                           )
                      ) = cardinality(%s::text[])
                  )
                ORDER BY candidate.embedding <=> query_vector.embedding
                LIMIT %s
                """,
                (
                    _vector_literal(query_vector),
                    str(tenant_id),
                    pin.generation_id,
                    snapshot.evidence_cutoff_sequence,
                    sorted(principal.compartments),
                    str(principal.principal_id),
                    sorted(principal.compartments),
                    snapshot.document_catalog_version,
                    snapshot.document_entitlement_version,
                    required,
                    member_group_ids,
                    member_ids,
                    snapshot.binding_cutoff_sequence,
                    snapshot.binding_cutoff_sequence,
                    required,
                    max_candidates,
                ),
            )
            evidence_rows = cursor.fetchall()
        hits = tuple(
            PropositionCandidateHit(
                proposition_id=PropositionId(row["proposition_id"]),
                rank=rank,
                similarity=max(-1.0, min(1.0, float(row["similarity"]))),
            )
            for rank, row in enumerate(proposition_rows, start=1)
        )
        return CandidateBackendResult(
            generation_id=pin.generation_id,
            model_id=pin.model_id,
            model_digest=pin.model_digest,
            evidence_cutoff_sequence=snapshot.evidence_cutoff_sequence,
            semantic_cutoff_version=snapshot.semantic_cutoff_version,
            proposition_hits=hits,
            evidence_ids=tuple(EvidenceId(row["evidence_id"]) for row in evidence_rows),
        )

    def _ensure_generation(self, tenant_id: TenantId, generation_id: str) -> tuple[int, int, str]:
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute(
                """
                SELECT COALESCE(version.last_semantic_version, 0) AS semantic_version,
                       COALESCE(sequence.last_evidence_sequence, 0) AS evidence_sequence
                FROM (SELECT %s::text AS tenant_id) AS tenant
                LEFT JOIN memory.tenant_versions AS version
                  ON version.tenant_id = tenant.tenant_id
                LEFT JOIN evidence.tenant_sequences AS sequence
                  ON sequence.tenant_id = tenant.tenant_id
                """,
                (str(tenant_id),),
            )
            cutoff = cursor.fetchone()
            if cutoff is None:
                raise RuntimeError("failed to read embedding generation cutoff")
            cursor.execute(
                """
                INSERT INTO retrieval.embedding_generations (
                    tenant_id, generation_id, model_id, model_digest, dimensions, status,
                    target_semantic_version, target_evidence_sequence
                ) VALUES (%s, %s, %s, %s, %s, 'building', %s, %s)
                ON CONFLICT (tenant_id, generation_id) DO NOTHING
                """,
                (
                    str(tenant_id),
                    generation_id,
                    self._transport.model_id,
                    self._transport.model_digest,
                    self._transport.dimensions,
                    int(cutoff["semantic_version"]),
                    int(cutoff["evidence_sequence"]),
                ),
            )
            cursor.execute(
                """
                SELECT generation.*
                FROM retrieval.embedding_generations AS generation
                WHERE generation.tenant_id = %s AND generation.generation_id = %s
                """,
                (str(tenant_id), generation_id),
            )
            row = cursor.fetchone()
        if row is None:
            raise RuntimeError("failed to create embedding generation")
        if row["model_id"] != self._transport.model_id or (
            row["model_digest"] != self._transport.model_digest
            or int(row["dimensions"]) != self._transport.dimensions
        ):
            raise ValueError("embedding generation ID is already bound to another model")
        return (
            int(row["target_semantic_version"]),
            int(row["target_evidence_sequence"]),
            str(row["status"]),
        )

    @staticmethod
    def _require_continuation(continue_requested: Callable[[], bool] | None) -> None:
        if continue_requested is not None and not continue_requested():
            raise EmbeddingGenerationInterrupted("embedding generation was interrupted")

    def _copy_active_embeddings(
        self,
        tenant_id: TenantId,
        generation_id: str,
        target_semantic: int,
        target_evidence: int,
    ) -> None:
        with self._connect() as connection, connection.transaction():
            connection.execute(
                """
                INSERT INTO retrieval.proposition_embeddings (
                    tenant_id, generation_id, proposition_id, meaning_digest,
                    created_semantic_version, embedding, embedded_at
                )
                SELECT source.tenant_id, %s, source.proposition_id, source.meaning_digest,
                       source.created_semantic_version, source.embedding, source.embedded_at
                FROM retrieval.proposition_embeddings AS source
                JOIN retrieval.embedding_generations AS active
                  ON active.tenant_id = source.tenant_id
                 AND active.generation_id = source.generation_id
                 AND active.status = 'active'
                 AND active.model_id = %s
                 AND active.model_digest = %s
                 AND active.dimensions = %s
                WHERE source.tenant_id = %s
                  AND source.generation_id <> %s
                  AND source.created_semantic_version <= %s
                ON CONFLICT (tenant_id, generation_id, proposition_id) DO NOTHING
                """,
                (
                    generation_id,
                    self._transport.model_id,
                    self._transport.model_digest,
                    self._transport.dimensions,
                    str(tenant_id),
                    generation_id,
                    target_semantic,
                ),
            )
            connection.execute(
                """
                INSERT INTO retrieval.evidence_embeddings (
                    tenant_id, generation_id, evidence_id, content_digest,
                    evidence_sequence, embedding, embedded_at
                )
                SELECT source.tenant_id, %s, source.evidence_id, source.content_digest,
                       source.evidence_sequence, source.embedding, source.embedded_at
                FROM retrieval.evidence_embeddings AS source
                JOIN retrieval.embedding_generations AS active
                  ON active.tenant_id = source.tenant_id
                 AND active.generation_id = source.generation_id
                 AND active.status = 'active'
                 AND active.model_id = %s
                 AND active.model_digest = %s
                 AND active.dimensions = %s
                WHERE source.tenant_id = %s
                  AND source.generation_id <> %s
                  AND source.evidence_sequence <= %s
                ON CONFLICT (tenant_id, generation_id, evidence_id) DO NOTHING
                """,
                (
                    generation_id,
                    self._transport.model_id,
                    self._transport.model_digest,
                    self._transport.dimensions,
                    str(tenant_id),
                    generation_id,
                    target_evidence,
                ),
            )

    def _missing_propositions(
        self,
        tenant_id: TenantId,
        generation_id: str,
        target: int,
        batch_size: int,
    ) -> list[dict[str, Any]]:
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute(
                """
                SELECT proposition.proposition_id, proposition.meaning,
                       proposition.created_semantic_version
                FROM memory.propositions AS proposition
                WHERE proposition.tenant_id = %s
                  AND proposition.created_semantic_version <= %s
                  AND NOT EXISTS (
                      SELECT 1 FROM retrieval.proposition_embeddings AS embedding
                      WHERE embedding.tenant_id = proposition.tenant_id
                        AND embedding.generation_id = %s
                        AND embedding.proposition_id = proposition.proposition_id
                  )
                ORDER BY proposition.created_semantic_version, proposition.proposition_id
                LIMIT %s
                """,
                (str(tenant_id), target, generation_id, batch_size),
            )
            return list(cursor.fetchall())

    def _missing_evidence(
        self,
        tenant_id: TenantId,
        generation_id: str,
        target: int,
        batch_size: int,
    ) -> list[dict[str, Any]]:
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute(
                """
                SELECT evidence.evidence_id, evidence.content, evidence.evidence_sequence
                FROM evidence.items AS evidence
                WHERE evidence.tenant_id = %s
                  AND evidence.evidence_sequence <= %s
                  AND NOT EXISTS (
                      SELECT 1 FROM retrieval.evidence_embeddings AS embedding
                      WHERE embedding.tenant_id = evidence.tenant_id
                        AND embedding.generation_id = %s
                        AND embedding.evidence_id = evidence.evidence_id
                  )
                ORDER BY evidence.evidence_sequence, evidence.evidence_id
                LIMIT %s
                """,
                (str(tenant_id), target, generation_id, batch_size),
            )
            return list(cursor.fetchall())

    def _validated_embeddings(
        self,
        texts: tuple[str, ...],
    ) -> tuple[tuple[float, ...], ...]:
        vectors = self._transport.embed(texts)
        if len(vectors) != len(texts):
            raise ValueError("embedding transport returned the wrong number of vectors")
        for vector in vectors:
            if len(vector) != EMBEDDING_DIMENSIONS:
                raise ValueError("embedding transport returned the wrong vector dimensions")
            if not all(math.isfinite(value) for value in vector):
                raise ValueError("embedding transport returned a non-finite value")
            if not any(value != 0 for value in vector):
                raise ValueError("embedding transport returned a zero vector")
        return vectors


def _vector_literal(vector: tuple[float, ...]) -> str:
    return "[" + ",".join(format(value, ".17g") for value in vector) + "]"
