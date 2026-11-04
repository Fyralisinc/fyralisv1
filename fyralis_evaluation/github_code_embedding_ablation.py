"""Provider-free value preflight for optional code-chunk embeddings."""

import hashlib
import json
import math
import re
from itertools import pairwise
from typing import Annotated, ClassVar, Literal

from pydantic import Field, model_validator

from fyralis.foundation import Contract

NonEmpty = Annotated[str, Field(min_length=1, pattern=r"\S")]
Sha256Hex = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class CodeAblationDocumentV1(Contract):
    document_id: NonEmpty
    qualified_name: NonEmpty
    text: NonEmpty


class CodeAblationCaseV1(Contract):
    case_id: NonEmpty
    category: Literal["control", "semantic"]
    query: NonEmpty
    target_qualified_name: NonEmpty


class CodeAblationCaseResultV1(Contract):
    case_id: NonEmpty
    category: Literal["control", "semantic"]
    target_qualified_name: NonEmpty
    ranked_qualified_names: tuple[NonEmpty, ...]
    reciprocal_rank: Annotated[float, Field(ge=0, le=1)]


class CodeAblationLaneScoreV1(Contract):
    lane: Literal["text_structural", "local_vector_candidate", "fused_candidate"]
    control_recall_at_k: Annotated[float, Field(ge=0, le=1)]
    semantic_recall_at_k: Annotated[float, Field(ge=0, le=1)]
    overall_recall_at_k: Annotated[float, Field(ge=0, le=1)]
    mean_reciprocal_rank: Annotated[float, Field(ge=0, le=1)]
    cases: tuple[CodeAblationCaseResultV1, ...]


class CodeEmbeddingAblationReportV1(Contract):
    schema_version: Literal["github-code-embedding-ablation-report-v1"] = (
        "github-code-embedding-ablation-report-v1"
    )
    limit: Annotated[int, Field(ge=1, le=10)]
    model_id: NonEmpty
    model_digest: Sha256Hex
    dimensions: Literal[512]
    scores: tuple[CodeAblationLaneScoreV1, ...]
    candidate_value_observed: bool
    authorizes_runtime: Literal[False] = False
    replay_digest: Sha256Hex

    @model_validator(mode="after")
    def lanes_are_complete(self) -> "CodeEmbeddingAblationReportV1":
        lanes = tuple(item.lane for item in self.scores)
        if len(lanes) != len(set(lanes)) or set(lanes) != {
            "text_structural",
            "local_vector_candidate",
            "fused_candidate",
        }:
            raise ValueError("code embedding ablation report requires every unique lane")
        by_lane = {item.lane: item for item in self.scores}
        baseline = by_lane["text_structural"]
        fused = by_lane["fused_candidate"]
        expected_value = (
            fused.control_recall_at_k >= baseline.control_recall_at_k
            and fused.semantic_recall_at_k > baseline.semantic_recall_at_k
            and fused.overall_recall_at_k > baseline.overall_recall_at_k
        )
        if self.candidate_value_observed != expected_value:
            raise ValueError("candidate value claim must match the ablation scores")
        return self


class LocalCodeEmbeddingCandidateV1:
    """Deterministic alias hashing for lane mechanics, never learned-model quality."""

    model_id = "local-code-token-evaluation-v1"
    dimensions: Literal[512] = 512
    _IGNORED: ClassVar[frozenset[str]] = frozenset(
        {"a", "an", "the", "to", "for", "of", "code", "budget", "process"}
    )
    _ALIASES: ClassVar[dict[str, str]] = {
        "continue": "resume",
        "rehydrate": "resume",
        "paused": "throttle",
        "throttled": "throttle",
        "request": "request",
        "requests": "request",
        "reboot": "restart",
        "restart": "restart",
        "save": "persist",
        "store": "persist",
        "persist": "persist",
        "page": "pagination",
        "pagination": "pagination",
        "checkpoint": "checkpoint",
        "cursor": "checkpoint",
        "position": "checkpoint",
        "failure": "failure",
        "failures": "failure",
        "crash": "failure",
        "stop": "hide",
        "remove": "hide",
        "hide": "hide",
        "returning": "search",
        "result": "search",
        "results": "search",
        "search": "search",
        "searchable": "search",
        "access": "access",
        "authorization": "access",
        "permission": "access",
        "revocation": "revoke",
        "revoked": "revoke",
        "withdrawn": "revoke",
    }

    @property
    def model_digest(self) -> str:
        return hashlib.sha256(self.canonical_configuration_bytes()).hexdigest()

    def canonical_configuration_bytes(self) -> bytes:
        return json.dumps(
            {
                "aliases": self._ALIASES,
                "dimensions": self.dimensions,
                "feature_policy": "sha256-signed-unigram-bigram-v1",
                "ignored_tokens": sorted(self._IGNORED),
                "model_id": self.model_id,
                "token_policy": "camel-snake-ascii-alphanumeric-casefold-v1",
            },
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        ).encode()

    def embed(self, texts: tuple[str, ...]) -> tuple[tuple[float, ...], ...]:
        return tuple(self._vector(text) for text in texts)

    def _vector(self, text: str) -> tuple[float, ...]:
        values = [0.0] * self.dimensions
        tokens = _tokens(text, aliases=self._ALIASES, ignored=self._IGNORED)
        features = (*tokens, *(f"{left}_{right}" for left, right in pairwise(tokens)))
        for feature in features:
            digest = hashlib.sha256(feature.encode()).digest()
            index = int.from_bytes(digest[:2]) % self.dimensions
            values[index] += 1.0 if digest[2] & 1 else -1.0
        norm = math.sqrt(sum(value * value for value in values))
        if norm == 0:
            values[0] = 1.0
            return tuple(values)
        return tuple(value / norm for value in values)


def _tokens(
    value: str,
    *,
    aliases: dict[str, str] | None = None,
    ignored: frozenset[str] = frozenset(),
) -> tuple[str, ...]:
    separated = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", value).replace("_", " ")
    raw = re.findall(r"[a-z0-9]+", separated.casefold())
    return tuple((aliases or {}).get(item, item) for item in raw if item not in ignored)


def _cosine(left: tuple[float, ...], right: tuple[float, ...]) -> float:
    return sum(first * second for first, second in zip(left, right, strict=True))


def _text_ranking(
    documents: tuple[CodeAblationDocumentV1, ...], query: str
) -> tuple[CodeAblationDocumentV1, ...]:
    query_tokens = set(_tokens(query))
    normalized_query = " ".join(_tokens(query))

    def score(document: CodeAblationDocumentV1) -> tuple[int, int, str]:
        name_tokens = _tokens(document.qualified_name)
        document_tokens = set((*name_tokens, *_tokens(document.text)))
        exact_symbol = int(normalized_query == " ".join(name_tokens[-len(query_tokens) :]))
        return (-exact_symbol, -len(query_tokens & document_tokens), document.document_id)

    return tuple(sorted(documents, key=score))


def _vector_ranking(
    documents: tuple[CodeAblationDocumentV1, ...],
    query: str,
    candidate: LocalCodeEmbeddingCandidateV1,
) -> tuple[CodeAblationDocumentV1, ...]:
    query_vector = candidate.embed((query,))[0]
    vectors = candidate.embed(tuple(f"{item.qualified_name} {item.text}" for item in documents))
    return tuple(
        item
        for item, _vector in sorted(
            zip(documents, vectors, strict=True),
            key=lambda pair: (-_cosine(query_vector, pair[1]), pair[0].document_id),
        )
    )


def _fused_ranking(
    text: tuple[CodeAblationDocumentV1, ...],
    vector: tuple[CodeAblationDocumentV1, ...],
) -> tuple[CodeAblationDocumentV1, ...]:
    text_rank = {item.document_id: rank for rank, item in enumerate(text, start=1)}
    vector_rank = {item.document_id: rank for rank, item in enumerate(vector, start=1)}
    return tuple(
        sorted(
            text,
            key=lambda item: (
                -(
                    1 / (60 + text_rank[item.document_id])
                    + 2 / (60 + vector_rank[item.document_id])
                ),
                item.document_id,
            ),
        )
    )


def _lane_score(
    lane: Literal["text_structural", "local_vector_candidate", "fused_candidate"],
    rankings: tuple[tuple[CodeAblationCaseV1, tuple[CodeAblationDocumentV1, ...]], ...],
    *,
    limit: int,
) -> CodeAblationLaneScoreV1:
    results: list[CodeAblationCaseResultV1] = []
    for case, ranking in rankings:
        names = tuple(item.qualified_name for item in ranking[:limit])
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
                ranked_qualified_names=names,
                reciprocal_rank=reciprocal_rank,
            )
        )

    def recall(category: Literal["control", "semantic"] | None) -> float:
        selected = tuple(item for item in results if category is None or item.category == category)
        return sum(
            item.target_qualified_name in item.ranked_qualified_names for item in selected
        ) / len(selected)

    return CodeAblationLaneScoreV1(
        lane=lane,
        control_recall_at_k=recall("control"),
        semantic_recall_at_k=recall("semantic"),
        overall_recall_at_k=recall(None),
        mean_reciprocal_rank=sum(item.reciprocal_rank for item in results) / len(results),
        cases=tuple(results),
    )


def evaluate_code_embedding_ablation_v1(
    documents: tuple[CodeAblationDocumentV1, ...],
    cases: tuple[CodeAblationCaseV1, ...],
    *,
    limit: int,
) -> CodeEmbeddingAblationReportV1:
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

    candidate = LocalCodeEmbeddingCandidateV1()
    text_rankings = tuple(
        (case, _text_ranking(ordered_documents, case.query)) for case in ordered_cases
    )
    vector_rankings = tuple(
        (case, _vector_ranking(ordered_documents, case.query, candidate)) for case in ordered_cases
    )
    fused_rankings = tuple(
        (case, _fused_ranking(text, vector))
        for (case, text), (_same_case, vector) in zip(text_rankings, vector_rankings, strict=True)
    )
    scores = (
        _lane_score("text_structural", text_rankings, limit=limit),
        _lane_score("local_vector_candidate", vector_rankings, limit=limit),
        _lane_score("fused_candidate", fused_rankings, limit=limit),
    )
    by_lane = {item.lane: item for item in scores}
    baseline = by_lane["text_structural"]
    fused = by_lane["fused_candidate"]
    value = (
        fused.control_recall_at_k >= baseline.control_recall_at_k
        and fused.semantic_recall_at_k > baseline.semantic_recall_at_k
        and fused.overall_recall_at_k > baseline.overall_recall_at_k
    )
    unsigned = CodeEmbeddingAblationReportV1(
        limit=limit,
        model_id=candidate.model_id,
        model_digest=candidate.model_digest,
        dimensions=candidate.dimensions,
        scores=scores,
        candidate_value_observed=value,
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
