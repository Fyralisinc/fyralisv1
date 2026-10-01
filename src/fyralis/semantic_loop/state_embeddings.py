"""Reusable vectors for authorized State text and per-signal similarity ranking."""

import hashlib
import math
from collections.abc import Callable

from fyralis.foundation import RedactedProviderError, TenantId
from fyralis.retrieval import EmbeddingTransport
from fyralis.semantic_loop.object_states import ConnectionFactory, ObjectLocalStateConflict

StateVectorReader = Callable[[tuple[str, ...]], tuple[tuple[float, ...], ...]]


def text_digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def validate_vectors(vectors: tuple[tuple[float, ...], ...], count: int) -> None:
    if len(vectors) != count:
        raise ObjectLocalStateConflict("State embedding vector count mismatch")
    for vector in vectors:
        if len(vector) != 512 or not all(math.isfinite(x) for x in vector) or not any(vector):
            raise ObjectLocalStateConflict("State embedding invalid vector")


def cached_state_vectors(
    connect: ConnectionFactory,
    transport: EmbeddingTransport,
    tenant_id: TenantId,
    texts: tuple[str, ...],
) -> tuple[tuple[float, ...], ...]:
    """Callers authorize text before this boundary; vectors never confer read authority."""
    if transport.dimensions != 512:
        raise ValueError("State ranking requires 512-dimensional embeddings")
    if any(not text.strip() for text in texts):
        raise ValueError("State embeddings require nonblank text")
    if not texts:
        return ()
    unique = tuple(dict.fromkeys(texts))
    keys = tuple(text_digest(text) for text in unique)
    with connect() as connection, connection.cursor() as cursor:
        cursor.execute(
            "SELECT text_digest, embedding FROM retrieval.state_text_embeddings "
            "WHERE tenant_id=%s AND model_digest=%s AND text_digest=ANY(%s)",
            (str(tenant_id), transport.model_digest, list(keys)),
        )
        stored = {row[0]: tuple(row[1]) for row in cursor.fetchall()}
    missing = tuple(text for text, key in zip(unique, keys, strict=True) if key not in stored)
    for offset in range(0, len(missing), 100):
        batch = missing[offset : offset + 100]
        try:
            vectors = transport.embed(batch)
        except RedactedProviderError as error:
            raise ObjectLocalStateConflict(
                f"State embedding provider unavailable: {error}"
            ) from None
        except Exception as error:
            raise ObjectLocalStateConflict(
                f"State embedding provider unavailable ({type(error).__name__})"
            ) from None
        validate_vectors(vectors, len(batch))
        with connect() as connection, connection.cursor() as cursor:
            cursor.executemany(
                "INSERT INTO retrieval.state_text_embeddings VALUES (%s,%s,%s,%s) "
                "ON CONFLICT DO NOTHING",
                [
                    (str(tenant_id), transport.model_digest, text_digest(text), list(vector))
                    for text, vector in zip(batch, vectors, strict=True)
                ],
            )
            batch_keys = [text_digest(text) for text in batch]
            cursor.execute(
                "SELECT text_digest, embedding FROM retrieval.state_text_embeddings "
                "WHERE tenant_id=%s AND model_digest=%s AND text_digest=ANY(%s)",
                (str(tenant_id), transport.model_digest, batch_keys),
            )
            stored.update((row[0], tuple(row[1])) for row in cursor.fetchall())
    result = tuple(stored[text_digest(text)] for text in texts)
    validate_vectors(result, len(texts))
    return result


def vector_norm(vector: tuple[float, ...]) -> float:
    return math.sqrt(sum(value * value for value in vector))


def cosine_similarity(
    left: tuple[float, ...],
    right: tuple[float, ...],
    *,
    left_norm: float | None = None,
    right_norm: float | None = None,
) -> float:
    """Validated nonzero vectors only; clamp rounding error at the cosine endpoints."""
    left_norm = vector_norm(left) if left_norm is None else left_norm
    right_norm = vector_norm(right) if right_norm is None else right_norm
    score = sum(a * b for a, b in zip(left, right, strict=True)) / (left_norm * right_norm)
    return max(-1.0, min(1.0, score))
