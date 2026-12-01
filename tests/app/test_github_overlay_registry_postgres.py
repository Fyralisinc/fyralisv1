from collections.abc import Callable
from datetime import datetime
from pathlib import Path

import psycopg
import pytest
from psycopg import Connection

from fyralis.app.github_effective_overlay import (
    GitHubEffectiveCodeContextV2,
    GitHubEffectiveOverlaySearchV1,
)
from fyralis.app.github_explicit_snapshot_reader import GitHubPostgresSnapshotReaderV1
from fyralis.app.github_overlay_registry import GitHubPullOverlayRegistryV1
from fyralis.app.github_pull_overlay import (
    GitHubCodeSnapshotSelectionV1,
    GitHubPullCodeOverlayV1,
    GitHubPullOverlaySelectionResultV1,
)
from fyralis.code_index import CodeIndexServiceV1, CodeNodeKindV1, CodeNodeReferenceV1
from fyralis.foundation import EvidenceId, FrozenClock
from fyralis.semantic_loop import InlineCodeSearchNeedV2, InlineCodeSearchRequestV2
from tests.code_index.test_postgres_runtime import (
    _authority,
    _EmbeddingModel,
    _identity,
    _repository,
)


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
    assert registry.active_overlays(_authority()) == (overlay,)
    assert (
        registry.active_overlays(_authority().model_copy(update={"allowed_repository_ids": (902,)}))
        == ()
    )
    assert (
        registry.active_overlays(_authority().model_copy(update={"installation_generation": 4}))
        == ()
    )
    assert registry.reconcile(_authority(), open_pulls=((501, 94),)) == 0
    assert registry.reconcile(_authority(), open_pulls=()) == 1
    assert registry.active_overlays(_authority()) == ()
    with psycopg.connect(postgres_database_url) as connection:
        assert connection.execute(
            "SELECT active, count(*) FROM retrieval.code_pull_overlays GROUP BY active"
        ).fetchall() == [(False, 1)]
    # Fresh source/canonical witnesses may reopen this immutable graph with renewed bindings.
    reopened = overlay.model_copy(
        update={
            "evidence_ids": (EvidenceId("ev_pr_94_reopened"),),
            "relationship_digest": "8" * 64,
            "capture_digest": "9" * 64,
        }
    )
    assert registry.register(reopened, authority=_authority()) == reopened
    assert registry.active_overlays(_authority()) == (reopened,)
    with pytest.raises(ValueError):
        registry.register(reopened.model_copy(update={"pull_number": 95}), authority=_authority())


@pytest.mark.parametrize("detached_base", [False, True])
def test_explicit_snapshot_reader_is_path_bounded_and_denies_retired_overlay(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tmp_path: Path,
    detached_base: bool,
) -> None:
    default_root = tmp_path / "default"
    _repository(default_root)
    head_root = tmp_path / "head"
    (head_root / "src").mkdir(parents=True)
    (head_root / "src" / "retry.py").write_text(
        "def changed_marker():\n    return 2\n\n"
        "def changed_neighbor():\n    return changed_marker()\n"
    )
    service = CodeIndexServiceV1(connection_factory, clock=FrozenClock(instant))
    embedding_model = _EmbeddingModel()
    if detached_base:
        current_root = tmp_path / "current-default"
        _repository(current_root, changed=True)
        service.build(current_root, identity=_identity("d" * 40), authority=_authority())
    base = service.build(
        default_root,
        identity=_identity(embedding=True).model_copy(
            update={"branch_role": "pull_request_base" if detached_base else "default"}
        ),
        authority=_authority(),
        embedding_model=embedding_model,
    )
    head = service.build(
        head_root,
        identity=_identity(
            "b" * 40,
            branch_role="pull_request_head_overlay",
            embedding=True,
        ),
        authority=_authority(),
        embedding_model=embedding_model,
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
    if detached_base:
        with connection_factory() as c:
            assert c.execute(
                "SELECT g.repository_commit_sha FROM retrieval.code_repository_heads h "
                "JOIN retrieval.code_index_generations g ON g.generation_id=h.current_generation_id"
            ).fetchone() == ("d" * 40,)
        with pytest.raises(PermissionError):
            service.search_lexical_snapshot(
                "obsolete_marker",
                generation_id=base.generation_id,
                provider_repository_id=501,
                repository_commit_sha="a" * 40,
                include_paths=(),
                exclude_paths=(),
                authority=_authority(),
                limit=5,
            )
    registry.register(overlay, authority=_authority())
    if detached_base:
        witnesses = registry.active_pull_base_identities(_authority())
        assert len(witnesses) == 1 and witnesses[0].branch_role == "pull_request_base"
        assert witnesses[0].repository_commit_sha == "a" * 40
        assert registry.active_pull_base_identities(_authority(generation=4)) == ()

    reader = GitHubPostgresSnapshotReaderV1(
        service,
        authority_reader=_authority,
        embedding_model=embedding_model,
    )

    with pytest.raises(ValueError, match="canonical"):
        reader.search_lexical_snapshot(
            "obsolete_marker",
            generation_id=base.generation_id,
            provider_repository_id=501,
            repository_commit_sha="a" * 40,
            include_paths=(),
            exclude_paths=("../secret.py",),
            limit=5,
        )
    assert reader.search_lexical_snapshot(
        "obsolete_marker",
        generation_id=base.generation_id,
        provider_repository_id=501,
        repository_commit_sha="a" * 40,
        include_paths=(),
        exclude_paths=("src/retry.py",),
        limit=5,
    )
    head_hits = reader.search_lexical_snapshot(
        "changed_marker",
        generation_id=head.generation_id,
        provider_repository_id=501,
        repository_commit_sha="b" * 40,
        include_paths=("src/retry.py",),
        exclude_paths=(),
        limit=5,
    )
    assert {item.path for item in head_hits} == {"src/retry.py"}
    request = InlineCodeSearchRequestV2(
        needs=(InlineCodeSearchNeedV2(question="return", evidence_ids=(EvidenceId("ev_pr_94"),)),)
    )
    selections = GitHubPullOverlaySelectionResultV1(
        selections=(
            GitHubCodeSnapshotSelectionV1(
                need_ordinal=1,
                evidence_ids=(EvidenceId("ev_pr_94"),),
                provider_repository_id=501,
                repository_commit_sha="b" * 40,
                code_generation_id=head.generation_id,
                base_repository_commit_sha="a" * 40,
                base_code_generation_id=base.generation_id,
                snapshot_kind="pull_request_head_overlay",
                pull_number=94,
                unmerged=True,
                changed_paths=("src/retry.py",),
            ),
        )
    )
    hits = (
        GitHubEffectiveOverlaySearchV1(reader)
        .search(request, selections, limit_per_need=20)
        .needs[0]
        .hits
    )
    assert any(
        item.path == "src/retry.py" and item.repository_commit_sha == "b" * 40 for item in hits
    )
    assert not any(
        item.path == "src/retry.py" and item.repository_commit_sha == "a" * 40 for item in hits
    )
    assert all(item.repository_commit_sha == "b" * 40 for item in hits)
    semantic_hits = (
        GitHubEffectiveOverlaySearchV1(reader)
        .search_semantic(request, selections, limit_per_need=20)
        .needs[0]
        .hits
    )
    assert semantic_hits
    assert all(
        item.path == "src/retry.py" and item.repository_commit_sha == "b" * 40
        for item in semantic_hits
    )
    effective_context = GitHubEffectiveCodeContextV2(
        selector=type(
            "StaticSelector",
            (),
            {"select": lambda _self, _request: selections},
        )(),
        search=GitHubEffectiveOverlaySearchV1(reader),
    ).search(request)
    assert effective_context.needs[0].unmerged is True
    assert any(item.repository_commit_sha == "b" * 40 for item in effective_context.excerpts)
    assert not any(item.repository_commit_sha == "a" * 40 for item in effective_context.excerpts)
    assert not any(
        item.path == "src/retry.py" and item.repository_commit_sha == "a" * 40
        for item in effective_context.excerpts
    )
    cross_route_request = InlineCodeSearchRequestV2(
        needs=(
            InlineCodeSearchNeedV2(
                question="return stable_helper", evidence_ids=(EvidenceId("ev_pr_94"),)
            ),
        )
    )
    cross_route_context = GitHubEffectiveCodeContextV2(
        selector=type(
            "StaticSelector",
            (),
            {"select": lambda _self, _request: selections},
        )(),
        search=GitHubEffectiveOverlaySearchV1(reader),
    ).search(cross_route_request)
    assert cross_route_context.excerpts
    assert all(
        item.path == "src/retry.py" and item.repository_commit_sha == "b" * 40
        for item in cross_route_context.excerpts
    )
    exact_request = InlineCodeSearchRequestV2(
        needs=(
            InlineCodeSearchNeedV2(
                question="changed_marker", evidence_ids=(EvidenceId("ev_pr_94"),)
            ),
        )
    )
    exact_hits = (
        GitHubEffectiveOverlaySearchV1(reader)
        .search_exact_symbols(exact_request, selections, limit_per_need=10)
        .needs[0]
        .hits
    )
    assert exact_hits
    assert all(
        item.path == "src/retry.py" and item.repository_commit_sha == "b" * 40
        for item in exact_hits
    )
    head_expansion = GitHubEffectiveOverlaySearchV1(reader).expand_structural(
        exact_hits[0], selections.selections[0], edge_limit=20, hit_limit=10
    )
    assert head_expansion.edges
    assert head_expansion.hits
    assert all(
        item.path == "src/retry.py" and item.repository_commit_sha == "b" * 40
        for item in head_expansion.hits
    )
    base_symbol_request = InlineCodeSearchRequestV2(
        needs=(
            InlineCodeSearchNeedV2(
                question="stable_helper", evidence_ids=(EvidenceId("ev_pr_94"),)
            ),
        )
    )
    base_symbol_hits = (
        GitHubEffectiveOverlaySearchV1(reader)
        .search_exact_symbols(base_symbol_request, selections, limit_per_need=10)
        .needs[0]
        .hits
    )
    assert base_symbol_hits
    assert all(
        item.path == "src/stable.py" and item.repository_commit_sha == "a" * 40
        for item in base_symbol_hits
    )
    replaced_base_hits = reader.search_exact_symbol_chunks_snapshot(
        "RateLimiter.resume",
        generation_id=base.generation_id,
        provider_repository_id=501,
        repository_commit_sha="a" * 40,
        include_paths=(),
        exclude_paths=(),
        limit=10,
    )
    assert replaced_base_hits
    excluded_edge_id = "edge_v1_" + "8" * 64
    with connection_factory() as connection:
        connection.execute(
            """INSERT INTO retrieval.code_edges (
                 tenant_id, generation_id, edge_id, source_kind, source_key,
                 relationship, target_kind, target_key, unresolved_target_locator,
                 authority, producer, producer_version
               ) VALUES (%s, %s, %s, 'chunk', %s, 'next', 'chunk', %s, NULL,
                         'structural_exact', 'synthetic-boundary-proof', '1')""",
            (
                "tenant-synthetic",
                base.generation_id,
                excluded_edge_id,
                base_symbol_hits[0].node_key,
                replaced_base_hits[0].node_key,
            ),
        )
    base_expansion = GitHubEffectiveOverlaySearchV1(reader).expand_structural(
        base_symbol_hits[0], selections.selections[0], edge_limit=20, hit_limit=10
    )
    assert base_expansion.edges
    assert base_expansion.hits
    assert all(
        item.path == "src/stable.py" and item.repository_commit_sha == "a" * 40
        for item in base_expansion.hits
    )
    assert excluded_edge_id not in {item.edge_id for item in base_expansion.edges}
    with pytest.raises(PermissionError, match="seed"):
        reader.expand_structural_snapshot(
            CodeNodeReferenceV1(
                node_kind=CodeNodeKindV1.CHUNK,
                node_key="chunk_v1_" + "9" * 64,
            ),
            generation_id=head.generation_id,
            provider_repository_id=501,
            repository_commit_sha="b" * 40,
            include_paths=("src/retry.py",),
            exclude_paths=(),
            limit=5,
        )
    removed_symbol_request = InlineCodeSearchRequestV2(
        needs=(
            InlineCodeSearchNeedV2(
                question="RateLimiter.resume", evidence_ids=(EvidenceId("ev_pr_94"),)
            ),
        )
    )
    assert (
        not GitHubEffectiveOverlaySearchV1(reader)
        .search_exact_symbols(removed_symbol_request, selections, limit_per_need=10)
        .needs[0]
        .hits
    )
    authorities = [_authority(), _authority(repositories=())]
    changing = GitHubPostgresSnapshotReaderV1(service, authority_reader=lambda: authorities.pop(0))
    with pytest.raises(PermissionError, match="changed"):
        changing.search_lexical_snapshot(
            "obsolete_marker",
            generation_id=base.generation_id,
            provider_repository_id=501,
            repository_commit_sha="a" * 40,
            include_paths=(),
            exclude_paths=(),
            limit=5,
        )
    next_root = tmp_path / "next-default"
    _repository(next_root, changed=True)
    current = service.build(next_root, identity=_identity("c" * 40), authority=_authority())
    if detached_base:
        assert reader.search_lexical_snapshot(
            "changed_marker",
            generation_id=head.generation_id,
            provider_repository_id=501,
            repository_commit_sha="b" * 40,
            include_paths=("src/retry.py",),
            exclude_paths=(),
            limit=5,
        )
        assert registry.reconcile(_authority(), open_pulls=()) == 1

    with pytest.raises(PermissionError, match="authorized"):
        reader.search_lexical_snapshot(
            "changed_marker",
            generation_id=head.generation_id,
            provider_repository_id=501,
            repository_commit_sha="b" * 40,
            include_paths=("src/retry.py",),
            exclude_paths=(),
            limit=5,
        )
    with pytest.raises(PermissionError, match="authorized"):
        reader.search_exact_symbol_chunks_snapshot(
            "changed_marker",
            generation_id=head.generation_id,
            provider_repository_id=501,
            repository_commit_sha="b" * 40,
            include_paths=("src/retry.py",),
            exclude_paths=(),
            limit=5,
        )
    with pytest.raises(PermissionError, match="authorized"):
        reader.expand_structural_snapshot(
            CodeNodeReferenceV1(
                node_kind=CodeNodeKindV1.CHUNK,
                node_key=exact_hits[0].node_key,
            ),
            generation_id=head.generation_id,
            provider_repository_id=501,
            repository_commit_sha="b" * 40,
            include_paths=("src/retry.py",),
            exclude_paths=(),
            limit=5,
        )
    assert registry.reconcile(_authority(), open_pulls=()) == int(not detached_base)
    assert registry.active_pull_base_identities(_authority()) == ()
    with pytest.raises(PermissionError, match="authorized"):
        reader.search_lexical_snapshot(
            "changed_marker",
            generation_id=head.generation_id,
            provider_repository_id=501,
            repository_commit_sha="b" * 40,
            include_paths=("src/retry.py",),
            exclude_paths=(),
            limit=5,
        )
    narrowed = GitHubPostgresSnapshotReaderV1(
        service, authority_reader=lambda: _authority(repositories=())
    )
    with pytest.raises(PermissionError, match="authorized"):
        narrowed.search_lexical_snapshot(
            "obsolete_marker",
            generation_id=current.generation_id,
            provider_repository_id=501,
            repository_commit_sha="c" * 40,
            include_paths=(),
            exclude_paths=(),
            limit=5,
        )
    replaced_installation = GitHubPostgresSnapshotReaderV1(
        service, authority_reader=lambda: _authority(generation=4)
    )
    with pytest.raises(PermissionError, match="authorized"):
        replaced_installation.search_lexical_snapshot(
            "checkpoint",
            generation_id=current.generation_id,
            provider_repository_id=501,
            repository_commit_sha="c" * 40,
            include_paths=(),
            exclude_paths=(),
            limit=5,
        )
    with pytest.raises(PermissionError, match="authorized"):
        reader.search_lexical_snapshot(
            "obsolete_marker",
            generation_id="gix_v1_" + "9" * 64,
            provider_repository_id=501,
            repository_commit_sha="a" * 40,
            include_paths=(),
            exclude_paths=(),
            limit=5,
        )
