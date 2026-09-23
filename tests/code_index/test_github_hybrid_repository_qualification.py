import json
from collections.abc import Callable
from pathlib import Path

import pytest
from psycopg import Connection

from fyralis.code_index import JINA_CODE_MODEL_DIGEST_V1, JINA_CODE_MODEL_DIMENSIONS_V1
from fyralis.code_index.public_qualification import (
    PublicGitHubRepositoryV1,
    qualify_public_repository_tree_v1,
)
from scripts.run_github_hybrid_repository_qualification import (
    HybridQualificationFixtureV1,
    HybridRetrievalProbeV1,
    qualify_hybrid_repository_v1,
)

FIXTURE = Path(__file__).parent / "fixtures" / "github_hybrid_alpen_v1.json"


class _EmbeddingModel:
    model_digest = JINA_CODE_MODEL_DIGEST_V1
    dimensions = JINA_CODE_MODEL_DIMENSIONS_V1

    def embed(self, texts: tuple[str, ...]) -> tuple[tuple[float, ...], ...]:
        vectors = []
        for text in texts:
            normalized = text.casefold()
            values = [0.0] * self.dimensions
            values[
                0
                if "retry" in normalized or "recover a failed operation later" in normalized
                else 1
            ] = 1.0
            vectors.append(tuple(values))
        return tuple(vectors)


def _repository() -> PublicGitHubRepositoryV1:
    return PublicGitHubRepositoryV1(
        owner="example",
        name="hybrid",
        repository_id=501,
        commit_sha="a" * 40,
    )


def _tree(root: Path) -> None:
    root.mkdir()
    (root / "retry.rs").write_text(
        "pub fn retry_after_failure() -> bool { true }\n", encoding="utf-8"
    )
    (root / "checkpoint.go").write_text(
        "package checkpoint\nfunc DurableCheckpoint() bool { return true }\n", encoding="utf-8"
    )


def _baseline(root: Path) -> dict[str, object]:
    return {
        "schema_version": 1,
        "operation": "public_github_code_graph_qualification",
        "credential_used": False,
        "github_write_performed": False,
        "model_or_think_invoked": False,
        "graph": qualify_public_repository_tree_v1(root, _repository()),
    }


def test_hybrid_qualification_uses_real_application_fusion_and_records_complete_vectors(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    tmp_path: Path,
) -> None:
    root = tmp_path / "repository"
    _tree(root)

    receipt = qualify_hybrid_repository_v1(
        root=root,
        baseline=_baseline(root),
        connect=connection_factory,
        probes=(
            HybridRetrievalProbeV1(
                repository_id=501,
                name="checkpoint_symbol",
                category="control",
                question="Where is DurableCheckpoint implemented?",
                expected_path="checkpoint.go",
            ),
            HybridRetrievalProbeV1(
                repository_id=501,
                name="retry_semantic",
                category="semantic",
                question="Where can the system recover a failed operation later?",
                expected_path="retry.rs",
            ),
        ),
        embedding_model=_EmbeddingModel(),
        result_limit=12,
        minimum_control_recall=1.0,
        minimum_semantic_recall=1.0,
        maximum_seconds=30.0,
        maximum_peak_rss_bytes=2_000_000_000,
    )

    assert receipt["quality_gate_passed"] is True
    assert receipt["graph"]["embedding_complete"] is True
    assert receipt["graph"]["embedded_chunks"] == receipt["graph"]["chunk_count"]
    assert receipt["graph"]["reused_chunk_embeddings"] == 0
    assert receipt["lanes"]["hybrid"]["control_recall_at_k"] == 1.0
    assert receipt["lanes"]["hybrid"]["semantic_recall_at_k"] == 1.0
    assert receipt["exact_snapshot_provenance_verified"] is True
    semantic = next(item for item in receipt["probes"] if item["name"] == "retry_semantic")
    assert semantic["hybrid"]["matched"] is True
    assert "semantic" in semantic["hybrid"]["expected_path_routes"]
    assert receipt["provider_contacted"] is False
    assert receipt["external_model_or_think_invoked"] is False
    assert "retry_after_failure" not in json.dumps(receipt)


def test_frozen_alpen_fixture_is_exact_and_balanced() -> None:
    fixture = HybridQualificationFixtureV1.model_validate_json(FIXTURE.read_bytes(), strict=True)

    assert tuple(item.repository_id for item in fixture.repositories) == (795558005, 986979814)
    assert len(fixture.probes) == 16
    for repository_id in (795558005, 986979814):
        cases = tuple(item for item in fixture.probes if item.repository_id == repository_id)
        assert sum(item.category == "control" for item in cases) == 4
        assert sum(item.category == "semantic" for item in cases) == 4
    assert fixture.result_limit == 12
    assert fixture.minimum_control_recall == 1.0
    assert fixture.minimum_semantic_recall == 0.5


def test_hybrid_fixture_rejects_unknown_fields() -> None:
    value = json.loads(FIXTURE.read_text(encoding="utf-8"))
    value["unexpected"] = True

    with pytest.raises(ValueError):
        HybridQualificationFixtureV1.model_validate_json(json.dumps(value), strict=True)


def test_hybrid_fixture_requires_explicit_repository_and_both_probe_categories() -> None:
    value = json.loads(FIXTURE.read_text(encoding="utf-8"))
    del value["probes"][0]["repository_id"]
    with pytest.raises(ValueError):
        HybridQualificationFixtureV1.model_validate_json(json.dumps(value), strict=True)

    value = json.loads(FIXTURE.read_text(encoding="utf-8"))
    value["probes"] = [
        item
        for item in value["probes"]
        if item["repository_id"] != 795558005 or item["category"] != "semantic"
    ]
    with pytest.raises(ValueError, match="control and semantic"):
        HybridQualificationFixtureV1.model_validate_json(json.dumps(value), strict=True)
