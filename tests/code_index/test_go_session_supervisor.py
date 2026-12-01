import threading
from collections.abc import Callable

import pytest

from fyralis.code_index.go_definition_navigation import (
    GO_DEFINITION_ANALYZER_POLICY_SHA256_V1,
    GO_DEFINITION_WORKSPACE_TREE_POLICY_SHA256_V1,
    GOPLS_DEFINITION_GRAMMAR_PROFILE_V1,
    GoDefinitionQueryV1,
    GoDefinitionSnapshotAdmissionV1,
    GoDefinitionSnapshotIdentityV1,
    LanguageServerDefinitionLocationV1,
    go_definition_session_cache_key_v1,
)
from fyralis.code_index.go_session_supervisor import (
    GoDefinitionSessionCapacityError,
    GoDefinitionSessionSupervisorV1,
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


def _identity(
    *, repository_id: int = 986979814, commit_sha: str = "5" * 40
) -> CodeIndexGenerationIdentityV1:
    return CodeIndexGenerationIdentityV1(
        tenant_id="tenant-a",
        source_instance_id="github-a",
        installation_generation=3,
        provider_repository_id=repository_id,
        repository_commit_sha=commit_sha,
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


def _snapshot(identity: CodeIndexGenerationIdentityV1) -> GoDefinitionSnapshotIdentityV1:
    return GoDefinitionSnapshotIdentityV1(
        generation_id=derive_code_index_generation_id_v1(identity),
        provider_repository_id=identity.provider_repository_id,
        repository_full_name=f"alpenlabs/repository-{identity.provider_repository_id}",
        repository_commit_sha=identity.repository_commit_sha,
        workspace_tree_policy_sha256=GO_DEFINITION_WORKSPACE_TREE_POLICY_SHA256_V1,
        workspace_tree_sha256="9" * 64,
        custody_receipt_sha256="8" * 64,
        analyzer_policy_sha256=GO_DEFINITION_ANALYZER_POLICY_SHA256_V1,
        position_encoding="utf16_code_unit",
    )


def _authority(*identities: CodeIndexGenerationIdentityV1) -> CodeIndexAuthorityV1:
    return CodeIndexAuthorityV1(
        active=True,
        tenant_id="tenant-a",
        source_instance_id="github-a",
        connector_installation_id="installation-a",
        installation_generation=3,
        allowed_repository_ids=tuple(i.provider_repository_id for i in identities),
    )


def _query(identity: CodeIndexGenerationIdentityV1) -> GoDefinitionQueryV1:
    return GoDefinitionQueryV1(
        generation_id=derive_code_index_generation_id_v1(identity),
        path="test/engine.go",
        line=132,
        character=25,
    )


class _ManagedSession:
    def __init__(
        self,
        cache_key_sha256: str,
        callback: Callable[[], tuple[LanguageServerDefinitionLocationV1, ...]] | None = None,
    ) -> None:
        self.cache_key_sha256 = cache_key_sha256
        self.callback = callback or (lambda: ())
        self.calls = 0
        self.restarts = 0
        self.close_calls = 0

    def definition(
        self, query: GoDefinitionQueryV1, *, timeout_ms: int
    ) -> tuple[LanguageServerDefinitionLocationV1, ...]:
        self.calls += 1
        return self.callback()

    def restart_after_timeout(self, *, expected_cache_key_sha256: str) -> None:
        self.restarts += 1

    def close(self) -> None:
        self.close_calls += 1


def _state(
    *identities: CodeIndexGenerationIdentityV1,
) -> tuple[
    dict[str, CodeIndexAuthorityV1],
    dict[str, GoDefinitionSnapshotAdmissionV1],
]:
    authority = _authority(*identities)
    authorities = {derive_code_index_generation_id_v1(i): authority for i in identities}
    admissions = {
        derive_code_index_generation_id_v1(i): GoDefinitionSnapshotAdmissionV1(
            active=True, snapshot=_snapshot(i)
        )
        for i in identities
    }
    return authorities, admissions


def _supervisor(
    authorities: dict[str, CodeIndexAuthorityV1],
    admissions: dict[str, GoDefinitionSnapshotAdmissionV1],
    sessions: list[_ManagedSession],
    *,
    clock: Callable[[], float] = lambda: 0.0,
    callback: Callable[[], tuple[LanguageServerDefinitionLocationV1, ...]] | None = None,
) -> GoDefinitionSessionSupervisorV1:
    def factory(snapshot: GoDefinitionSnapshotIdentityV1, cache_key: str) -> _ManagedSession:
        assert cache_key == go_definition_session_cache_key_v1(snapshot)
        session = _ManagedSession(cache_key, callback)
        sessions.append(session)
        return session

    return GoDefinitionSessionSupervisorV1(
        authority_reader=lambda identity: authorities[derive_code_index_generation_id_v1(identity)],
        admission_reader=lambda identity: admissions[derive_code_index_generation_id_v1(identity)],
        session_factory=factory,
        monotonic_clock=clock,
    )


def test_exact_snapshot_session_is_reused() -> None:
    identity = _identity()
    authorities, admissions = _state(identity)
    sessions: list[_ManagedSession] = []
    supervisor = _supervisor(authorities, admissions, sessions)

    assert supervisor.navigate(identity=identity, query=_query(identity)) is None
    assert supervisor.navigate(identity=identity, query=_query(identity)) is None

    assert len(sessions) == 1
    assert sessions[0].calls == 2
    assert sessions[0].close_calls == 0


def test_different_snapshot_evicts_idle_resident_session() -> None:
    first = _identity()
    second = _identity(repository_id=987654321, commit_sha="6" * 40)
    authorities, admissions = _state(first, second)
    sessions: list[_ManagedSession] = []
    supervisor = _supervisor(authorities, admissions, sessions)

    supervisor.navigate(identity=first, query=_query(first))
    supervisor.navigate(identity=second, query=_query(second))

    assert len(sessions) == 2
    assert sessions[0].close_calls == 1
    assert sessions[1].close_calls == 0


def test_active_resident_session_causes_fail_fast_capacity_error() -> None:
    first = _identity()
    second = _identity(repository_id=987654321, commit_sha="6" * 40)
    authorities, admissions = _state(first, second)
    sessions: list[_ManagedSession] = []
    entered = threading.Event()
    release = threading.Event()

    def block() -> tuple[LanguageServerDefinitionLocationV1, ...]:
        entered.set()
        assert release.wait(timeout=2)
        return ()

    supervisor = _supervisor(authorities, admissions, sessions, callback=block)
    errors: list[BaseException] = []

    def navigate_first() -> None:
        try:
            supervisor.navigate(identity=first, query=_query(first))
        except BaseException as error:
            errors.append(error)

    thread = threading.Thread(target=navigate_first)
    thread.start()
    assert entered.wait(timeout=2)
    with pytest.raises(GoDefinitionSessionCapacityError, match="resident workspace"):
        supervisor.navigate(identity=second, query=_query(second))
    release.set()
    thread.join(timeout=3)

    assert not thread.is_alive()
    assert errors == []
    assert len(sessions) == 1


def test_reused_session_preserves_one_global_two_query_limit() -> None:
    identity = _identity()
    authorities, admissions = _state(identity)
    sessions: list[_ManagedSession] = []
    two_entered = threading.Event()
    release = threading.Event()
    state_lock = threading.Lock()
    active = 0
    observed = 0

    def block() -> tuple[LanguageServerDefinitionLocationV1, ...]:
        nonlocal active, observed
        with state_lock:
            active += 1
            observed = max(observed, active)
            if active == 2:
                two_entered.set()
        assert release.wait(timeout=2)
        with state_lock:
            active -= 1
        return ()

    supervisor = _supervisor(authorities, admissions, sessions, callback=block)
    errors: list[BaseException] = []

    def navigate() -> None:
        try:
            supervisor.navigate(identity=identity, query=_query(identity))
        except BaseException as error:
            errors.append(error)

    threads = [threading.Thread(target=navigate) for _ in range(3)]
    for thread in threads:
        thread.start()
    assert two_entered.wait(timeout=2)
    release.set()
    for thread in threads:
        thread.join(timeout=3)

    assert all(not thread.is_alive() for thread in threads)
    assert errors == []
    assert observed == 2
    assert len(sessions) == 1


def test_idle_session_is_reaped_at_fixed_deadline() -> None:
    identity = _identity()
    authorities, admissions = _state(identity)
    sessions: list[_ManagedSession] = []
    now = [10.0]
    supervisor = _supervisor(authorities, admissions, sessions, clock=lambda: now[0])
    supervisor.navigate(identity=identity, query=_query(identity))

    now[0] = 309.999
    assert supervisor.reap_idle() == 0
    now[0] = 310.0
    assert supervisor.reap_idle() == 1
    assert sessions[0].close_calls == 1

    supervisor.navigate(identity=identity, query=_query(identity))
    assert len(sessions) == 2


def test_authority_revocation_retires_session_and_blocks_recreation() -> None:
    identity = _identity()
    authorities, admissions = _state(identity)
    sessions: list[_ManagedSession] = []
    supervisor = _supervisor(authorities, admissions, sessions)
    supervisor.navigate(identity=identity, query=_query(identity))
    key = derive_code_index_generation_id_v1(identity)
    authorities[key] = authorities[key].model_copy(update={"active": False})

    assert supervisor.reconcile_authority() == 1
    assert sessions[0].close_calls == 1
    with pytest.raises(PermissionError, match="authority"):
        supervisor.navigate(identity=identity, query=_query(identity))
    assert len(sessions) == 1


def test_admission_change_during_query_hides_answer_and_retires_session() -> None:
    identity = _identity()
    authorities, admissions = _state(identity)
    sessions: list[_ManagedSession] = []
    key = derive_code_index_generation_id_v1(identity)

    def revoke() -> tuple[LanguageServerDefinitionLocationV1, ...]:
        admissions[key] = admissions[key].model_copy(update={"active": False})
        return (LanguageServerDefinitionLocationV1(path="api.go", line=2, character=1),)

    supervisor = _supervisor(authorities, admissions, sessions, callback=revoke)
    with pytest.raises(PermissionError, match="snapshot admission"):
        supervisor.navigate(identity=identity, query=_query(identity))

    assert sessions[0].close_calls == 1


def test_admission_replacement_during_query_hides_answer_and_retires_session() -> None:
    identity = _identity()
    authorities, admissions = _state(identity)
    sessions: list[_ManagedSession] = []
    key = derive_code_index_generation_id_v1(identity)

    def replace() -> tuple[LanguageServerDefinitionLocationV1, ...]:
        replacement = admissions[key].snapshot.model_copy(
            update={"custody_receipt_sha256": "7" * 64}
        )
        admissions[key] = GoDefinitionSnapshotAdmissionV1(active=True, snapshot=replacement)
        return (LanguageServerDefinitionLocationV1(path="api.go", line=2, character=1),)

    supervisor = _supervisor(authorities, admissions, sessions, callback=replace)
    with pytest.raises(PermissionError, match="snapshot admission"):
        supervisor.navigate(identity=identity, query=_query(identity))

    assert sessions[0].close_calls == 1


def test_factory_with_wrong_cache_identity_is_closed_and_not_retained() -> None:
    identity = _identity()
    authorities, admissions = _state(identity)
    sessions: list[_ManagedSession] = []

    def factory(snapshot: GoDefinitionSnapshotIdentityV1, cache_key: str) -> _ManagedSession:
        session = _ManagedSession("7" * 64)
        sessions.append(session)
        return session

    supervisor = GoDefinitionSessionSupervisorV1(
        authority_reader=lambda _: authorities[derive_code_index_generation_id_v1(identity)],
        admission_reader=lambda _: admissions[derive_code_index_generation_id_v1(identity)],
        session_factory=factory,
        monotonic_clock=lambda: 0.0,
    )

    with pytest.raises(ValueError, match="cache identity"):
        supervisor.navigate(identity=identity, query=_query(identity))
    assert sessions[0].close_calls == 1
    assert supervisor.resident_session_count == 0


def test_close_is_idempotent_and_blocks_new_work() -> None:
    identity = _identity()
    authorities, admissions = _state(identity)
    sessions: list[_ManagedSession] = []
    supervisor = _supervisor(authorities, admissions, sessions)
    supervisor.navigate(identity=identity, query=_query(identity))

    supervisor.close()
    supervisor.close()

    assert sessions[0].close_calls == 1
    assert supervisor.resident_session_count == 0
    with pytest.raises(RuntimeError, match="closed"):
        supervisor.navigate(identity=identity, query=_query(identity))


def test_close_during_query_hides_answer_and_closes_after_lease() -> None:
    identity = _identity()
    authorities, admissions = _state(identity)
    sessions: list[_ManagedSession] = []
    entered = threading.Event()
    release = threading.Event()

    def block() -> tuple[LanguageServerDefinitionLocationV1, ...]:
        entered.set()
        assert release.wait(timeout=2)
        return (LanguageServerDefinitionLocationV1(path="api.go", line=2, character=1),)

    supervisor = _supervisor(authorities, admissions, sessions, callback=block)
    errors: list[BaseException] = []

    def navigate() -> None:
        try:
            supervisor.navigate(identity=identity, query=_query(identity))
        except BaseException as error:
            errors.append(error)

    thread = threading.Thread(target=navigate)
    thread.start()
    assert entered.wait(timeout=2)
    supervisor.close()
    assert sessions[0].close_calls == 0
    release.set()
    thread.join(timeout=3)

    assert not thread.is_alive()
    assert len(errors) == 1
    assert isinstance(errors[0], RuntimeError)
    assert str(errors[0]) == "Go definition session supervisor is closed"
    assert sessions[0].close_calls == 1
    assert supervisor.resident_session_count == 0
