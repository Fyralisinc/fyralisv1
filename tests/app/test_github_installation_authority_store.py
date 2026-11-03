from __future__ import annotations

from datetime import UTC, datetime

import pytest

from fyralis.app.github_installation_authority import (
    GitHubAuthorityConflict,
    GitHubAuthorityUnavailable,
    PostgresGitHubInstallationAuthorityStore,
    github_authority_digest_v1,
    trusted_github_authority_v1,
)
from fyralis.connectors.github import (
    GitHubInstallationAuthorityV1,
    github_capture_configuration_digest_v1,
)
from fyralis.connectors.runtime import AcquisitionInstallationV1, PostgresAcquisitionState
from fyralis.ingestion import AuthorityAssertionV1
from tests.connectors.test_github_acquisition_runtime import authority

NOW = datetime(2026, 11, 3, 15, 0, tzinfo=UTC)


def _installation(value: GitHubInstallationAuthorityV1) -> AcquisitionInstallationV1:
    return AcquisitionInstallationV1(
        tenant_id=value.tenant_id,
        source_instance_id=value.source_instance_id,
        connector_installation_id=value.connector_installation_id,
        installation_generation=value.installation_generation,
        source_type="github",
        authority_digest=github_authority_digest_v1(value),
        credential_reference="secret://synthetic/github/installation-token",
        enabled=value.enabled,
    )


def _assertion(value: GitHubInstallationAuthorityV1) -> AuthorityAssertionV1:
    return AuthorityAssertionV1(
        tenant_id=value.tenant_id,
        source_instance_id=value.source_instance_id,
        connector_installation_id=value.connector_installation_id,
        installation_generation=value.installation_generation,
        source_type="github",
    )


def test_exact_github_authority_restarts_and_derives_repository_access(connection_factory) -> None:
    value = authority()
    assert github_authority_digest_v1(value) == github_capture_configuration_digest_v1(value)
    PostgresAcquisitionState(connection_factory).register_installation(
        _installation(value), now=NOW
    )
    store = PostgresGitHubInstallationAuthorityStore(connection_factory)

    store.record(value, recorded_at=NOW)
    loaded = PostgresGitHubInstallationAuthorityStore(connection_factory).load(_assertion(value))
    trusted = trusted_github_authority_v1(loaded)

    assert loaded == value
    assert trusted.allowed_repository_ids == (501, 902)
    assert tuple(
        item.access.required_compartments for item in trusted.accepted_repository_access
    ) == (frozenset({"github.repository:501"}), frozenset({"github.repository:902"}))
    with connection_factory() as connection:
        payload = connection.execute(
            "SELECT authority_payload::text FROM connector_runtime.github_installation_authorities"
        ).fetchone()
    assert payload is not None
    assert "PRIVATE KEY" not in payload[0]
    assert "installation-token" not in payload[0]


def test_generation_scope_change_and_cross_authority_lookup_fail_closed(connection_factory) -> None:
    value = authority()
    PostgresAcquisitionState(connection_factory).register_installation(
        _installation(value), now=NOW
    )
    store = PostgresGitHubInstallationAuthorityStore(connection_factory)
    store.record(value, recorded_at=NOW)

    with pytest.raises(GitHubAuthorityConflict, match="generation"):
        store.record(value.model_copy(update={"allowed_repository_ids": (501,)}), recorded_at=NOW)
    with pytest.raises(GitHubAuthorityUnavailable):
        store.load(_assertion(value).model_copy(update={"tenant_id": "tenant-other"}))


def test_disable_is_reflected_without_rewriting_typed_authority(connection_factory) -> None:
    value = authority()
    state = PostgresAcquisitionState(connection_factory)
    state.register_installation(_installation(value), now=NOW)
    store = PostgresGitHubInstallationAuthorityStore(connection_factory)
    store.record(value, recorded_at=NOW)
    state.register_installation(_installation(value).model_copy(update={"enabled": False}), now=NOW)

    loaded = store.load(_assertion(value))

    assert loaded.enabled is False
    assert trusted_github_authority_v1(loaded).installation.active is False
