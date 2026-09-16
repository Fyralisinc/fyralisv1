import json
from collections.abc import Callable
from pathlib import Path

import pytest

from fyralis.code_index.go_definition_navigation import (
    GO_DEFINITION_ANALYZER_POLICY_SHA256_V1,
    GO_DEFINITION_WORKSPACE_TREE_POLICY_SHA256_V1,
    GOPLS_DEFINITION_GRAMMAR_PROFILE_V1,
    GoDefinitionNavigationServiceV1,
    GoDefinitionQueryV1,
    GoDefinitionSnapshotAdmissionV1,
    GoDefinitionSnapshotIdentityV1,
    LanguageServerDefinitionLocationV1,
    canonical_go_definition_snapshot_bytes_v1,
    derive_go_definition_snapshot_id_v1,
    go_definition_session_cache_key_v1,
)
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

SNAPSHOT_FIXTURE = Path(__file__).parent / "fixtures" / "go_snapshot_v1" / "snapshot.json"


def _identity(*, repository_id: int = 202, commit: str = "2" * 40) -> CodeIndexGenerationIdentityV1:
    return CodeIndexGenerationIdentityV1(
        tenant_id="tenant-a",
        source_instance_id="github-a",
        installation_generation=3,
        provider_repository_id=repository_id,
        repository_commit_sha=commit,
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


def _snapshot(
    identity: CodeIndexGenerationIdentityV1,
    *,
    full_name: str = "example/service",
    workspace_digest: str = "3" * 64,
    custody_digest: str = "4" * 64,
) -> GoDefinitionSnapshotIdentityV1:
    return GoDefinitionSnapshotIdentityV1(
        generation_id=derive_code_index_generation_id_v1(identity),
        provider_repository_id=identity.provider_repository_id,
        repository_full_name=full_name,
        repository_commit_sha=identity.repository_commit_sha,
        workspace_tree_policy_sha256=GO_DEFINITION_WORKSPACE_TREE_POLICY_SHA256_V1,
        workspace_tree_sha256=workspace_digest,
        custody_receipt_sha256=custody_digest,
        analyzer_policy_sha256=GO_DEFINITION_ANALYZER_POLICY_SHA256_V1,
        position_encoding="utf16_code_unit",
    )


def _authority(repository_id: int = 202) -> CodeIndexAuthorityV1:
    return CodeIndexAuthorityV1(
        active=True,
        tenant_id="tenant-a",
        source_instance_id="github-a",
        connector_installation_id="installation-a",
        installation_generation=3,
        allowed_repository_ids=(repository_id,),
    )


class _Session:
    def __init__(
        self,
        cache_key_sha256: str,
        callback: Callable[[], tuple[LanguageServerDefinitionLocationV1, ...]],
    ) -> None:
        self.cache_key_sha256 = cache_key_sha256
        self.callback = callback
        self.calls = 0

    def definition(
        self, query: GoDefinitionQueryV1, *, timeout_ms: int
    ) -> tuple[LanguageServerDefinitionLocationV1, ...]:
        self.calls += 1
        return self.callback()

    def restart_after_timeout(self, *, expected_cache_key_sha256: str) -> None:
        raise AssertionError("restart was not expected")


def test_snapshot_identity_is_canonical_and_every_trust_input_changes_ids() -> None:
    identity = _identity()
    snapshot = _snapshot(identity)
    baseline_id = derive_go_definition_snapshot_id_v1(snapshot)
    baseline_cache = go_definition_session_cache_key_v1(snapshot)

    assert baseline_id.startswith("gds_v1_")
    for field, value in (
        ("provider_repository_id", 203),
        ("repository_full_name", "example/other"),
        ("repository_commit_sha", "5" * 40),
        ("workspace_tree_sha256", "5" * 64),
        ("custody_receipt_sha256", "6" * 64),
        ("generation_id", "gix_v1_" + "7" * 64),
    ):
        changed = snapshot.model_copy(update={field: value})
        assert derive_go_definition_snapshot_id_v1(changed) != baseline_id
        assert go_definition_session_cache_key_v1(changed) != baseline_cache


def test_immutable_snapshot_fixture_locks_canonical_identity_and_closed_schema() -> None:
    payload = json.loads(SNAPSHOT_FIXTURE.read_bytes())
    snapshot = GoDefinitionSnapshotIdentityV1.model_validate(payload)

    assert canonical_go_definition_snapshot_bytes_v1(
        snapshot
    ) == SNAPSHOT_FIXTURE.read_bytes().rstrip(b"\n")
    assert (
        derive_go_definition_snapshot_id_v1(snapshot)
        == "gds_v1_bd2af89d919213891ffcdd29124ebe2ef9589b6b1a569be421781cd7423b718d"
    )
    assert (
        go_definition_session_cache_key_v1(snapshot)
        == "384fcb265fcaa2c263eb89b54dc695aa039d8cb7ba44956af525749dbb81ff9e"
    )
    with pytest.raises(ValueError):
        GoDefinitionSnapshotIdentityV1.model_validate(payload | {"unknown": True})


def test_snapshot_contract_rejects_noncanonical_repository_and_wrong_policies() -> None:
    identity = _identity()
    for field, value in (
        ("repository_full_name", "../escape"),
        ("workspace_tree_policy_sha256", "8" * 64),
        ("analyzer_policy_sha256", "9" * 64),
        ("position_encoding", "utf-8"),
    ):
        payload = _snapshot(identity).model_dump(mode="python") | {field: value}
        with pytest.raises(ValueError):
            GoDefinitionSnapshotIdentityV1.model_validate(payload)


def test_service_accepts_a_go_snapshot_without_repository_hardcoding() -> None:
    identity = _identity()
    admission = GoDefinitionSnapshotAdmissionV1(active=True, snapshot=_snapshot(identity))
    location = LanguageServerDefinitionLocationV1(path="internal/server.go", line=7, character=3)
    session = _Session(go_definition_session_cache_key_v1(admission.snapshot), lambda: (location,))
    service = GoDefinitionNavigationServiceV1(
        session=session,
        authority_reader=_authority,
        admission_reader=lambda: admission,
    )

    result = service.navigate(
        identity=identity,
        query=GoDefinitionQueryV1(
            generation_id=derive_code_index_generation_id_v1(identity),
            path="cmd/main.go",
            line=9,
            character=4,
        ),
    )

    assert result is not None
    assert result.provider_repository_id == 202
    assert result.repository_commit_sha == "2" * 40
    assert result.path == "internal/server.go"


@pytest.mark.parametrize(
    "change",
    (
        {"active": False},
        {"snapshot": _snapshot(_identity(repository_id=203))},
        {
            "snapshot": _snapshot(
                _identity(commit="8" * 40),
                workspace_digest="8" * 64,
            )
        },
    ),
)
def test_mismatched_or_inactive_snapshot_is_rejected_before_query(
    change: dict[str, object],
) -> None:
    identity = _identity()
    admission = GoDefinitionSnapshotAdmissionV1(
        active=True, snapshot=_snapshot(identity)
    ).model_copy(update=change)
    session = _Session(go_definition_session_cache_key_v1(_snapshot(identity)), lambda: ())
    service = GoDefinitionNavigationServiceV1(
        session=session,
        authority_reader=_authority,
        admission_reader=lambda: admission,
    )

    with pytest.raises(PermissionError, match="snapshot admission"):
        service.navigate(
            identity=identity,
            query=GoDefinitionQueryV1(
                generation_id=derive_code_index_generation_id_v1(identity),
                path="cmd/main.go",
                line=9,
                character=4,
            ),
        )

    assert session.calls == 0


def test_snapshot_admission_is_rechecked_after_query() -> None:
    identity = _identity()
    current = [GoDefinitionSnapshotAdmissionV1(active=True, snapshot=_snapshot(identity))]

    def answer() -> tuple[LanguageServerDefinitionLocationV1, ...]:
        current[0] = current[0].model_copy(update={"active": False})
        return (LanguageServerDefinitionLocationV1(path="internal/server.go", line=7, character=3),)

    session = _Session(go_definition_session_cache_key_v1(current[0].snapshot), answer)
    service = GoDefinitionNavigationServiceV1(
        session=session,
        authority_reader=_authority,
        admission_reader=lambda: current[0],
    )

    with pytest.raises(PermissionError, match="snapshot admission"):
        service.navigate(
            identity=identity,
            query=GoDefinitionQueryV1(
                generation_id=derive_code_index_generation_id_v1(identity),
                path="cmd/main.go",
                line=9,
                character=4,
            ),
        )
