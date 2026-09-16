"""Representative local benchmark for a learned code-embedding candidate."""

import hashlib
import json
from typing import Annotated, Literal

from pydantic import Field, model_validator

from fyralis.evaluation.github_code_embedding_ablation import (
    CodeAblationCaseResultV1,
    CodeAblationCaseV1,
    CodeAblationDocumentV1,
    LocalCodeEmbeddingCandidateV1,
    _fused_ranking,
    _text_ranking,
    _vector_ranking,
)
from fyralis.evaluation.github_learned_code_embedding_ablation import (
    LearnedCodeEmbedder,
    LearnedCodeEmbeddingIdentityV1,
    _normalized_vectors,
)
from fyralis.foundation import Contract

Sha256Hex = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
MINIMUM_SEMANTIC_RECALL_GAIN = 0.15
RepresentativeLane = Literal[
    "text_structural",
    "handcrafted_vector_candidate",
    "learned_vector_candidate",
    "learned_fused_candidate",
]


class RepresentativeCodeEmbeddingLaneScoreV1(Contract):
    lane: RepresentativeLane
    control_recall_at_k: Annotated[float, Field(ge=0, le=1)]
    semantic_recall_at_k: Annotated[float, Field(ge=0, le=1)]
    overall_recall_at_k: Annotated[float, Field(ge=0, le=1)]
    mean_reciprocal_rank: Annotated[float, Field(ge=0, le=1)]
    cases: tuple[CodeAblationCaseResultV1, ...]


class RepresentativeCodeEmbeddingReportV1(Contract):
    schema_version: Literal["github-code-embedding-representative-report-v1"] = (
        "github-code-embedding-representative-report-v1"
    )
    limit: Annotated[int, Field(ge=1, le=10)]
    minimum_semantic_recall_gain: Annotated[float, Field(ge=0, le=1)] = MINIMUM_SEMANTIC_RECALL_GAIN
    model_identity: LearnedCodeEmbeddingIdentityV1
    handcrafted_model_digest: Sha256Hex
    scores: tuple[RepresentativeCodeEmbeddingLaneScoreV1, ...]
    representative_value_observed: bool
    authorizes_persistence: Literal[False] = False
    authorizes_runtime: Literal[False] = False
    replay_digest: Sha256Hex

    @model_validator(mode="after")
    def value_claim_matches_scores(self) -> "RepresentativeCodeEmbeddingReportV1":
        if self.minimum_semantic_recall_gain != MINIMUM_SEMANTIC_RECALL_GAIN:
            raise ValueError("representative benchmark threshold is fixed")
        by_lane = {item.lane: item for item in self.scores}
        expected_lanes = {
            "text_structural",
            "handcrafted_vector_candidate",
            "learned_vector_candidate",
            "learned_fused_candidate",
        }
        if len(by_lane) != len(expected_lanes) or set(by_lane) != expected_lanes:
            raise ValueError("representative benchmark requires every unique lane")
        baseline = by_lane["text_structural"]
        handcrafted = by_lane["handcrafted_vector_candidate"]
        learned_fused = by_lane["learned_fused_candidate"]
        strongest_reference_control = max(
            baseline.control_recall_at_k, handcrafted.control_recall_at_k
        )
        strongest_reference_semantic = max(
            baseline.semantic_recall_at_k, handcrafted.semantic_recall_at_k
        )
        expected_value = (
            learned_fused.control_recall_at_k >= strongest_reference_control
            and learned_fused.semantic_recall_at_k
            >= strongest_reference_semantic + self.minimum_semantic_recall_gain
        )
        if self.representative_value_observed != expected_value:
            raise ValueError("representative value claim must match the approved threshold")
        return self


def _score_lane(
    lane: RepresentativeLane,
    rankings: tuple[tuple[CodeAblationCaseV1, tuple[CodeAblationDocumentV1, ...]], ...],
    *,
    limit: int,
) -> RepresentativeCodeEmbeddingLaneScoreV1:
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

    return RepresentativeCodeEmbeddingLaneScoreV1(
        lane=lane,
        control_recall_at_k=recall("control"),
        semantic_recall_at_k=recall("semantic"),
        overall_recall_at_k=recall(None),
        mean_reciprocal_rank=sum(item.reciprocal_rank for item in results) / len(results),
        cases=tuple(results),
    )


def evaluate_representative_code_embedding_v1(
    documents: tuple[CodeAblationDocumentV1, ...],
    cases: tuple[CodeAblationCaseV1, ...],
    *,
    embedder: LearnedCodeEmbedder,
    limit: int,
) -> RepresentativeCodeEmbeddingReportV1:
    if not documents or len({item.document_id for item in documents}) != len(documents):
        raise ValueError("representative documents must be non-empty with unique IDs")
    if len({item.qualified_name for item in documents}) != len(documents):
        raise ValueError("representative document qualified names must be unique")
    if not cases or len({item.case_id for item in cases}) != len(cases):
        raise ValueError("representative cases must be non-empty with unique IDs")
    if not 1 <= limit <= 10:
        raise ValueError("representative limit must be between 1 and 10")

    ordered_documents = tuple(sorted(documents, key=lambda item: item.document_id))
    ordered_cases = tuple(sorted(cases, key=lambda item: item.case_id))
    names = {item.qualified_name for item in ordered_documents}
    if any(item.target_qualified_name not in names for item in ordered_cases):
        raise ValueError("every representative target must exist in the corpus")
    if {item.category for item in ordered_cases} != {"control", "semantic"}:
        raise ValueError("representative benchmark requires control and semantic cases")

    handcrafted = LocalCodeEmbeddingCandidateV1()
    document_inputs = tuple(f"{item.qualified_name}\n{item.text}" for item in ordered_documents)
    query_inputs = tuple(item.query for item in ordered_cases)
    learned_vectors = _normalized_vectors(
        embedder.embed((*document_inputs, *query_inputs)),
        expected_count=len(document_inputs) + len(query_inputs),
        dimensions=embedder.identity.dimensions,
    )
    document_vectors = learned_vectors[: len(document_inputs)]
    query_vectors = learned_vectors[len(document_inputs) :]

    text_rankings = tuple(
        (case, _text_ranking(ordered_documents, case.query)) for case in ordered_cases
    )
    handcrafted_rankings = tuple(
        (case, _vector_ranking(ordered_documents, case.query, handcrafted))
        for case in ordered_cases
    )
    learned_rankings = tuple(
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
        (case, _fused_ranking(text, learned))
        for (case, text), (_same_case, learned) in zip(text_rankings, learned_rankings, strict=True)
    )
    scores = (
        _score_lane("text_structural", text_rankings, limit=limit),
        _score_lane("handcrafted_vector_candidate", handcrafted_rankings, limit=limit),
        _score_lane("learned_vector_candidate", learned_rankings, limit=limit),
        _score_lane("learned_fused_candidate", fused_rankings, limit=limit),
    )
    by_lane = {item.lane: item for item in scores}
    learned_fused = by_lane["learned_fused_candidate"]
    strongest_control = max(
        by_lane["text_structural"].control_recall_at_k,
        by_lane["handcrafted_vector_candidate"].control_recall_at_k,
    )
    strongest_semantic = max(
        by_lane["text_structural"].semantic_recall_at_k,
        by_lane["handcrafted_vector_candidate"].semantic_recall_at_k,
    )
    value = (
        learned_fused.control_recall_at_k >= strongest_control
        and learned_fused.semantic_recall_at_k >= strongest_semantic + MINIMUM_SEMANTIC_RECALL_GAIN
    )
    unsigned = RepresentativeCodeEmbeddingReportV1(
        limit=limit,
        model_identity=embedder.identity,
        handcrafted_model_digest=handcrafted.model_digest,
        scores=scores,
        representative_value_observed=value,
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
