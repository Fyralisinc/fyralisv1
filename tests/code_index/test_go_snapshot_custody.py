import hashlib
import json
import os
from functools import partial
from pathlib import Path

import pytest

import fyralis.code_index.go_snapshot_custody as custody_module
from fyralis.code_index.go_definition_navigation import (
    GO_DEFINITION_WORKSPACE_TREE_POLICY_SHA256_V1,
    GOPLS_DEFINITION_GRAMMAR_PROFILE_V1,
    canonical_go_definition_snapshot_bytes_v1,
    derive_go_definition_snapshot_id_v1,
)
from fyralis.code_index.go_snapshot_custody import (
    GoRepositoryCustodyReceiptV1,
    GoSnapshotCustodyError,
    canonical_go_repository_custody_receipt_bytes_v1,
)
from fyralis.code_index.go_snapshot_custody import (
    materialize_go_definition_snapshot_v1 as _materialize_go_definition_snapshot_v1,
)
from fyralis.code_index.gopls_process import workspace_tree_sha256_v1
from fyralis.code_index.manifests import DEPENDENCY_RESOLVER_DISABLED_DIGEST_V1
from fyralis.code_index.selection import MULTI_LANGUAGE_CODE_FILE_SELECTION_POLICY_DIGEST_V1
from fyralis.code_index.tree_sitter import (
    MULTI_LANGUAGE_CHUNKING_POLICY_DIGEST_V1,
    MULTI_LANGUAGE_GRAMMAR_BUNDLE_DIGEST_V1,
)
from fyralis.code_index.types import (
    CodeIndexAuthorityV1,
    CodeIndexGenerationIdentityV1,
    derive_code_index_generation_id_v1,
)

CUSTODY_FIXTURE = Path(__file__).parent / "fixtures" / "go_snapshot_custody_v1" / "receipt.json"


def _identity() -> CodeIndexGenerationIdentityV1:
    return CodeIndexGenerationIdentityV1(
        tenant_id="tenant-a",
        source_instance_id="github-a",
        installation_generation=3,
        provider_repository_id=202,
        repository_commit_sha="2" * 40,
        branch_role="default",
        file_selection_policy_digest=MULTI_LANGUAGE_CODE_FILE_SELECTION_POLICY_DIGEST_V1,
        tree_sitter_grammar_bundle_digest=MULTI_LANGUAGE_GRAMMAR_BUNDLE_DIGEST_V1,
        tree_sitter_grammars=GOPLS_DEFINITION_GRAMMAR_PROFILE_V1,
        chunking_policy_digest=MULTI_LANGUAGE_CHUNKING_POLICY_DIGEST_V1,
        scip_indexer_matrix_digest=None,
        dependency_resolver_policy_digest=DEPENDENCY_RESOLVER_DISABLED_DIGEST_V1,
        embedding_model_digest=None,
        embedding_dimensions=None,
        graph_schema_version=1,
    )


def _authority(*, active: bool = True, generation: int = 3) -> CodeIndexAuthorityV1:
    return CodeIndexAuthorityV1(
        active=active,
        tenant_id="tenant-a",
        source_instance_id="github-a",
        connector_installation_id="installation-a",
        installation_generation=generation,
        allowed_repository_ids=(202,),
    )


materialize_go_definition_snapshot_v1 = partial(
    _materialize_go_definition_snapshot_v1,
    authority_reader=_authority,
)


def _source(root: Path) -> Path:
    source = root / "source"
    (source / "cmd").mkdir(parents=True)
    (source / "go.mod").write_text("module example/service\n", encoding="utf-8")
    (source / "cmd" / "main.go").write_text("package main\nfunc main() {}\n", encoding="utf-8")
    return source


def _receipt(
    identity: CodeIndexGenerationIdentityV1,
    source: Path,
    upstream: bytes,
) -> GoRepositoryCustodyReceiptV1:
    return GoRepositoryCustodyReceiptV1(
        generation_id=derive_code_index_generation_id_v1(identity),
        provider_repository_id=identity.provider_repository_id,
        repository_full_name="example/service",
        repository_commit_sha=identity.repository_commit_sha,
        workspace_tree_policy_sha256=GO_DEFINITION_WORKSPACE_TREE_POLICY_SHA256_V1,
        workspace_tree_sha256=workspace_tree_sha256_v1(source),
        upstream_custody_receipt_sha256=hashlib.sha256(upstream).hexdigest(),
    )


def _private_store(root: Path) -> Path:
    store = root / "store"
    store.mkdir(mode=0o700)
    return store


def test_custody_receipt_fixture_is_canonical_closed_and_content_free() -> None:
    payload = json.loads(CUSTODY_FIXTURE.read_bytes())
    receipt = GoRepositoryCustodyReceiptV1.model_validate(payload)

    assert canonical_go_repository_custody_receipt_bytes_v1(receipt) == (
        CUSTODY_FIXTURE.read_bytes().rstrip(b"\n")
    )
    assert hashlib.sha256(CUSTODY_FIXTURE.read_bytes().rstrip(b"\n")).hexdigest() == (
        "39fc7af6f3366473d7f2bc7bb40ab67b58ce03e50681baf47365139716428d08"
    )
    assert "source" not in receipt.model_dump_json()
    with pytest.raises(ValueError):
        GoRepositoryCustodyReceiptV1.model_validate(payload | {"unknown": True})


def test_verified_custody_materializes_atomically_and_replays_idempotently(
    tmp_path: Path,
) -> None:
    identity = _identity()
    source = _source(tmp_path)
    upstream = b'{"provider":"sanitized","receipt":"one"}'
    receipt = _receipt(identity, source, upstream)
    store = _private_store(tmp_path)

    first = materialize_go_definition_snapshot_v1(
        identity=identity,
        custody_receipt=receipt,
        upstream_custody_receipt=upstream,
        source_workspace=source,
        artifact_store=store,
    )
    replay = materialize_go_definition_snapshot_v1(
        identity=identity,
        custody_receipt=receipt,
        upstream_custody_receipt=upstream,
        source_workspace=source,
        artifact_store=store,
    )

    assert first == replay
    assert first.admission.active
    assert first.snapshot_id == derive_go_definition_snapshot_id_v1(first.admission.snapshot)
    assert first.workspace_path == store / first.snapshot_id / "workspace"
    assert (first.workspace_path / "cmd" / "main.go").read_bytes() == (
        source / "cmd" / "main.go"
    ).read_bytes()
    assert (store / first.snapshot_id / "custody-receipt.json").read_bytes() == (
        canonical_go_repository_custody_receipt_bytes_v1(receipt)
    )
    assert (store / first.snapshot_id / "snapshot.json").read_bytes() == (
        canonical_go_definition_snapshot_bytes_v1(first.admission.snapshot)
    )
    assert oct(os.stat(first.workspace_path).st_mode & 0o777) == "0o500"
    assert oct(os.stat(first.workspace_path / "go.mod").st_mode & 0o777) == "0o400"
    assert tuple(path.name for path in store.iterdir()) == (first.snapshot_id,)


@pytest.mark.parametrize(
    "change",
    (
        {"generation_id": "gix_v1_" + "8" * 64},
        {"provider_repository_id": 203},
        {"repository_commit_sha": "8" * 40},
    ),
)
def test_identity_mismatch_is_rejected_without_publishing(
    tmp_path: Path, change: dict[str, object]
) -> None:
    identity = _identity()
    source = _source(tmp_path)
    upstream = b"sanitized upstream receipt"
    receipt = _receipt(identity, source, upstream).model_copy(update=change)
    store = _private_store(tmp_path)

    with pytest.raises(GoSnapshotCustodyError, match="generation identity"):
        materialize_go_definition_snapshot_v1(
            identity=identity,
            custody_receipt=receipt,
            upstream_custody_receipt=upstream,
            source_workspace=source,
            artifact_store=store,
        )

    assert tuple(store.iterdir()) == ()


@pytest.mark.parametrize(
    "authority",
    (
        _authority(active=False),
        _authority(generation=4),
        _authority().model_copy(update={"tenant_id": "tenant-b"}),
        _authority().model_copy(update={"allowed_repository_ids": ()}),
    ),
)
def test_current_source_authority_is_required_before_materialization(
    tmp_path: Path, authority: CodeIndexAuthorityV1
) -> None:
    identity = _identity()
    source = _source(tmp_path)
    upstream = b"sanitized upstream receipt"
    receipt = _receipt(identity, source, upstream)
    store = _private_store(tmp_path)

    with pytest.raises(PermissionError, match="authority"):
        _materialize_go_definition_snapshot_v1(
            identity=identity,
            authority_reader=lambda: authority,
            custody_receipt=receipt,
            upstream_custody_receipt=upstream,
            source_workspace=source,
            artifact_store=store,
        )

    assert tuple(store.iterdir()) == ()


def test_upstream_or_workspace_substitution_fails_closed(tmp_path: Path) -> None:
    identity = _identity()
    source = _source(tmp_path)
    upstream = b"sanitized upstream receipt"
    receipt = _receipt(identity, source, upstream)
    store = _private_store(tmp_path)

    with pytest.raises(GoSnapshotCustodyError, match="upstream custody receipt"):
        materialize_go_definition_snapshot_v1(
            identity=identity,
            custody_receipt=receipt,
            upstream_custody_receipt=b"different receipt",
            source_workspace=source,
            artifact_store=store,
        )

    (source / "go.mod").write_text("module attacker/replacement\n", encoding="utf-8")
    with pytest.raises(GoSnapshotCustodyError, match="workspace digest"):
        materialize_go_definition_snapshot_v1(
            identity=identity,
            custody_receipt=receipt,
            upstream_custody_receipt=upstream,
            source_workspace=source,
            artifact_store=store,
        )

    assert tuple(store.iterdir()) == ()


def test_links_and_non_private_artifact_store_are_rejected(tmp_path: Path) -> None:
    identity = _identity()
    source = _source(tmp_path)
    upstream = b"sanitized upstream receipt"
    receipt = _receipt(identity, source, upstream)
    public_store = tmp_path / "public-store"
    public_store.mkdir(mode=0o755)

    with pytest.raises(GoSnapshotCustodyError, match="mode 0700"):
        materialize_go_definition_snapshot_v1(
            identity=identity,
            custody_receipt=receipt,
            upstream_custody_receipt=upstream,
            source_workspace=source,
            artifact_store=public_store,
        )

    private_store = _private_store(tmp_path)
    (source / "escape").symlink_to(tmp_path / "outside")
    with pytest.raises((GoSnapshotCustodyError, ValueError), match="symbolic link"):
        materialize_go_definition_snapshot_v1(
            identity=identity,
            custody_receipt=receipt,
            upstream_custody_receipt=upstream,
            source_workspace=source,
            artifact_store=private_store,
        )

    assert tuple(private_store.iterdir()) == ()


def test_tampered_existing_artifact_is_never_reused(tmp_path: Path) -> None:
    identity = _identity()
    source = _source(tmp_path)
    upstream = b"sanitized upstream receipt"
    receipt = _receipt(identity, source, upstream)
    store = _private_store(tmp_path)
    materialized = materialize_go_definition_snapshot_v1(
        identity=identity,
        custody_receipt=receipt,
        upstream_custody_receipt=upstream,
        source_workspace=source,
        artifact_store=store,
    )
    artifact = store / materialized.snapshot_id
    artifact.chmod(0o700)
    (artifact / "snapshot.json").chmod(0o600)
    (artifact / "snapshot.json").write_text("{}", encoding="utf-8")

    with pytest.raises(GoSnapshotCustodyError, match="existing snapshot artifact"):
        materialize_go_definition_snapshot_v1(
            identity=identity,
            custody_receipt=receipt,
            upstream_custody_receipt=upstream,
            source_workspace=source,
            artifact_store=store,
        )


def test_source_change_during_copy_leaves_no_published_or_temporary_artifact(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    identity = _identity()
    source = _source(tmp_path)
    upstream = b"sanitized upstream receipt"
    receipt = _receipt(identity, source, upstream)
    store = _private_store(tmp_path)
    original_digest = custody_module.workspace_tree_sha256_v1
    calls = 0

    def digest_after_change(path: Path) -> str:
        nonlocal calls
        calls += 1
        if calls == 2:
            (source / "go.mod").write_text("module changed/during-copy\n", encoding="utf-8")
        return original_digest(path)

    monkeypatch.setattr(custody_module, "workspace_tree_sha256_v1", digest_after_change)

    with pytest.raises(GoSnapshotCustodyError, match="changed during materialization"):
        materialize_go_definition_snapshot_v1(
            identity=identity,
            custody_receipt=receipt,
            upstream_custody_receipt=upstream,
            source_workspace=source,
            artifact_store=store,
        )

    assert tuple(store.iterdir()) == ()


def test_authority_revocation_during_copy_leaves_no_artifact(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    identity = _identity()
    source = _source(tmp_path)
    upstream = b"sanitized upstream receipt"
    receipt = _receipt(identity, source, upstream)
    store = _private_store(tmp_path)
    current = [_authority()]
    original_digest = custody_module.workspace_tree_sha256_v1
    calls = 0

    def digest_then_revoke(path: Path) -> str:
        nonlocal calls
        calls += 1
        result = original_digest(path)
        if calls == 2:
            current[0] = _authority(active=False)
        return result

    monkeypatch.setattr(custody_module, "workspace_tree_sha256_v1", digest_then_revoke)

    with pytest.raises(PermissionError, match="authority"):
        _materialize_go_definition_snapshot_v1(
            identity=identity,
            authority_reader=lambda: current[0],
            custody_receipt=receipt,
            upstream_custody_receipt=upstream,
            source_workspace=source,
            artifact_store=store,
        )

    assert tuple(store.iterdir()) == ()
