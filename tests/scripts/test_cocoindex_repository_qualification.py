import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import psycopg
import pytest
from psycopg import Connection

from fyralis.code_index.public_qualification import (
    PublicGitHubRepositoryV1,
    qualify_public_repository_tree_v1,
)
from scripts.run_cocoindex_repository_qualification import (
    CocoIndexQualificationError,
    RepositoryRetrievalProbeV1,
    qualify_repository_v1,
)


def _repository() -> PublicGitHubRepositoryV1:
    return PublicGitHubRepositoryV1(
        owner="example",
        name="polyglot",
        repository_id=501,
        commit_sha="a" * 40,
    )


def _tree(root: Path) -> None:
    root.mkdir()
    (root / "checkpoint.rs").write_text(
        "pub fn durable_checkpoint() -> bool { true }\n", encoding="utf-8"
    )
    (root / "worker.py").write_text(
        "def resume_worker() -> str:\n    return 'ready'\n", encoding="utf-8"
    )
    (root / "retry.ts").write_text(
        "export function retryBudget(): number { return 8; }\n", encoding="utf-8"
    )
    (root / "Cargo.toml").write_text(
        '[workspace]\nresolver = "2"\nmembers = ["checkpoint"]\n', encoding="utf-8"
    )
    (root / "future.zig").write_text("pub fn futureOnly() void {}\n", encoding="utf-8")


def _baseline(root: Path) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "operation": "public_github_code_graph_qualification",
        "credential_used": False,
        "github_write_performed": False,
        "model_or_think_invoked": False,
        "graph": qualify_public_repository_tree_v1(root, _repository()),
    }


def test_qualification_matches_baseline_builds_replays_and_retrieves_broad_languages(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    postgres_database_url: str,
    tmp_path: Path,
) -> None:
    root = tmp_path / "repository"
    _tree(root)

    receipt = qualify_repository_v1(
        root=root,
        baseline=_baseline(root),
        connect=connection_factory,
        probes=(
            RepositoryRetrievalProbeV1(
                name="typescript_retry",
                query="retryBudget",
                expected_path="retry.ts",
            ),
            RepositoryRetrievalProbeV1(
                name="toml_workspace",
                query="workspace resolver members",
                expected_path="Cargo.toml",
            ),
        ),
        maximum_seconds=30.0,
        maximum_peak_rss_bytes=2_000_000_000,
    )

    assert receipt["baseline_verified"] is True
    assert receipt["deterministic_replay"] is True
    assert receipt["production_qualified"] is False
    assert receipt["provider_contacted"] is False
    assert receipt["model_or_think_invoked"] is False
    assert receipt["graph_integrity"] == {
        "dangling_edge_references": 0,
        "stored_chunks": receipt["cocoindex"]["chunk_count"],
        "stored_edges": receipt["cocoindex"]["edge_count"],
        "stored_symbols": receipt["cocoindex"]["symbol_count"],
    }
    assert receipt["baseline"]["selected_files"] == 2
    assert receipt["cocoindex"]["selected_files"] == 4
    assert receipt["cocoindex"]["languages"] == {
        "python": 1,
        "rust": 1,
        "toml": 1,
        "typescript": 1,
    }
    assert receipt["cocoindex"]["exclusion_reasons"] == {"unsupported_syntax_language": 1}
    assert receipt["cocoindex"]["symbol_enrichment_eligible_files"] == 2
    assert receipt["cocoindex"]["symbol_enrichment_completed_files"] == 2
    assert receipt["cocoindex"]["symbol_enrichment_failed_files"] == 0
    assert all(probe["matched_expected_path"] for probe in receipt["retrieval_probes"])
    assert all("text" not in probe for probe in receipt["retrieval_probes"])
    assert "return 'ready'" not in json.dumps(receipt)
    with psycopg.connect(postgres_database_url) as connection:
        assert connection.execute(
            "SELECT count(*) FROM retrieval.code_index_generations"
        ).fetchone() == (1,)
    with pytest.raises(CocoIndexQualificationError, match="not clean"):
        qualify_repository_v1(
            root=root,
            baseline=_baseline(root),
            connect=connection_factory,
            probes=(),
            maximum_seconds=30.0,
            maximum_peak_rss_bytes=2_000_000_000,
        )


def test_qualification_rejects_a_root_that_no_longer_matches_the_frozen_baseline(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    tmp_path: Path,
) -> None:
    root = tmp_path / "repository"
    _tree(root)
    baseline = _baseline(root)
    (root / "worker.py").write_text("def changed():\n    return True\n", encoding="utf-8")

    with pytest.raises(CocoIndexQualificationError, match="baseline"):
        qualify_repository_v1(
            root=root,
            baseline=baseline,
            connect=connection_factory,
            probes=(),
            maximum_seconds=30.0,
            maximum_peak_rss_bytes=2_000_000_000,
        )


def test_retrieval_probe_contract_rejects_unknown_fields() -> None:
    with pytest.raises(ValueError):
        RepositoryRetrievalProbeV1.model_validate(
            {
                "name": "retry",
                "query": "retryBudget",
                "expected_path": "retry.ts",
                "unexpected": True,
            },
            strict=True,
        )
