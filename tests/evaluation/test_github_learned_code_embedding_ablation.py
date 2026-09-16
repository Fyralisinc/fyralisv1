import hashlib
import json
import math
from pathlib import Path

import pytest

from fyralis.evaluation.github_code_embedding_ablation import (
    CodeAblationCaseV1,
    CodeAblationDocumentV1,
)
from fyralis.evaluation.github_learned_code_embedding_ablation import (
    LearnedCodeEmbeddingIdentityV1,
    evaluate_learned_code_embedding_ablation_v1,
)

FIXTURE = Path(__file__).parent / "fixtures" / "github_code_embedding_ablation_v1.json"


class _SemanticEmbedder:
    identity = LearnedCodeEmbeddingIdentityV1(
        repository_id="example/code-model",
        repository_revision="a" * 40,
        artifact_sha256="b" * 64,
        tokenizer_sha256="c" * 64,
        configuration_sha256="d" * 64,
        pooling_sha256="e" * 64,
        runtime_id="test-runtime==1.0",
        dimensions=3,
        maximum_tokens=128,
    )

    def embed(self, texts: tuple[str, ...]) -> tuple[tuple[float, ...], ...]:
        vectors = []
        for text in texts:
            lowered = text.casefold()
            if any(
                term in lowered
                for term in ("resume", "continue", "rehydrate", "restore_from_checkpoint")
            ):
                vector = (1.0, 0.0, 0.0)
            elif "cursor" in lowered or "page checkpoint" in lowered or "pagination" in lowered:
                vector = (0.0, 1.0, 0.0)
            else:
                vector = (0.0, 0.0, 1.0)
            vectors.append(vector)
        return tuple(vectors)


def _documents() -> tuple[CodeAblationDocumentV1, ...]:
    return (
        CodeAblationDocumentV1(
            document_id="rate",
            qualified_name="src.rate_limit.RateWindow.restore_from_checkpoint",
            text="Rehydrate the paused request budget after a process restart.",
        ),
        CodeAblationDocumentV1(
            document_id="cursor",
            qualified_name="src.cursor_store.persist_cursor",
            text="Store the pagination position so collection can recover after a crash.",
        ),
        CodeAblationDocumentV1(
            document_id="noise",
            qualified_name="src.notifications.deliver_digest",
            text="Send a daily notification summary.",
        ),
    )


def _cases() -> tuple[CodeAblationCaseV1, ...]:
    return (
        CodeAblationCaseV1(
            case_id="control",
            category="control",
            query="restore_from_checkpoint",
            target_qualified_name="src.rate_limit.RateWindow.restore_from_checkpoint",
        ),
        CodeAblationCaseV1(
            case_id="semantic-rate",
            category="semantic",
            query="continue requests after reboot",
            target_qualified_name="src.rate_limit.RateWindow.restore_from_checkpoint",
        ),
        CodeAblationCaseV1(
            case_id="semantic-cursor",
            category="semantic",
            query="save the page checkpoint between failures",
            target_qualified_name="src.cursor_store.persist_cursor",
        ),
    )


def test_learned_ablation_binds_exact_identity_and_is_order_independent() -> None:
    embedder = _SemanticEmbedder()

    first = evaluate_learned_code_embedding_ablation_v1(
        _documents(), _cases(), embedder=embedder, limit=1
    )
    replay = evaluate_learned_code_embedding_ablation_v1(
        tuple(reversed(_documents())),
        tuple(reversed(_cases())),
        embedder=embedder,
        limit=1,
    )

    assert first == replay
    assert first.model_identity == embedder.identity
    assert first.authorizes_runtime is False
    assert first.model_value_observed is True
    vector = next(score for score in first.scores if score.lane == "learned_vector_candidate")
    assert vector.semantic_recall_at_k == 1.0


def test_learned_ablation_rejects_wrong_vector_dimensions_and_non_finite_values() -> None:
    class _WrongDimensions(_SemanticEmbedder):
        def embed(self, texts: tuple[str, ...]) -> tuple[tuple[float, ...], ...]:
            return tuple((1.0, 0.0) for _ in texts)

    class _NonFinite(_SemanticEmbedder):
        def embed(self, texts: tuple[str, ...]) -> tuple[tuple[float, ...], ...]:
            return tuple((math.nan, 0.0, 0.0) for _ in texts)

    with pytest.raises(ValueError, match="dimensions"):
        evaluate_learned_code_embedding_ablation_v1(
            _documents(), _cases(), embedder=_WrongDimensions(), limit=1
        )
    with pytest.raises(ValueError, match="finite"):
        evaluate_learned_code_embedding_ablation_v1(
            _documents(), _cases(), embedder=_NonFinite(), limit=1
        )


def test_existing_frozen_fixture_remains_the_untuned_model_gate() -> None:
    raw = FIXTURE.read_bytes()
    fixture = json.loads(raw)

    assert hashlib.sha256(raw).hexdigest() == (
        "ea07aa2ff601b1a470b6694c1fad7ee3b3037f70adf9b78973592b3b4d104d9f"
    )
    assert fixture["schema_version"] == "github-code-embedding-ablation-v1"
    assert len(fixture["cases"]) == 6
