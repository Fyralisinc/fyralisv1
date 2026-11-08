from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import pytest
from psycopg import Connection
from pydantic import SecretStr

from fyralis.app.source_connection_lifecycle import SourceSecretReferenceV1
from fyralis.app.source_credential_projection import (
    VersionedSourceCredentialResolverV1,
    VersionedSourceCredentialStoreV1,
)
from fyralis.app.source_credential_versions import (
    PostgresSourceCredentialVersionStoreV1,
    SourceCredentialVersionError,
)
from fyralis.app.source_oauth_credential_manager import (
    SourceOAuthCredentialManagerV1,
    SourceOAuthCredentialRefreshError,
)
from fyralis.app.source_onboarding_credential_custody import (
    SourceCredentialProjectionPendingError,
)
from fyralis.app.source_onboarding_jira_oauth import jira_token_bundle_expiration
from fyralis.app.source_onboarding_jira_refresh import JiraOAuthCredentialManagerV1
from fyralis.foundation import FrozenClock

NOW = datetime(2026, 11, 8, 4, 0, tzinfo=UTC)


def _store(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
) -> PostgresSourceCredentialVersionStoreV1:
    return PostgresSourceCredentialVersionStoreV1(
        connection_factory,
        tenant_id="tenant-acme",
        source_key="jira",
        connector_installation_id="jira-acme",
        installation_generation=4,
    )


@pytest.mark.postgres
def test_projection_survives_restart_and_never_stores_secret_bytes(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
) -> None:
    secret = SecretStr("access-and-rotating-refresh-secret")
    pending = _store(connection_factory).stage_projection(
        secret,
        now=NOW,
        provider_expires_at=NOW + timedelta(hours=1),
    )
    assert pending.state == "pending_projection"
    assert pending.credential_version == 1

    restarted = _store(connection_factory)
    active = restarted.confirm_projection(
        pending.credential_version,
        secret,
        now=NOW + timedelta(seconds=10),
    )
    assert active.state == "active"
    assert restarted.active() == active
    assert (
        active.credential_digest == hashlib.sha256(secret.get_secret_value().encode()).hexdigest()
    )

    with connection_factory() as connection:
        row = connection.execute(
            """
            SELECT to_jsonb(version)
            FROM connector_runtime.source_credential_versions AS version
            WHERE tenant_id = 'tenant-acme'
              AND connector_installation_id = 'jira-acme'
            """
        ).fetchone()
    assert row is not None
    assert secret.get_secret_value() not in str(row[0])


@pytest.mark.postgres
def test_identical_stage_and_confirmation_retries_are_idempotent(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
) -> None:
    store = _store(connection_factory)
    secret = SecretStr("credential-v1")
    first = store.stage_projection(secret, now=NOW, provider_expires_at=NOW + timedelta(hours=1))
    retry = store.stage_projection(secret, now=NOW, provider_expires_at=NOW + timedelta(hours=1))
    assert retry == first
    activated = store.confirm_projection(1, secret, now=NOW + timedelta(seconds=1))
    assert store.confirm_projection(1, secret, now=NOW + timedelta(seconds=2)) == activated

    second_secret = SecretStr("credential-v2")
    second = store.stage_projection(
        second_secret,
        now=NOW + timedelta(minutes=30),
        provider_expires_at=NOW + timedelta(hours=2),
    )
    assert second.credential_version == 2
    with pytest.raises(SourceCredentialVersionError, match="unresolved"):
        store.stage_projection(
            SecretStr("credential-v3"),
            now=NOW + timedelta(minutes=31),
            provider_expires_at=NOW + timedelta(hours=3),
        )
    store.confirm_projection(2, second_secret, now=NOW + timedelta(minutes=32))
    assert store.active() is not None
    assert store.active().credential_version == 2  # type: ignore[union-attr]


@pytest.mark.postgres
def test_refresh_lease_is_exclusive_restart_safe_and_expiry_reclaimable(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
) -> None:
    store = _store(connection_factory)
    secret = SecretStr("credential-v1")
    pending = store.stage_projection(secret, now=NOW, provider_expires_at=NOW + timedelta(hours=1))
    store.confirm_projection(pending.credential_version, secret, now=NOW)

    assert store.claim_refresh(
        1,
        owner="worker-a",
        now=NOW,
        lease_expires_at=NOW + timedelta(minutes=2),
    )
    restarted = _store(connection_factory)
    assert not restarted.claim_refresh(
        1,
        owner="worker-b",
        now=NOW + timedelta(minutes=1),
        lease_expires_at=NOW + timedelta(minutes=3),
    )
    assert restarted.claim_refresh(
        1,
        owner="worker-b",
        now=NOW + timedelta(minutes=2),
        lease_expires_at=NOW + timedelta(minutes=4),
    )
    with pytest.raises(SourceCredentialVersionError, match="not owned"):
        restarted.release_refresh(1, owner="worker-a")
    restarted.release_refresh(1, owner="worker-b")


@pytest.mark.postgres
def test_lost_rotated_secret_fails_closed_to_explicit_reconnect(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
) -> None:
    store = _store(connection_factory)
    pending = store.stage_projection(
        SecretStr("rotated-secret-lost-before-vault-write"),
        now=NOW,
        provider_expires_at=NOW + timedelta(hours=1),
    )
    _store(connection_factory).require_reconnect(
        pending.credential_version, now=NOW + timedelta(seconds=1)
    )
    assert store.active() is None
    with pytest.raises(SourceCredentialVersionError, match="no longer pending"):
        store.confirm_projection(
            pending.credential_version,
            SecretStr("rotated-secret-lost-before-vault-write"),
            now=NOW + timedelta(seconds=2),
        )


@pytest.mark.postgres
def test_versioned_custody_waits_for_exact_mounted_projection(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
) -> None:
    reference = SourceSecretReferenceV1(
        secret_id="secret://kubernetes/fyralis/jira-source/credential"
    )

    class Custody:
        def put(self, **kwargs: object) -> SourceSecretReferenceV1:
            return reference

    versions = _store(connection_factory)
    wrapper = VersionedSourceCredentialStoreV1(
        Custody(),
        versions,
        source_key="jira",
        connector_installation_id="jira-acme",
        installation_generation=4,
        credential_expiration=lambda _credential, now: now + timedelta(hours=1),
        clock=FrozenClock(NOW),
    )
    credential = SecretStr("new-mounted-token-pair")
    assert (
        wrapper.put(
            source_key="jira",
            connector_installation_id="jira-acme",
            installation_generation=4,
            credential=credential,
        )
        == reference
    )

    mounted = SecretStr("old-mounted-token-pair")
    resolver = VersionedSourceCredentialResolverV1(
        lambda _reference: mounted,
        versions,
        clock=FrozenClock(NOW + timedelta(seconds=1)),
    )
    with pytest.raises(SourceCredentialProjectionPendingError, match="mounted boundary"):
        resolver.resolve(reference)
    mounted = credential
    assert resolver.resolve(reference).get_secret_value() == "new-mounted-token-pair"
    assert versions.active() is not None


@pytest.mark.postgres
def test_jira_refresh_lease_stages_rotated_pair_before_using_successor(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
) -> None:
    def bundle(access: str, refresh: str, expires_at: datetime) -> SecretStr:
        return SecretStr(
            json.dumps(
                {
                    "access_token": access,
                    "expires_at": expires_at.isoformat().replace("+00:00", "Z"),
                    "refresh_token": refresh,
                    "schema_version": "jira-oauth-token-pair-v1",
                    "token_type": "Bearer",
                },
                sort_keys=True,
                separators=(",", ":"),
            )
        )

    prior = bundle("prior-access", "prior-refresh", NOW + timedelta(minutes=1))
    successor = bundle("successor-access", "successor-refresh", NOW + timedelta(hours=1))
    versions = _store(connection_factory)
    pending = versions.stage_projection(
        prior,
        now=NOW - timedelta(hours=1),
        provider_expires_at=NOW + timedelta(minutes=1),
    )
    versions.confirm_projection(pending.credential_version, prior, now=NOW)
    reference = SourceSecretReferenceV1(
        secret_id="secret://kubernetes/fyralis/jira-source/credential"
    )
    staged: list[SecretStr] = []

    class Custody:
        def put(self, **kwargs: object) -> SourceSecretReferenceV1:
            value = kwargs["credential"]
            assert isinstance(value, SecretStr)
            staged.append(value)
            return reference

    versioned_custody = VersionedSourceCredentialStoreV1(
        Custody(),
        versions,
        source_key="jira",
        connector_installation_id="jira-acme",
        installation_generation=4,
        credential_expiration=jira_token_bundle_expiration,
        clock=FrozenClock(NOW),
    )
    mounted = prior
    resolver = VersionedSourceCredentialResolverV1(
        lambda _reference: mounted,
        versions,
        clock=FrozenClock(NOW),
    )

    class OAuth:
        calls = 0

        def refresh(self, token_bundle: SecretStr) -> SecretStr:
            self.calls += 1
            assert token_bundle.get_secret_value() == prior.get_secret_value()
            return successor

    oauth = OAuth()
    manager = JiraOAuthCredentialManagerV1(
        oauth=oauth,
        versions=versions,
        custody=versioned_custody,
        resolve_bundle=resolver.resolve,
        secret_reference=reference,
        source_key="jira",
        connector_installation_id="jira-acme",
        installation_generation=4,
        worker_id="worker-a",
        clock=FrozenClock(NOW),
    )
    assert manager.credential().secret.get_secret_value() == "successor-access"
    assert oauth.calls == 1
    assert staged[0].get_secret_value() == successor.get_secret_value()
    assert versions.active() is not None
    assert versions.active().credential_version == 1  # type: ignore[union-attr]

    mounted = successor
    assert manager.credential().secret.get_secret_value() == "successor-access"
    assert oauth.calls == 1
    assert versions.active() is not None
    assert versions.active().credential_version == 2  # type: ignore[union-attr]


@pytest.mark.postgres
def test_oauth_refresh_contention_does_not_reuse_rotating_token_or_force_reconnect(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
) -> None:
    prior = SecretStr("active-rotating-token-pair")
    versions = _store(connection_factory)
    pending = versions.stage_projection(
        prior,
        now=NOW - timedelta(hours=1),
        provider_expires_at=NOW + timedelta(minutes=1),
    )
    versions.confirm_projection(pending.credential_version, prior, now=NOW)
    assert versions.claim_refresh(
        pending.credential_version,
        owner="worker-a",
        now=NOW,
        lease_expires_at=NOW + timedelta(minutes=2),
    )
    reference = SourceSecretReferenceV1(
        secret_id="secret://kubernetes/fyralis/oauth-source/credential"
    )

    class OAuth:
        calls = 0

        def refresh(self, _token_bundle: SecretStr) -> SecretStr:
            self.calls += 1
            return SecretStr("must-not-be-used")

    oauth = OAuth()
    manager = SourceOAuthCredentialManagerV1(
        provider_name="Rotating provider",
        oauth=oauth,
        access_token=lambda value: value,
        token_expiration=lambda _value, now: now,
        versions=versions,
        custody=object(),  # type: ignore[arg-type]
        resolve_bundle=lambda _reference: prior,
        secret_reference=reference,
        source_key="jira",
        connector_installation_id="jira-acme",
        installation_generation=4,
        worker_id="worker-b",
        clock=FrozenClock(NOW),
    )

    with pytest.raises(SourceOAuthCredentialRefreshError, match="already in progress"):
        manager.credential(force_refresh=True)
    assert oauth.calls == 0
    active = versions.active()
    assert active is not None
    assert active.credential_version == pending.credential_version


@pytest.mark.postgres
def test_oauth_refresh_rejection_requires_administrator_reconnect(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
) -> None:
    prior = SecretStr("revoked-rotating-token-pair")
    versions = _store(connection_factory)
    pending = versions.stage_projection(
        prior,
        now=NOW - timedelta(hours=1),
        provider_expires_at=NOW + timedelta(minutes=1),
    )
    versions.confirm_projection(pending.credential_version, prior, now=NOW)
    reference = SourceSecretReferenceV1(
        secret_id="secret://kubernetes/fyralis/oauth-source/credential"
    )

    class OAuth:
        def refresh(self, _token_bundle: SecretStr) -> SecretStr:
            raise RuntimeError("provider revoked the refresh token")

    manager = SourceOAuthCredentialManagerV1(
        provider_name="Rotating provider",
        oauth=OAuth(),
        access_token=lambda value: value,
        token_expiration=lambda _value, now: now,
        versions=versions,
        custody=object(),  # type: ignore[arg-type]
        resolve_bundle=lambda _reference: prior,
        secret_reference=reference,
        source_key="jira",
        connector_installation_id="jira-acme",
        installation_generation=4,
        worker_id="worker-a",
        clock=FrozenClock(NOW),
    )

    with pytest.raises(SourceOAuthCredentialRefreshError, match="reconnect is required"):
        manager.credential(force_refresh=True)
    assert versions.active() is None
