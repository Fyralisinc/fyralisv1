from __future__ import annotations

from datetime import UTC, datetime

import pytest

from fyralis.app.jira_installation_authority import (
    JiraAuthorityConflict,
    JiraAuthorityUnavailable,
    PostgresJiraInstallationAuthorityStore,
    jira_authority_digest_v1,
)
from fyralis.connectors.runtime import AcquisitionInstallationV1, PostgresAcquisitionState
from fyralis.foundation import AccessLabel, SourceInstanceId, TenantId
from fyralis.ingestion import (
    AuthorityAssertionV1,
    TrustedJiraAuthorityV1,
    TrustedJiraProjectAccessV1,
    TrustedSourceAuthorityV1,
)

NOW = datetime(2026, 11, 3, 10, 0, tzinfo=UTC)
AUTHORITY_DIGEST_V1 = "8857e4675b6c33f7b7d6a5ab13dbd58553ce0dcbddfdddd5ac3aead9417dc4aa"


def _authority(
    *,
    tenant_id: str = "tenant-jira-authority",
    generation: int = 7,
    active: bool = True,
    project_ids: tuple[str, ...] = ("10001", "10002"),
) -> TrustedJiraAuthorityV1:
    tenant = TenantId(tenant_id)
    return TrustedJiraAuthorityV1(
        installation=TrustedSourceAuthorityV1(
            active=active,
            tenant_id=tenant,
            source_instance_id=SourceInstanceId("jira:synthetic"),
            connector_installation_id="installation-synthetic",
            installation_generation=generation,
            source_type="jira",
        ),
        allowed_project_ids=frozenset(project_ids),
        accepted_project_access=tuple(
            TrustedJiraProjectAccessV1(
                project_id=project_id,
                access=AccessLabel(
                    tenant_id=tenant,
                    required_compartments=frozenset({f"jira.project:{project_id}"}),
                ),
            )
            for project_id in project_ids
        ),
        native_signal_type=None,
    )


def _installation(authority: TrustedJiraAuthorityV1) -> AcquisitionInstallationV1:
    trusted = authority.installation
    return AcquisitionInstallationV1(
        tenant_id=trusted.tenant_id,
        source_instance_id=trusted.source_instance_id,
        connector_installation_id=trusted.connector_installation_id,
        installation_generation=trusted.installation_generation,
        source_type="jira",
        authority_digest=jira_authority_digest_v1(authority),
        credential_reference="secret://fyralis/jira/api-token",
        enabled=trusted.active,
    )


def _assertion(authority: TrustedJiraAuthorityV1) -> AuthorityAssertionV1:
    trusted = authority.installation
    return AuthorityAssertionV1(
        tenant_id=trusted.tenant_id,
        source_instance_id=trusted.source_instance_id,
        connector_installation_id=trusted.connector_installation_id,
        installation_generation=trusted.installation_generation,
        source_type="jira",
    )


def _register(connection_factory, authority: TrustedJiraAuthorityV1) -> None:
    PostgresAcquisitionState(connection_factory).register_installation(
        _installation(authority), now=NOW
    )


def test_authority_digest_is_canonical_for_nested_unordered_sets() -> None:
    authority = _authority(project_ids=("10003", "10001", "10002"))
    authority = authority.model_copy(
        update={
            "accepted_project_access": tuple(
                item.model_copy(
                    update={
                        "access": item.access.model_copy(
                            update={
                                "required_compartments": frozenset(
                                    {"engineering", f"jira.project:{item.project_id}"}
                                )
                            }
                        )
                    }
                )
                for item in authority.accepted_project_access
            )
        }
    )

    assert jira_authority_digest_v1(authority) == AUTHORITY_DIGEST_V1


def test_exact_authority_restarts_without_persisting_credentials(connection_factory) -> None:
    authority = _authority()
    _register(connection_factory, authority)
    store = PostgresJiraInstallationAuthorityStore(connection_factory)

    store.record(authority, recorded_at=NOW)
    store.record(authority, recorded_at=NOW)
    restarted = PostgresJiraInstallationAuthorityStore(connection_factory)

    assert restarted.load(_assertion(authority)) == authority
    with connection_factory() as connection:
        row = connection.execute(
            "SELECT authority_digest, authority_payload::text "
            "FROM connector_runtime.jira_installation_authorities"
        ).fetchone()
    assert row is not None
    assert row[0] == jira_authority_digest_v1(authority)
    assert "secret://" not in row[1]
    assert "api-token" not in row[1]
    assert "account_email" not in row[1]


def test_same_generation_scope_change_conflicts(connection_factory) -> None:
    authority = _authority()
    _register(connection_factory, authority)
    store = PostgresJiraInstallationAuthorityStore(connection_factory)
    store.record(authority, recorded_at=NOW)
    narrowed = _authority(project_ids=("10001",))

    with pytest.raises(JiraAuthorityConflict, match="generation"):
        store.record(narrowed, recorded_at=NOW)


def test_generation_change_preserves_history_and_exposes_only_current_scope(
    connection_factory,
) -> None:
    first = _authority()
    _register(connection_factory, first)
    store = PostgresJiraInstallationAuthorityStore(connection_factory)
    store.record(first, recorded_at=NOW)
    second = _authority(generation=8, project_ids=("10001",))
    PostgresAcquisitionState(connection_factory).register_installation(
        _installation(second), now=NOW
    )
    store.record(second, recorded_at=NOW)

    with pytest.raises(JiraAuthorityUnavailable):
        store.load(_assertion(first))
    assert store.load(_assertion(second)) == second
    with connection_factory() as connection:
        generations = connection.execute(
            "SELECT installation_generation "
            "FROM connector_runtime.jira_installation_authorities "
            "ORDER BY installation_generation"
        ).fetchall()
    assert generations == [(7,), (8,)]


def test_disable_is_reflected_without_rewriting_typed_authority(connection_factory) -> None:
    authority = _authority()
    _register(connection_factory, authority)
    store = PostgresJiraInstallationAuthorityStore(connection_factory)
    store.record(authority, recorded_at=NOW)
    disabled = _installation(authority).model_copy(update={"enabled": False})
    PostgresAcquisitionState(connection_factory).register_installation(disabled, now=NOW)

    loaded = store.load(_assertion(authority))

    assert loaded.installation.active is False
    assert loaded.allowed_project_ids == authority.allowed_project_ids


@pytest.mark.parametrize(
    "changed",
    (
        {"tenant_id": "tenant-other"},
        {"source_instance_id": "jira:other"},
        {"connector_installation_id": "installation-other"},
        {"installation_generation": 8},
        {"source_type": "github"},
    ),
)
def test_cross_authority_lookup_fails_closed(
    connection_factory, changed: dict[str, object]
) -> None:
    authority = _authority()
    _register(connection_factory, authority)
    store = PostgresJiraInstallationAuthorityStore(connection_factory)
    store.record(authority, recorded_at=NOW)
    assertion = _assertion(authority).model_copy(update=changed)

    with pytest.raises(JiraAuthorityUnavailable):
        store.load(assertion)


def test_corrupt_payload_or_digest_fails_closed(connection_factory) -> None:
    authority = _authority()
    _register(connection_factory, authority)
    store = PostgresJiraInstallationAuthorityStore(connection_factory)
    store.record(authority, recorded_at=NOW)
    with connection_factory() as connection, connection.transaction():
        connection.execute(
            "UPDATE connector_runtime.jira_installation_authorities SET authority_digest = %s",
            ("f" * 64,),
        )

    with pytest.raises(JiraAuthorityConflict, match="digest"):
        store.load(_assertion(authority))
