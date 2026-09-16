import threading
from collections.abc import Callable

import pytest

from fyralis.code_index.go_definition_navigation import (
    GO_DEFINITION_ANALYZER_POLICY_SHA256_V1,
    GO_DEFINITION_WORKSPACE_TREE_POLICY_SHA256_V1,
    GOPLS_DEFINITION_GRAMMAR_PROFILE_V1,
    GoDefinitionLocationV1,
    GoDefinitionNavigationServiceV1,
    GoDefinitionQueryV1,
    GoDefinitionSnapshotAdmissionV1,
    GoDefinitionSnapshotIdentityV1,
    LanguageServerDefinitionLocationV1,
)
from fyralis.code_index.manifests import DEPENDENCY_RESOLVER_DISABLED_DIGEST_V1
from fyralis.code_index.selection import MULTI_LANGUAGE_CODE_FILE_SELECTION_POLICY_DIGEST_V1
from fyralis.code_index.tree_sitter import (
    GO_GRAMMAR_ID_V1,
    MULTI_LANGUAGE_CHUNKING_POLICY_DIGEST_V1,
    MULTI_LANGUAGE_GRAMMAR_BUNDLE_DIGEST_V1,
)
from fyralis.code_index.types import (
    CodeIndexAuthorityV1,
    CodeIndexGenerationIdentityV1,
    derive_code_index_generation_id_v1,
)


def _identity() -> CodeIndexGenerationIdentityV1:
    return CodeIndexGenerationIdentityV1(
        tenant_id="tenant-a",
        source_instance_id="github-a",
        installation_generation=3,
        provider_repository_id=986979814,
        repository_commit_sha="56ce84b08e0e53c3e6324fc51bf5220c7c1f224e",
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
        allowed_repository_ids=(986979814,),
    )


def _query(identity: CodeIndexGenerationIdentityV1) -> GoDefinitionQueryV1:
    return GoDefinitionQueryV1(
        generation_id=derive_code_index_generation_id_v1(identity),
        path="test/engine.go",
        line=132,
        character=25,
        position_encoding="utf16_code_unit",
    )


def _snapshot(identity: CodeIndexGenerationIdentityV1) -> GoDefinitionSnapshotIdentityV1:
    return GoDefinitionSnapshotIdentityV1(
        generation_id=derive_code_index_generation_id_v1(identity),
        provider_repository_id=identity.provider_repository_id,
        repository_full_name="alpenlabs/gnark",
        repository_commit_sha=identity.repository_commit_sha,
        workspace_tree_policy_sha256=GO_DEFINITION_WORKSPACE_TREE_POLICY_SHA256_V1,
        workspace_tree_sha256="9" * 64,
        custody_receipt_sha256="8" * 64,
        analyzer_policy_sha256=GO_DEFINITION_ANALYZER_POLICY_SHA256_V1,
        position_encoding="utf16_code_unit",
    )


class _Session:
    def __init__(
        self,
        cache_key_sha256: str,
        callback: Callable[[], tuple[LanguageServerDefinitionLocationV1, ...]],
    ) -> None:
        self.cache_key_sha256 = cache_key_sha256
        self._callback = callback
        self.calls = 0
        self.restarts = 0

    def definition(
        self, query: GoDefinitionQueryV1, *, timeout_ms: int
    ) -> tuple[LanguageServerDefinitionLocationV1, ...]:
        assert timeout_ms == 2_000
        self.calls += 1
        return self._callback()

    def restart_after_timeout(self, *, expected_cache_key_sha256: str) -> None:
        assert expected_cache_key_sha256 == self.cache_key_sha256
        self.restarts += 1


def _service(
    session: _Session,
    authority_reader: Callable[[], CodeIndexAuthorityV1],
    identity: CodeIndexGenerationIdentityV1 | None = None,
) -> GoDefinitionNavigationServiceV1:
    identity = identity or _identity()
    admission = GoDefinitionSnapshotAdmissionV1(active=True, snapshot=_snapshot(identity))
    return GoDefinitionNavigationServiceV1(
        session=session,
        authority_reader=authority_reader,
        admission_reader=lambda: admission,
    )


def test_exact_definition_is_access_checked_and_returns_no_source_body() -> None:
    identity = _identity()
    authority = _authority()
    expected = LanguageServerDefinitionLocationV1(path="frontend/api.go", line=13, character=6)
    session = _Session("", lambda: (expected,))
    service = _service(session, lambda: authority)
    session.cache_key_sha256 = service.expected_cache_key(identity)

    result = service.navigate(identity=identity, query=_query(identity))

    assert result == GoDefinitionLocationV1(
        generation_id=derive_code_index_generation_id_v1(identity),
        provider_repository_id=986979814,
        repository_commit_sha="56ce84b08e0e53c3e6324fc51bf5220c7c1f224e",
        path="frontend/api.go",
        line=13,
        character=6,
        position_encoding="utf16_code_unit",
        authority="language_server_exact_definition",
    )
    assert "text" not in result.model_dump()


@pytest.mark.parametrize(
    "authority",
    [
        _authority(active=False),
        _authority(generation=4),
        _authority().model_copy(update={"allowed_repository_ids": ()}),
        _authority().model_copy(update={"tenant_id": "tenant-b"}),
    ],
)
def test_access_is_rejected_before_language_server_query(authority: CodeIndexAuthorityV1) -> None:
    identity = _identity()
    session = _Session("", lambda: ())
    service = _service(session, lambda: authority)
    session.cache_key_sha256 = service.expected_cache_key(identity)

    with pytest.raises(PermissionError, match="authority"):
        service.navigate(identity=identity, query=_query(identity))

    assert session.calls == 0


def test_access_is_rechecked_after_query_and_revocation_hides_the_answer() -> None:
    identity = _identity()
    current = [_authority()]

    def answer() -> tuple[LanguageServerDefinitionLocationV1, ...]:
        current[0] = _authority(active=False)
        return (LanguageServerDefinitionLocationV1(path="frontend/api.go", line=13, character=6),)

    session = _Session("", answer)
    service = _service(session, lambda: current[0])
    session.cache_key_sha256 = service.expected_cache_key(identity)

    with pytest.raises(PermissionError, match="authority"):
        service.navigate(identity=identity, query=_query(identity))


def test_installation_generation_change_during_query_hides_the_answer() -> None:
    identity = _identity()
    current = [_authority()]

    def answer() -> tuple[LanguageServerDefinitionLocationV1, ...]:
        current[0] = _authority(generation=4)
        return (LanguageServerDefinitionLocationV1(path="frontend/api.go", line=13, character=6),)

    session = _Session("", answer)
    service = _service(session, lambda: current[0])
    session.cache_key_sha256 = service.expected_cache_key(identity)

    with pytest.raises(PermissionError, match="authority"):
        service.navigate(identity=identity, query=_query(identity))


def test_one_timeout_restarts_exact_session_and_retries_once() -> None:
    identity = _identity()
    answers: list[BaseException | tuple[LanguageServerDefinitionLocationV1, ...]] = [
        TimeoutError(),
        (),
    ]

    def answer() -> tuple[LanguageServerDefinitionLocationV1, ...]:
        value = answers.pop(0)
        if isinstance(value, BaseException):
            raise value
        return value

    session = _Session("", answer)
    service = _service(session, _authority)
    session.cache_key_sha256 = service.expected_cache_key(identity)

    assert service.navigate(identity=identity, query=_query(identity)) is None
    assert session.calls == 2
    assert session.restarts == 1


def test_restart_with_changed_cache_identity_fails_before_retry() -> None:
    identity = _identity()

    class _ChangedSession(_Session):
        def restart_after_timeout(self, *, expected_cache_key_sha256: str) -> None:
            super().restart_after_timeout(expected_cache_key_sha256=expected_cache_key_sha256)
            self.cache_key_sha256 = "7" * 64

    def time_out() -> tuple[LanguageServerDefinitionLocationV1, ...]:
        raise TimeoutError

    session = _ChangedSession("", time_out)
    service = _service(session, _authority)
    session.cache_key_sha256 = service.expected_cache_key(identity)

    with pytest.raises(ValueError, match="cache identity"):
        service.navigate(identity=identity, query=_query(identity))

    assert session.calls == 1
    assert session.restarts == 1


def test_wrong_session_identity_and_ambiguous_answers_fail_closed() -> None:
    identity = _identity()
    location = LanguageServerDefinitionLocationV1(path="frontend/api.go", line=13, character=6)
    session = _Session("8" * 64, lambda: (location,))
    service = _service(session, _authority)
    with pytest.raises(ValueError, match="cache identity"):
        service.navigate(identity=identity, query=_query(identity))
    assert session.calls == 0

    session.cache_key_sha256 = service.expected_cache_key(identity)
    session._callback = lambda: (location, location)
    with pytest.raises(ValueError, match="ambiguous"):
        service.navigate(identity=identity, query=_query(identity))


def test_query_contract_rejects_traversal_and_wrong_generation() -> None:
    identity = _identity()
    with pytest.raises(ValueError, match="normalized repository-relative"):
        GoDefinitionQueryV1.model_validate(
            {**_query(identity).model_dump(), "path": "../secret.go"}
        )
    session = _Session("", lambda: ())
    service = _service(session, _authority)
    session.cache_key_sha256 = service.expected_cache_key(identity)
    wrong = _query(identity).model_copy(update={"generation_id": "gix_v1_" + "9" * 64})
    with pytest.raises(ValueError, match="generation"):
        service.navigate(identity=identity, query=wrong)


def test_generation_outside_exact_qualified_profile_is_rejected() -> None:
    identity = _identity().model_copy(update={"tree_sitter_grammars": (GO_GRAMMAR_ID_V1,)})
    session = _Session("", lambda: ())
    service = _service(session, _authority)

    with pytest.raises(ValueError, match="qualified Go definition matrix"):
        service.expected_cache_key(identity)


def test_session_cache_identity_is_tenant_source_and_generation_bound() -> None:
    identity = _identity()
    baseline_service = _service(_Session("", lambda: ()), _authority, identity)
    baseline = baseline_service.expected_cache_key(identity)

    for change in (
        {"tenant_id": "tenant-b"},
        {"source_instance_id": "github-b"},
        {"installation_generation": 4},
    ):
        changed = identity.model_copy(update=change)
        changed_service = _service(_Session("", lambda: ()), _authority, changed)
        assert changed_service.expected_cache_key(changed) != baseline


def test_service_never_exceeds_two_in_flight_queries() -> None:
    identity = _identity()
    started_two = threading.Event()
    release = threading.Event()
    state_lock = threading.Lock()
    active = 0
    observed = 0

    def answer() -> tuple[LanguageServerDefinitionLocationV1, ...]:
        nonlocal active, observed
        with state_lock:
            active += 1
            observed = max(observed, active)
            if active == 2:
                started_two.set()
        release.wait(timeout=2)
        with state_lock:
            active -= 1
        return ()

    session = _Session("", answer)
    service = _service(session, _authority)
    session.cache_key_sha256 = service.expected_cache_key(identity)
    errors = []

    def navigate() -> None:
        try:
            service.navigate(identity=identity, query=_query(identity))
        except BaseException as error:
            errors.append(error)

    threads = [threading.Thread(target=navigate) for _ in range(3)]
    for thread in threads:
        thread.start()
    assert started_two.wait(timeout=2)
    release.set()
    for thread in threads:
        thread.join(timeout=3)

    assert all(not thread.is_alive() for thread in threads)
    assert errors == []
    assert observed == 2
