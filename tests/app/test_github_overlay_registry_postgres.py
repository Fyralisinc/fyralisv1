from collections.abc import Callable
from datetime import datetime
from pathlib import Path

import psycopg
from psycopg import Connection

from fyralis.app.github_overlay_registry import GitHubPullOverlayRegistryV1
from fyralis.app.github_pull_overlay import GitHubPullCodeOverlayV1
from fyralis.code_index import CodeIndexServiceV1
from fyralis.foundation import EvidenceId, FrozenClock
from tests.code_index.test_postgres_runtime import _authority, _identity, _repository


def test_registry_activates_and_replays_only_an_exact_ready_overlay(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    postgres_database_url: str,
    instant: datetime,
    tmp_path: Path,
) -> None:
    default_root = tmp_path / "default"
    _repository(default_root)
    head_root = tmp_path / "head"
    (head_root / "src").mkdir(parents=True)
    (head_root / "src" / "retry.py").write_text("def changed():\n    return 2\n")
    service = CodeIndexServiceV1(connection_factory, clock=FrozenClock(instant))
    base = service.build(default_root, identity=_identity(), authority=_authority())
    head = service.build(
        head_root,
        identity=_identity("b" * 40, branch_role="pull_request_head_overlay"),
        authority=_authority(),
    )
    overlay = GitHubPullCodeOverlayV1(
        tenant_id="tenant-synthetic",
        source_instance_id="github:synthetic",
        connector_installation_id="installation-synthetic",
        installation_generation=3,
        provider_repository_id=501,
        pull_number=94,
        provider_pull_request_id=94094,
        evidence_ids=(EvidenceId("ev_pr_94"),),
        base_commit_sha="a" * 40,
        base_generation_id=base.generation_id,
        head_commit_sha="b" * 40,
        head_generation_id=head.generation_id,
        relationship_digest="6" * 64,
        capture_digest="7" * 64,
        changed_paths=("src/retry.py",),
    )
    registry = GitHubPullOverlayRegistryV1(connection_factory, clock=FrozenClock(instant))

    assert registry.register(overlay, authority=_authority()) == overlay
    assert registry.register(overlay, authority=_authority()) == overlay
    assert registry.reconcile(_authority(), open_pulls=((501, 94),)) == 0
    assert registry.reconcile(_authority(), open_pulls=()) == 1
    with psycopg.connect(postgres_database_url) as connection:
        assert connection.execute(
            "SELECT active, count(*) FROM retrieval.code_pull_overlays GROUP BY active"
        ).fetchall() == [(False, 1)]
