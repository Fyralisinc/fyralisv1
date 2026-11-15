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
def test_credential_retirement_can_require_an_unexpired_exact_refresh_owner(
    connection_factory,
) -> None:
    store = _store(connection_factory)
    secret = SecretStr("credential-v1")
    pending = store.stage_projection(secret, now=NOW, provider_expires_at=NOW + timedelta(hours=1))
    store.confirm_projection(pending.credential_version, secret, now=NOW)
    assert store.claim_refresh(
        1, owner="handoff", now=NOW, lease_expires_at=NOW + timedelta(minutes=2)
    )
    for owner, now in [("another-owner", NOW), ("handoff", NOW + timedelta(minutes=2))]:
        with pytest.raises(SourceCredentialVersionError):
            store.require_reconnect(1, now=now, expected_refresh_owner=owner)
        assert store.active() is not None
    store.require_reconnect(1, now=NOW + timedelta(minutes=1), expected_refresh_owner="handoff")
    assert store.active() is None
    assert not store.claim_refresh(
        1,
        owner="old-queued-worker",
        now=NOW + timedelta(minutes=1),
        lease_expires_at=NOW + timedelta(minutes=3),
    )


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


@pytest.mark.postgres
def test_slack_top_level_refresh_stages_successor_pair_before_mount_and_reuses_new_refresh_only(
    connection_factory, tmp_path
):
    from io import BytesIO
    from urllib.parse import parse_qs

    from fyralis.app.trial_onboarding_oauth import (
        TrialOAuthCoordinator,
        TrialOAuthStateStore,
        _slack_token_bundle,
        slack_access_token_from_bundle,
        slack_token_bundle_expiration,
    )
    from tests.app.test_trial_onboarding_oauth import secret_store, settings

    versions = PostgresSourceCredentialVersionStoreV1(
        connection_factory,
        tenant_id="tenant-acme",
        source_key="slack",
        connector_installation_id="slack-acme",
        installation_generation=4,
    )
    prior = _slack_token_bundle(
        "slack-private-access-0",
        "slack-private-refresh-0",
        expires_in=3660,
        issued_at=NOW - timedelta(hours=1),
    )
    versions.stage_projection(
        prior, now=NOW - timedelta(hours=1), provider_expires_at=NOW + timedelta(minutes=1)
    )
    versions.confirm_projection(1, prior, now=NOW)
    mounted = prior
    reference = SourceSecretReferenceV1(secret_id="secret://kubernetes/fyralis/slack/credential")
    external_secret = tmp_path / "external-secret"
    stored = []

    class Custody:
        def put(self, **kwargs):
            value = kwargs["credential"]
            # Native intent must commit before the external Secret receives a one-use successor.
            with connection_factory() as connection:
                row = connection.execute(
                    "SELECT credential_digest, state "
                    "FROM connector_runtime.source_credential_versions "
                    "WHERE source_key = 'slack' ORDER BY credential_version DESC LIMIT 1"
                ).fetchone()
            assert row == (
                hashlib.sha256(value.get_secret_value().encode()).hexdigest(),
                "pending_projection",
            )
            external_secret.write_text(value.get_secret_value())
            external_secret.chmod(0o600)
            stored.append(value)
            return reference

    custody = VersionedSourceCredentialStoreV1(
        Custody(),
        versions,
        source_key="slack",
        connector_installation_id="slack-acme",
        installation_generation=4,
        credential_expiration=slack_token_bundle_expiration,
        clock=FrozenClock(NOW),
    )
    requests = []

    class Opener:
        def open(self, request, *, timeout):
            requests.append(parse_qs(request.data.decode()))
            index = len(requests)
            return BytesIO(
                json.dumps(
                    {
                        "ok": True,
                        "token_type": "user",
                        "expires_in": 43200,
                        "access_token": f"slack-private-access-{index}",
                        "refresh_token": f"slack-private-refresh-{index}",
                    }
                ).encode()
            )

    oauth = TrialOAuthCoordinator(
        settings("https://slack.com"),
        TrialOAuthStateStore(),
        secret_store(tmp_path / "unused-vault"),
        resolve_client_secret=lambda _: "synthetic-client-secret",
        clock=FrozenClock(NOW),
    )
    oauth._opener = Opener()

    def manager():
        resolver = VersionedSourceCredentialResolverV1(
            lambda _ref: mounted, versions, clock=FrozenClock(NOW)
        )
        return SourceOAuthCredentialManagerV1(
            provider_name="Slack",
            oauth=oauth,
            access_token=slack_access_token_from_bundle,
            token_expiration=slack_token_bundle_expiration,
            versions=versions,
            custody=custody,
            resolve_bundle=resolver.resolve,
            secret_reference=reference,
            source_key="slack",
            connector_installation_id="slack-acme",
            installation_generation=4,
            worker_id="slack-worker",
            clock=FrozenClock(NOW),
        )

    assert (
        manager().credential(force_refresh=True).secret.get_secret_value()
        == "slack-private-access-1"
    )
    assert len(stored) == len(requests) == 1
    with pytest.raises(SourceCredentialProjectionPendingError):
        manager().credential(force_refresh=True)
    assert len(requests) == 1
    mounted = SecretStr(external_secret.read_text())
    assert manager().credential().secret.get_secret_value() == "slack-private-access-1"
    assert versions.active().credential_version == 2
    assert (
        manager().credential(force_refresh=True).secret.get_secret_value()
        == "slack-private-access-2"
    )
    assert len(stored) == len(requests) == 2
    assert [request["refresh_token"] for request in requests] == [
        ["slack-private-refresh-0"],
        ["slack-private-refresh-1"],
    ]
    mounted = SecretStr(external_secret.read_text())
    assert manager().credential().secret.get_secret_value() == "slack-private-access-2"
    assert versions.active().credential_version == 3
    with connection_factory() as connection:
        rows = connection.execute(
            "SELECT credential_version, state, credential_digest "
            "FROM connector_runtime.source_credential_versions WHERE source_key = 'slack' "
            "ORDER BY credential_version"
        ).fetchall()
    assert [(version, state) for version, state, _ in rows] == [
        (1, "superseded"),
        (2, "superseded"),
        (3, "active"),
    ]
    assert "slack-private" not in str(rows)


@pytest.mark.postgres
@pytest.mark.parametrize("failure", ["retired", "expired"])
def test_guarded_rotation_rejects_stale_stage_before_external_write_and_corrects(
    connection_factory,
    failure,
):
    reference = SourceSecretReferenceV1(secret_id="vault://synthetic/guarded-rotation")
    versions = _store(connection_factory)
    prior, rotated = SecretStr("prior-native-grant"), SecretStr("rotated-native-grant")
    versions.stage_projection(prior, now=NOW, provider_expires_at=NOW + timedelta(hours=1))
    versions.confirm_projection(1, prior, now=NOW)
    assert versions.claim_refresh(
        1, owner="old-refresh", now=NOW, lease_expires_at=NOW + timedelta(seconds=1)
    )
    clock = FrozenClock(NOW + timedelta(seconds=2))
    writes = []

    class ExternalSecret:
        def put(self, **kwargs):
            writes.append(kwargs)
            return reference

    def custody(store, generation):
        return VersionedSourceCredentialStoreV1(
            ExternalSecret(),
            store,
            source_key="jira",
            connector_installation_id="jira-acme",
            installation_generation=generation,
            credential_expiration=lambda _value, now: now + timedelta(hours=1),
            clock=clock,
        )

    if failure == "retired":
        versions.require_reconnect(1, now=NOW)
    with pytest.raises(SourceCredentialVersionError, match="ownership"):
        custody(versions, 4).put(
            source_key="jira",
            connector_installation_id="jira-acme",
            installation_generation=4,
            credential=rotated,
            expected_active_version=1,
            expected_refresh_owner="old-refresh",
        )
    assert writes == [] and versions.pending() is None
    if failure == "retired":
        corrected = PostgresSourceCredentialVersionStoreV1(
            connection_factory,
            tenant_id="tenant-acme",
            source_key="jira",
            connector_installation_id="jira-acme",
            installation_generation=5,
        )
        # Explicit successor OAuth custody retains the existing unguarded initial-put contract.
        custody(corrected, 5).put(
            source_key="jira",
            connector_installation_id="jira-acme",
            installation_generation=5,
            credential=SecretStr("approved-new-grant"),
        )
        corrected.confirm_projection(1, SecretStr("approved-new-grant"), now=clock.now())
        generation = 5
    else:
        corrected, generation = versions, 4
    assert corrected.claim_refresh(
        1,
        owner="current-refresh",
        now=clock.now(),
        lease_expires_at=clock.now() + timedelta(minutes=1),
    )
    custody(corrected, generation).put(
        source_key="jira",
        connector_installation_id="jira-acme",
        installation_generation=generation,
        credential=rotated,
        expected_active_version=1,
        expected_refresh_owner="current-refresh",
    )
    assert writes[-1]["installation_generation"] == generation
    assert corrected.pending().credential_version == 2
    VersionedSourceCredentialResolverV1(
        lambda _reference: rotated, corrected, clock=clock
    ).confirm_pending(reference)
    assert corrected.active().credential_version == 2 and corrected.pending() is None
    before = len(writes)
    with pytest.raises(SourceCredentialVersionError, match="ownership"):
        custody(versions, 4).put(
            source_key="jira",
            connector_installation_id="jira-acme",
            installation_generation=4,
            credential=SecretStr("late-old-grant"),
            expected_active_version=1,
            expected_refresh_owner="old-refresh",
        )
    assert len(writes) == before


@pytest.mark.postgres
@pytest.mark.parametrize("provider", ["jira", "slack"])
def test_native_manager_producers_forward_rotation_fence_before_external_secret_write(
    connection_factory,
    tmp_path,
    provider,
):
    from io import BytesIO

    from fyralis.app.trial_onboarding_oauth import (
        TrialOAuthCoordinator,
        TrialOAuthStateStore,
        _slack_token_bundle,
        slack_access_token_from_bundle,
        slack_token_bundle_expiration,
    )
    from tests.app.test_trial_onboarding_oauth import secret_store, settings

    versions = PostgresSourceCredentialVersionStoreV1(
        connection_factory,
        tenant_id="tenant-acme",
        source_key=provider,
        connector_installation_id=provider + "-acme",
        installation_generation=4,
    )
    clock = FrozenClock(NOW)
    reference = SourceSecretReferenceV1(secret_id="vault://synthetic/producer-fence")
    writes, exchanges = [], []

    def jira_bundle(access):
        return SecretStr(
            json.dumps(
                {
                    "schema_version": "jira-oauth-token-pair-v1",
                    "token_type": "Bearer",
                    "access_token": access,
                    "refresh_token": "fixture-refresh",
                    "expires_at": (NOW + timedelta(hours=1)).isoformat(),
                }
            )
        )

    prior = (
        jira_bundle("prior-access")
        if provider == "jira"
        else _slack_token_bundle(
            "prior-access",
            "prior-refresh",
            expires_in=3600,
            issued_at=NOW,
        )
    )
    expiration = (
        jira_token_bundle_expiration if provider == "jira" else slack_token_bundle_expiration
    )
    versions.stage_projection(prior, now=NOW, provider_expires_at=expiration(prior, NOW))
    versions.confirm_projection(1, prior, now=NOW)

    class ExternalSecret:
        def put(self, **kwargs):
            writes.append(kwargs)
            return reference

    custody = VersionedSourceCredentialStoreV1(
        ExternalSecret(),
        versions,
        source_key=provider,
        connector_installation_id=provider + "-acme",
        installation_generation=4,
        credential_expiration=expiration,
        clock=clock,
    )
    resolver = VersionedSourceCredentialResolverV1(lambda _reference: prior, versions, clock=clock)
    if provider == "jira":

        class OAuth:
            def refresh(self, bundle):
                exchanges.append(True)
                versions.require_reconnect(1, now=NOW)
                return jira_bundle("retired-worker-successor")

        manager = JiraOAuthCredentialManagerV1(
            oauth=OAuth(),
            versions=versions,
            custody=custody,
            resolve_bundle=resolver.resolve,
            secret_reference=reference,
            source_key="jira",
            connector_installation_id="jira-acme",
            installation_generation=4,
            worker_id="late-worker",
            clock=clock,
        )
    else:

        class Opener:
            def open(self, request, *, timeout):
                exchanges.append(True)
                clock._instant = NOW + timedelta(
                    minutes=3
                )  # The original lease expired during I/O.
                return BytesIO(
                    json.dumps(
                        {
                            "ok": True,
                            "token_type": "user",
                            "expires_in": 43200,
                            "access_token": "late-slack-access",
                            "refresh_token": "late-slack-refresh",
                        }
                    ).encode()
                )

        oauth = TrialOAuthCoordinator(
            settings("https://slack.com"),
            TrialOAuthStateStore(),
            secret_store(tmp_path / "vault"),
            resolve_client_secret=lambda _: "fixture-client-secret",
            clock=clock,
        )
        oauth._opener = Opener()
        manager = SourceOAuthCredentialManagerV1(
            provider_name="Slack",
            oauth=oauth,
            access_token=slack_access_token_from_bundle,
            token_expiration=slack_token_bundle_expiration,
            versions=versions,
            custody=custody,
            resolve_bundle=resolver.resolve,
            secret_reference=reference,
            source_key="slack",
            connector_installation_id="slack-acme",
            installation_generation=4,
            worker_id="late-worker",
            clock=clock,
        )
    with pytest.raises(SourceOAuthCredentialRefreshError):
        manager.credential(force_refresh=True)
    assert exchanges == [True] and writes == []
    assert versions.pending() is None
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT state FROM connector_runtime.source_credential_versions "
            "WHERE tenant_id=%s AND source_key=%s AND credential_version=1",
            ("tenant-acme", provider),
        ).fetchone() == ("reconnect_required",)
