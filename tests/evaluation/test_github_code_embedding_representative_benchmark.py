import hashlib
import json
from pathlib import Path

from fyralis.evaluation.github_code_embedding_ablation import (
    CodeAblationCaseV1,
    CodeAblationDocumentV1,
)
from fyralis.evaluation.github_code_embedding_representative import (
    MINIMUM_SEMANTIC_RECALL_GAIN,
    evaluate_representative_code_embedding_v1,
)
from fyralis.evaluation.github_learned_code_embedding_ablation import (
    LearnedCodeEmbeddingIdentityV1,
)

FIXTURE = Path(__file__).parent / "fixtures" / "github_code_embedding_representative_v1.json"


class _RepresentativeEmbedder:
    identity = LearnedCodeEmbeddingIdentityV1(
        repository_id="example/representative-model",
        repository_revision="a" * 40,
        artifact_sha256="b" * 64,
        tokenizer_sha256="c" * 64,
        configuration_sha256="d" * 64,
        pooling_sha256="e" * 64,
        runtime_id="test-runtime==1.0",
        dimensions=6,
        maximum_tokens=128,
    )
    _GROUPS = (
        ("resume", "rehydrate"),
        ("callback", "signature"),
        ("participant", "account"),
        ("downstream", "commit"),
        ("archive", "non-text"),
        ("reasoning", "entity"),
    )

    def embed(self, texts: tuple[str, ...]) -> tuple[tuple[float, ...], ...]:
        vectors = []
        for text in texts:
            lowered = text.casefold()
            values = tuple(
                1.0 if any(term in lowered for term in group) else 0.0 for group in self._GROUPS
            )
            vectors.append(values if any(values) else (1.0, 1.0, 1.0, 1.0, 1.0, 1.0))
        return tuple(vectors)


def _documents() -> tuple[CodeAblationDocumentV1, ...]:
    values = (
        ("rate", "src.rate.restore", "Rehydrate a paused request budget."),
        ("webhook", "src.webhook.verify", "Authenticate a callback signature."),
        ("actor", "src.actor.resolve", "Bind an account identity."),
        ("outbox", "src.outbox.publish", "Publish downstream after commit."),
        ("archive", "src.archive.skip", "Exclude an archive and non-text blob."),
        ("ground", "src.route.hold", "Wait for entity grounding before reasoning."),
        ("noise", "src.invoice.total", "Calculate an invoice total."),
    )
    return tuple(
        CodeAblationDocumentV1(document_id=item[0], qualified_name=item[1], text=item[2])
        for item in values
    )


def _cases() -> tuple[CodeAblationCaseV1, ...]:
    values = (
        ("control", "control", "invoice total", "src.invoice.total"),
        ("rate", "semantic", "resume API calls", "src.rate.restore"),
        ("webhook", "semantic", "prove an incoming callback", "src.webhook.verify"),
        ("actor", "semantic", "identify a participant", "src.actor.resolve"),
        ("outbox", "semantic", "notify downstream", "src.outbox.publish"),
        ("archive", "semantic", "ignore compressed archives", "src.archive.skip"),
        ("ground", "semantic", "stop reasoning before entities resolve", "src.route.hold"),
    )
    return tuple(
        CodeAblationCaseV1(
            case_id=item[0],
            category=item[1],
            query=item[2],
            target_qualified_name=item[3],
        )
        for item in values
    )


def test_representative_fixture_is_frozen_sanitized_and_balanced() -> None:
    raw = FIXTURE.read_bytes()
    fixture = json.loads(raw)

    assert hashlib.sha256(raw).hexdigest() == (
        "486b96bb8d243addee4a3beed17e66b0bfba3f20faeec39a081c297a32d4c7dd"
    )
    assert fixture["schema_version"] == "github-code-embedding-representative-v1"
    assert len(fixture["files"]) == 32
    assert len(fixture["cases"]) == 32
    assert sum(item["category"] == "control" for item in fixture["cases"]) == 8
    assert sum(item["category"] == "semantic" for item in fixture["cases"]) == 24
    assert len({item["path"] for item in fixture["files"]}) == 32
    assert len({item["case_id"] for item in fixture["cases"]}) == 32
    assert b"ghp_" not in raw
    assert b"xoxb-" not in raw
    assert b"PRIVATE KEY" not in raw


def test_representative_gate_is_order_independent_and_beats_both_references() -> None:
    first = evaluate_representative_code_embedding_v1(
        _documents(), _cases(), embedder=_RepresentativeEmbedder(), limit=1
    )
    replay = evaluate_representative_code_embedding_v1(
        tuple(reversed(_documents())),
        tuple(reversed(_cases())),
        embedder=_RepresentativeEmbedder(),
        limit=1,
    )

    assert first == replay
    assert MINIMUM_SEMANTIC_RECALL_GAIN == 0.15
    assert first.representative_value_observed is True
    assert first.authorizes_persistence is False
    assert first.authorizes_runtime is False
    scores = {item.lane: item for item in first.scores}
    assert scores["learned_fused_candidate"].control_recall_at_k == 1.0
    assert scores["learned_fused_candidate"].semantic_recall_at_k >= 5 / 6
    assert scores["learned_fused_candidate"].semantic_recall_at_k >= (
        max(
            scores["text_structural"].semantic_recall_at_k,
            scores["handcrafted_vector_candidate"].semantic_recall_at_k,
        )
        + MINIMUM_SEMANTIC_RECALL_GAIN
    )
