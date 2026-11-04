"""Learned-model qualification for code-chunk retrieval without runtime activation."""

import hashlib
import json
import math
from typing import Annotated, Literal, Protocol

from pydantic import Field, model_validator

from fyralis.evaluation.github_code_embedding_ablation import (
    CodeAblationCaseResultV1,
    CodeAblationCaseV1,
    CodeAblationDocumentV1,
    _fused_ranking,
    _text_ranking,
)
from fyralis.foundation import Contract

NonEmpty = Annotated[str, Field(min_length=1, pattern=r"\S")]
Sha256Hex = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class LearnedCodeEmbeddingIdentityV1(Contract):
    repository_id: NonEmpty
    repository_revision: Annotated[str, Field(pattern=r"^[a-f0-9]{40}$")]
    artifact_sha256: Sha256Hex
    tokenizer_sha256: Sha256Hex
    configuration_sha256: Sha256Hex
    pooling_sha256: Sha256Hex
    runtime_id: NonEmpty
    dimensions: Annotated[int, Field(ge=1, le=4096)]
    maximum_tokens: Annotated[int, Field(ge=1, le=8192)]

    @property
    def identity_digest(self) -> str:
        return hashlib.sha256(
            json.dumps(self.model_dump(mode="json"), separators=(",", ":"), sort_keys=True).encode()
        ).hexdigest()


class LearnedCodeEmbedder(Protocol):
    identity: LearnedCodeEmbeddingIdentityV1

    def embed(self, texts: tuple[str, ...]) -> tuple[tuple[float, ...], ...]: ...


class LearnedCodeAblationLaneScoreV1(Contract):
    lane: Literal["text_structural", "learned_vector_candidate", "learned_fused_candidate"]
    control_recall_at_k: Annotated[float, Field(ge=0, le=1)]
    semantic_recall_at_k: Annotated[float, Field(ge=0, le=1)]
    overall_recall_at_k: Annotated[float, Field(ge=0, le=1)]
    mean_reciprocal_rank: Annotated[float, Field(ge=0, le=1)]
    cases: tuple[CodeAblationCaseResultV1, ...]


class LearnedCodeEmbeddingAblationReportV1(Contract):
    schema_version: Literal["github-learned-code-embedding-ablation-report-v1"] = (
        "github-learned-code-embedding-ablation-report-v1"
    )
    limit: Annotated[int, Field(ge=1, le=10)]
    model_identity: LearnedCodeEmbeddingIdentityV1
    scores: tuple[LearnedCodeAblationLaneScoreV1, ...]
    model_value_observed: bool
    authorizes_runtime: Literal[False] = False
    replay_digest: Sha256Hex

    @model_validator(mode="after")
    def value_claim_matches_scores(self) -> "LearnedCodeEmbeddingAblationReportV1":
        by_lane = {item.lane: item for item in self.scores}
        if len(by_lane) != 3 or set(by_lane) != {
            "text_structural",
            "learned_vector_candidate",
            "learned_fused_candidate",
        }:
            raise ValueError("learned code ablation requires every unique lane")
        baseline = by_lane["text_structural"]
        fused = by_lane["learned_fused_candidate"]
        expected = (
            fused.control_recall_at_k >= baseline.control_recall_at_k
            and fused.semantic_recall_at_k > baseline.semantic_recall_at_k
            and fused.overall_recall_at_k > baseline.overall_recall_at_k
        )
        if self.model_value_observed != expected:
            raise ValueError("learned-model value claim must match ablation scores")
        return self


def _normalized_vectors(
    vectors: tuple[tuple[float, ...], ...],
    *,
    expected_count: int,
    dimensions: int,
) -> tuple[tuple[float, ...], ...]:
    if len(vectors) != expected_count:
        raise ValueError("embedder returned an unexpected vector count")
    normalized: list[tuple[float, ...]] = []
    for vector in vectors:
        if len(vector) != dimensions:
            raise ValueError("embedder returned unexpected vector dimensions")
        if not all(math.isfinite(value) for value in vector):
            raise ValueError("embedder returned a non-finite vector value")
        norm = math.sqrt(sum(value * value for value in vector))
        if norm == 0:
            raise ValueError("embedder returned a zero vector")
        normalized.append(tuple(value / norm for value in vector))
    return tuple(normalized)


def _score_lane(
    lane: Literal["text_structural", "learned_vector_candidate", "learned_fused_candidate"],
    rankings: tuple[tuple[CodeAblationCaseV1, tuple[CodeAblationDocumentV1, ...]], ...],
    *,
    limit: int,
) -> LearnedCodeAblationLaneScoreV1:
    results: list[CodeAblationCaseResultV1] = []
    for case, ranking in rankings:
        full_names = tuple(item.qualified_name for item in ranking)
        try:
            reciprocal_rank = 1 / (full_names.index(case.target_qualified_name) + 1)
        except ValueError:
            reciprocal_rank = 0.0
        results.append(
            CodeAblationCaseResultV1(
                case_id=case.case_id,
                category=case.category,
                target_qualified_name=case.target_qualified_name,
                ranked_qualified_names=full_names[:limit],
                reciprocal_rank=reciprocal_rank,
            )
        )

    def recall(category: Literal["control", "semantic"] | None) -> float:
        selected = tuple(item for item in results if category is None or item.category == category)
        return sum(
            item.target_qualified_name in item.ranked_qualified_names for item in selected
        ) / len(selected)

    return LearnedCodeAblationLaneScoreV1(
        lane=lane,
        control_recall_at_k=recall("control"),
        semantic_recall_at_k=recall("semantic"),
        overall_recall_at_k=recall(None),
        mean_reciprocal_rank=sum(item.reciprocal_rank for item in results) / len(results),
        cases=tuple(results),
    )


def evaluate_learned_code_embedding_ablation_v1(
    documents: tuple[CodeAblationDocumentV1, ...],
    cases: tuple[CodeAblationCaseV1, ...],
    *,
    embedder: LearnedCodeEmbedder,
    limit: int,
) -> LearnedCodeEmbeddingAblationReportV1:
    if not documents or len({item.document_id for item in documents}) != len(documents):
        raise ValueError("code ablation documents must be non-empty with unique IDs")
    if len({item.qualified_name for item in documents}) != len(documents):
        raise ValueError("code ablation document qualified names must be unique")
    if not cases or len({item.case_id for item in cases}) != len(cases):
        raise ValueError("code ablation cases must be non-empty with unique IDs")
    if not 1 <= limit <= 10:
        raise ValueError("code ablation limit must be between 1 and 10")

    ordered_documents = tuple(sorted(documents, key=lambda item: item.document_id))
    ordered_cases = tuple(sorted(cases, key=lambda item: item.case_id))
    names = {item.qualified_name for item in ordered_documents}
    if any(item.target_qualified_name not in names for item in ordered_cases):
        raise ValueError("every code ablation target must exist in the document corpus")
    if {item.category for item in ordered_cases} != {"control", "semantic"}:
        raise ValueError("code ablation requires both control and semantic cases")

    document_inputs = tuple(f"{item.qualified_name}\n{item.text}" for item in ordered_documents)
    query_inputs = tuple(item.query for item in ordered_cases)
    vectors = _normalized_vectors(
        embedder.embed((*document_inputs, *query_inputs)),
        expected_count=len(document_inputs) + len(query_inputs),
        dimensions=embedder.identity.dimensions,
    )
    document_vectors = vectors[: len(document_inputs)]
    query_vectors = vectors[len(document_inputs) :]
    text_rankings = tuple(
        (case, _text_ranking(ordered_documents, case.query)) for case in ordered_cases
    )
    vector_rankings = tuple(
        (
            case,
            tuple(
                item
                for item, _vector in sorted(
                    zip(ordered_documents, document_vectors, strict=True),
                    key=lambda pair: (
                        -sum(
                            left * right for left, right in zip(query_vector, pair[1], strict=True)
                        ),
                        pair[0].document_id,
                    ),
                )
            ),
        )
        for case, query_vector in zip(ordered_cases, query_vectors, strict=True)
    )
    fused_rankings = tuple(
        (case, _fused_ranking(text, vector))
        for (case, text), (_same_case, vector) in zip(text_rankings, vector_rankings, strict=True)
    )
    scores = (
        _score_lane("text_structural", text_rankings, limit=limit),
        _score_lane("learned_vector_candidate", vector_rankings, limit=limit),
        _score_lane("learned_fused_candidate", fused_rankings, limit=limit),
    )
    baseline, _vector, fused = scores
    value = (
        fused.control_recall_at_k >= baseline.control_recall_at_k
        and fused.semantic_recall_at_k > baseline.semantic_recall_at_k
        and fused.overall_recall_at_k > baseline.overall_recall_at_k
    )
    unsigned = LearnedCodeEmbeddingAblationReportV1(
        limit=limit,
        model_identity=embedder.identity,
        scores=scores,
        model_value_observed=value,
        replay_digest="0" * 64,
    )
    digest = hashlib.sha256(
        json.dumps(
            unsigned.model_dump(mode="json", exclude={"replay_digest"}),
            separators=(",", ":"),
            sort_keys=True,
        ).encode()
    ).hexdigest()
    return unsigned.model_copy(update={"replay_digest": digest})
