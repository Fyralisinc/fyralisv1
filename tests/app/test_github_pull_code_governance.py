from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from psycopg import errors

from fyralis.app.github_pull_code_admission import (
    GitHubPullCodeAdmissionActionV1,
    GitHubPullCodeAdmissionConflict,
    GitHubPullCodeAdmissionPermissionV1,
    GitHubPullCodeAdmissionReasonV1,
    GitHubPullCodeDecisionAuthorityV1,
    PostgresGovernedGitHubPullCodeAdmissionStoreV1,
    derive_github_pull_code_admission_command_v1,
)
from fyralis.foundation import PrincipalId
from tests.app.test_github_pull_code_postgres_admission import _identity


def _authority(
    *,
    active: bool = True,
    tenant_id: str = "tenant-synthetic",
    principal_id: str = "operator-synthetic",
    authority_generation: int = 7,
    installation_generation: int = 7,
    repository_ids: tuple[int, ...] = (501,),
    permissions: tuple[GitHubPullCodeAdmissionPermissionV1, ...] = (
        GitHubPullCodeAdmissionPermissionV1.ADMIT,
        GitHubPullCodeAdmissionPermissionV1.REVOKE,
    ),
) -> GitHubPullCodeDecisionAuthorityV1:
    return GitHubPullCodeDecisionAuthorityV1(
        active=active,
        tenant_id=tenant_id,
        source_instance_id="github:synthetic",
        connector_installation_id="installation-synthetic",
        installation_generation=installation_generation,
        principal_id=PrincipalId(principal_id),
        authority_generation=authority_generation,
        allowed_repository_ids=repository_ids,
        permissions=permissions,
    )


def _command(identity, authority, *, action, expected_generation, reason):  # type: ignore[no-untyped-def]
    return derive_github_pull_code_admission_command_v1(
        identity,
        authority=authority,
        action=action,
        expected_decision_generation=expected_generation,
        reason=reason,
    )


def test_governed_command_is_deterministic_and_separates_security_relevant_fields(
    tmp_path: Path,
) -> None:
    identity = _identity(tmp_path)
    authority = _authority()
    command = _command(
        identity,
        authority,
        action=GitHubPullCodeAdmissionActionV1.ADMIT,
        expected_generation=0,
        reason=GitHubPullCodeAdmissionReasonV1.INITIAL_APPROVAL,
    )

    assert command == _command(
        identity,
        authority,
        action=GitHubPullCodeAdmissionActionV1.ADMIT,
        expected_generation=0,
        reason=GitHubPullCodeAdmissionReasonV1.INITIAL_APPROVAL,
    )
    changed = (
        _command(
            identity,
            authority.model_copy(update={"principal_id": "operator-other"}),
            action=GitHubPullCodeAdmissionActionV1.ADMIT,
            expected_generation=0,
            reason=GitHubPullCodeAdmissionReasonV1.INITIAL_APPROVAL,
        ),
        _command(
            identity,
            authority,
            action=GitHubPullCodeAdmissionActionV1.REVOKE,
            expected_generation=0,
            reason=GitHubPullCodeAdmissionReasonV1.SECURITY_REVOCATION,
        ),
        _command(
            identity,
            authority,
            action=GitHubPullCodeAdmissionActionV1.ADMIT,
            expected_generation=1,
            reason=GitHubPullCodeAdmissionReasonV1.OPERATOR_CORRECTION,
        ),
        _command(
            identity,
            authority.model_copy(update={"allowed_repository_ids": (501, 502)}),
            action=GitHubPullCodeAdmissionActionV1.ADMIT,
            expected_generation=0,
            reason=GitHubPullCodeAdmissionReasonV1.INITIAL_APPROVAL,
        ),
    )
    assert all(item.command_id != command.command_id for item in changed)

    with pytest.raises(ValueError, match="reason"):
        _command(
            identity,
            authority,
            action=GitHubPullCodeAdmissionActionV1.ADMIT,
            expected_generation=0,
            reason=GitHubPullCodeAdmissionReasonV1.SECURITY_REVOCATION,
        )


def test_governed_store_records_actor_reason_and_exact_retry(
    tmp_path: Path, connection_factory
) -> None:  # type: ignore[no-untyped-def]
    store = PostgresGovernedGitHubPullCodeAdmissionStoreV1(connection_factory)
    identity = _identity(tmp_path)
    authority = _authority()
    admit = _command(
        identity,
        authority,
        action=GitHubPullCodeAdmissionActionV1.ADMIT,
        expected_generation=0,
        reason=GitHubPullCodeAdmissionReasonV1.INITIAL_APPROVAL,
    )

    admitted = store.decide(identity, admit, authority_reader=lambda: authority)
    replay = store.decide(identity, admit, authority_reader=lambda: authority)
    revoke = _command(
        identity,
        authority,
        action=GitHubPullCodeAdmissionActionV1.REVOKE,
        expected_generation=1,
        reason=GitHubPullCodeAdmissionReasonV1.ACCESS_REVOCATION,
    )
    revoked = store.decide(identity, revoke, authority_reader=lambda: authority)

    assert replay == admitted
    assert admitted.command.actor_principal_id == "operator-synthetic"
    assert admitted.command.reason is GitHubPullCodeAdmissionReasonV1.INITIAL_APPROVAL
    assert admitted.authority == authority
    assert admitted.decision.active is True
    assert revoked.decision.active is False
    assert store.read(identity) == revoked
    assert store.history(identity) == (admitted, revoked)
    with pytest.raises(GitHubPullCodeAdmissionConflict, match="superseded"):
        store.decide(identity, admit, authority_reader=lambda: authority)


@pytest.mark.parametrize(
    "authority",
    [
        _authority(active=False),
        _authority(tenant_id="tenant-other"),
        _authority(installation_generation=8),
        _authority(repository_ids=(99,)),
        _authority(permissions=(GitHubPullCodeAdmissionPermissionV1.REVOKE,)),
    ],
)
def test_governed_store_rejects_missing_or_misaligned_current_authority(
    tmp_path: Path, connection_factory, authority: GitHubPullCodeDecisionAuthorityV1
) -> None:  # type: ignore[no-untyped-def]
    store = PostgresGovernedGitHubPullCodeAdmissionStoreV1(connection_factory)
    identity = _identity(tmp_path)
    command_authority = _authority()
    command = _command(
        identity,
        command_authority,
        action=GitHubPullCodeAdmissionActionV1.ADMIT,
        expected_generation=0,
        reason=GitHubPullCodeAdmissionReasonV1.INITIAL_APPROVAL,
    )

    with pytest.raises(PermissionError, match="authority"):
        store.decide(identity, command, authority_reader=lambda: authority)
    assert store.history(identity) == ()


def test_governed_store_rechecks_authority_after_serialization(
    tmp_path: Path, connection_factory
) -> None:  # type: ignore[no-untyped-def]
    store = PostgresGovernedGitHubPullCodeAdmissionStoreV1(connection_factory)
    identity = _identity(tmp_path)
    authority = _authority()
    command = _command(
        identity,
        authority,
        action=GitHubPullCodeAdmissionActionV1.ADMIT,
        expected_generation=0,
        reason=GitHubPullCodeAdmissionReasonV1.INITIAL_APPROVAL,
    )
    snapshots = iter((authority, authority.model_copy(update={"authority_generation": 8})))

    with pytest.raises(PermissionError, match="changed"):
        store.decide(identity, command, authority_reader=lambda: next(snapshots))
    assert store.history(identity) == ()


def test_governed_store_serializes_competing_commands(tmp_path: Path, connection_factory) -> None:  # type: ignore[no-untyped-def]
    store = PostgresGovernedGitHubPullCodeAdmissionStoreV1(connection_factory)
    identity = _identity(tmp_path)
    first_authority = _authority(principal_id="operator-first")
    second_authority = _authority(principal_id="operator-second")
    commands = (
        (
            _command(
                identity,
                first_authority,
                action=GitHubPullCodeAdmissionActionV1.ADMIT,
                expected_generation=0,
                reason=GitHubPullCodeAdmissionReasonV1.INITIAL_APPROVAL,
            ),
            first_authority,
        ),
        (
            _command(
                identity,
                second_authority,
                action=GitHubPullCodeAdmissionActionV1.ADMIT,
                expected_generation=0,
                reason=GitHubPullCodeAdmissionReasonV1.INITIAL_APPROVAL,
            ),
            second_authority,
        ),
    )

    def decide(item):  # type: ignore[no-untyped-def]
        command, authority = item
        try:
            return store.decide(identity, command, authority_reader=lambda: authority)
        except GitHubPullCodeAdmissionConflict as error:
            return error

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = tuple(pool.map(decide, commands))

    assert sum(not isinstance(item, Exception) for item in results) == 1
    assert sum(isinstance(item, GitHubPullCodeAdmissionConflict) for item in results) == 1
    assert len(store.history(identity)) == 1


def test_governed_store_rejects_command_id_substitution(tmp_path: Path, connection_factory) -> None:  # type: ignore[no-untyped-def]
    store = PostgresGovernedGitHubPullCodeAdmissionStoreV1(connection_factory)
    identity = _identity(tmp_path)
    authority = _authority()
    command = _command(
        identity,
        authority,
        action=GitHubPullCodeAdmissionActionV1.ADMIT,
        expected_generation=0,
        reason=GitHubPullCodeAdmissionReasonV1.INITIAL_APPROVAL,
    )
    substituted = command.model_copy(update={"command_id": "gpcc_v1_" + "0" * 64})

    with pytest.raises(GitHubPullCodeAdmissionConflict, match="command"):
        store.decide(identity, substituted, authority_reader=lambda: authority)
    assert store.history(identity) == ()


def test_governed_store_rejects_legacy_ungoverned_history(
    tmp_path: Path, connection_factory
) -> None:  # type: ignore[no-untyped-def]
    from fyralis.app.github_pull_code_admission import PostgresGitHubPullCodeAdmissionStoreV1

    identity = _identity(tmp_path)
    PostgresGitHubPullCodeAdmissionStoreV1(connection_factory).decide(
        identity, active=True, expected_decision_generation=0
    )
    governed = PostgresGovernedGitHubPullCodeAdmissionStoreV1(connection_factory)

    with pytest.raises(GitHubPullCodeAdmissionConflict, match="governance"):
        governed.read(identity)


def test_governance_columns_are_append_only(tmp_path: Path, connection_factory) -> None:  # type: ignore[no-untyped-def]
    store = PostgresGovernedGitHubPullCodeAdmissionStoreV1(connection_factory)
    identity = _identity(tmp_path)
    authority = _authority()
    command = _command(
        identity,
        authority,
        action=GitHubPullCodeAdmissionActionV1.ADMIT,
        expected_generation=0,
        reason=GitHubPullCodeAdmissionReasonV1.INITIAL_APPROVAL,
    )
    record = store.decide(identity, command, authority_reader=lambda: authority)

    with (
        connection_factory() as connection,
        pytest.raises(errors.RaiseException, match="append-only"),
    ):
        connection.execute(
            """
            UPDATE connector_runtime.github_pull_code_admission_decisions
            SET command_id = NULL
            WHERE tenant_id = %s AND admission_id = %s
            """,
            (str(identity.tenant_id), record.decision.admission_id),
        )

    with connection_factory() as connection:
        stored = connection.execute(
            """
            SELECT active, decision_json, decision_digest, command_id,
                   governance_json, governance_digest
            FROM connector_runtime.github_pull_code_admission_decisions
            WHERE tenant_id = %s AND admission_id = %s
            """,
            (str(identity.tenant_id), record.decision.admission_id),
        ).fetchone()
    assert stored is not None
    with connection_factory() as connection, pytest.raises(errors.UniqueViolation):
        connection.execute(
            """
            INSERT INTO connector_runtime.github_pull_code_admission_decisions (
                tenant_id, admission_id, decision_generation, active,
                decision_json, decision_digest, command_id,
                governance_json, governance_digest
            ) VALUES (%s, %s, 1, %s, %s, %s, %s, %s, %s)
            """,
            (str(identity.tenant_id), "gpca_v1_" + "0" * 64, *stored),
        )
