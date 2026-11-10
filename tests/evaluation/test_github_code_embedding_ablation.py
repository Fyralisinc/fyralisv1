import hashlib
import json
import math
from pathlib import Path

import pytest

from fyralis.evaluation.github_code_embedding_ablation import (
    CodeAblationCaseV1,
    CodeAblationDocumentV1,
    LocalCodeEmbeddingCandidateV1,
    evaluate_code_embedding_ablation_v1,
)

FIXTURE = Path(__file__).parent / "fixtures" / "github_code_embedding_ablation_v1.json"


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
            document_id="access",
            qualified_name="src.access.hide_revoked_repository",
            text="Remove searchable code when installation permission is withdrawn.",
        ),
        CodeAblationDocumentV1(
            document_id="noise",
            qualified_name="src.notifications.deliver_digest",
            text="Send a daily notification summary to one recipient.",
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
            query="continue throttled requests after reboot",
            target_qualified_name="src.rate_limit.RateWindow.restore_from_checkpoint",
        ),
        CodeAblationCaseV1(
            case_id="semantic-cursor",
            category="semantic",
            query="save the page checkpoint between failures",
            target_qualified_name="src.cursor_store.persist_cursor",
        ),
        CodeAblationCaseV1(
            case_id="semantic-access",
            category="semantic",
            query="stop returning results after access revocation",
            target_qualified_name="src.access.hide_revoked_repository",
        ),
    )


def test_local_candidate_is_deterministic_normalized_and_digest_pinned() -> None:
    candidate = LocalCodeEmbeddingCandidateV1()

    first, synonym, unrelated = candidate.embed(
        (
            "continue throttled requests after reboot",
            "rehydrate paused request budget after restart",
            "calculate invoice total",
        )
    )

    assert len(first) == candidate.dimensions == 512
    assert first == synonym
    assert first != unrelated
    assert math.isclose(math.sqrt(sum(value * value for value in first)), 1.0)
    assert candidate.model_id == "local-code-token-evaluation-v1"
    assert (
        candidate.model_digest
        == hashlib.sha256(candidate.canonical_configuration_bytes()).hexdigest()
    )


def test_ablation_is_order_independent_and_candidate_adds_bounded_recall() -> None:
    first = evaluate_code_embedding_ablation_v1(_documents(), _cases(), limit=1)
    replay = evaluate_code_embedding_ablation_v1(
        tuple(reversed(_documents())), tuple(reversed(_cases())), limit=1
    )

    assert first == replay
    scores = {score.lane: score for score in first.scores}
    assert scores["text_structural"].control_recall_at_k == 1.0
    assert scores["fused_candidate"].control_recall_at_k == 1.0
    assert (
        scores["fused_candidate"].semantic_recall_at_k
        > scores["text_structural"].semantic_recall_at_k
    )
    assert (
        scores["fused_candidate"].overall_recall_at_k
        > scores["text_structural"].overall_recall_at_k
    )
    assert first.candidate_value_observed is True
    assert first.authorizes_runtime is False


def test_ablation_rejects_ambiguous_document_identity() -> None:
    duplicate = _documents()[0].model_copy(update={"document_id": "rate-copy"})

    with pytest.raises(ValueError, match="qualified names"):
        evaluate_code_embedding_ablation_v1((*_documents(), duplicate), _cases(), limit=1)


def test_fixture_is_synthetic_versioned_and_contains_no_credentials() -> None:
    raw = FIXTURE.read_bytes()
    fixture = json.loads(raw)

    assert hashlib.sha256(raw).hexdigest() == (
        "ea07aa2ff601b1a470b6694c1fad7ee3b3037f70adf9b78973592b3b4d104d9f"
    )
    assert fixture["schema_version"] == "github-code-embedding-ablation-v1"
    assert len(fixture["files"]) == 6
    assert len(fixture["cases"]) == 6
    assert len({item["case_id"] for item in fixture["cases"]}) == 6
    assert b"ghp_" not in raw
    assert b"PRIVATE KEY" not in raw
    assert b"xoxb-" not in raw
