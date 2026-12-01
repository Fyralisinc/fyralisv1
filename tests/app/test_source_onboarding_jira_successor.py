from __future__ import annotations

import base64
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from fyralis.app import source_onboarding_runtime as runtime
from fyralis.app.source_connection_lifecycle import SourceConnectionStateV1
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_onboarding import TrialOnboardingError
from fyralis.app.source_onboarding_credential_custody import SourceCredentialProjectionPendingError
from fyralis.app.source_onboarding_jira_oauth import JiraOAuthGrantV1
from fyralis.foundation import FrozenClock, SystemClock
from tests.app.test_source_onboarding_jira import (
    FIXTURES,
    SITE,
    StubJiraOAuth,
    _discovery_responses,
)
from tests.app.test_source_onboarding_jira_http import _callback, _post
from tests.app.test_source_onboarding_runtime import _config, _parse
from tests.connectors.test_source_http import mock_source


def _canary_responses():
    return [
        (200, {}, (FIXTURES / "myself.json").read_bytes()),
        (200, {}, (FIXTURES / "issues_page_1.json").read_bytes()),
    ]


def _finish(app, generation: int, scope_ids=("10001",)) -> None:
    common = [("csrf_token", "csrf-token"), ("generation", str(generation))]
    assert (
        _post(app, "/selection", [*common, *(("resource_id", value) for value in scope_ids)]).status
        == 303
    )
    for step in ("canary", "ready", "activate"):
        response = _post(app, f"/{step}", common)
        assert response.status == 303, response.body


def _harness(
    tmp_path,
    connection_factory,
    monkeypatch,
    base_url,
    *,
    patch_hook=None,
    initial_scope_ids=("10001",),
):
    config = _parse(_config(tmp_path))
    config.jira.secret_mount_root.mkdir()
    sites = [SITE]
    observations = []

    class OAuth(StubJiraOAuth):
        def __init__(self, **kwargs):
            pass

        def discover_sites(self, bundle):
            # Existing grant reuse does not invoke OAuth begin/complete or token refresh.
            observations.append("existing-grant-discovery")
            return tuple(sites)

        def complete(self, *, state, code):
            grant = super().complete(state=state, code=code)
            return JiraOAuthGrantV1(token_bundle=grant.token_bundle, sites=tuple(sites))

    monkeypatch.setattr(runtime, "JiraOAuthCoordinatorV1", OAuth)
    original = runtime.JiraSourceOnboardingBridgeV1
    monkeypatch.setattr(
        runtime,
        "JiraSourceOnboardingBridgeV1",
        lambda **kwargs: original(**kwargs, provider_free_base_url=base_url),
    )
    store = PostgresSourceConnectionStoreV1(connection_factory, tenant_id=config.tenant_id)
    patches = []

    def patch(*, target, merge_patch):
        value = json.loads(merge_patch)
        patches.append(value["metadata"]["annotations"]["fyralis.io/installation-generation"])
        (config.jira.secret_mount_root / "credential").write_bytes(
            base64.b64decode(value["data"]["credential"])
        )
        if patch_hook is not None:
            patch_hook(value["metadata"]["annotations"]["fyralis.io/installation-generation"])

    def compose():
        return runtime._compose_jira(
            config, config.jira, store=store, environment={}, patch_secret=patch
        )

    binding, app = compose()
    assert _callback(app).status == 303
    assert (
        _post(
            app,
            "/site",
            [("csrf_token", "csrf-token"), ("generation", "3"), ("cloud_id", SITE.cloud_id)],
        ).status
        == 303
    )
    _finish(app, 3, initial_scope_ids)
    return config, store, compose, binding, app, sites, observations, patches


def test_jira_native_http_reuses_verified_grant_in_fresh_reviewed_successor(
    tmp_path: Path,
    connection_factory,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    responses = [
        *_discovery_responses(),
        *_canary_responses(),
        *_discovery_responses(),
        *_canary_responses(),
    ]
    with mock_source(responses) as (origin, requests):
        config, store, compose, binding, app, _sites, observed, patches = _harness(
            tmp_path, connection_factory, monkeypatch, origin
        )
        original = (config.jira.activation_directory / "jira-installation.json").read_bytes()
        predecessor_bridge = app._current()[2]
        assert (
            _post(app, "/reconnect", [("csrf_token", "wrong-csrf"), ("generation", "3")]).status
            == 403
        )
        assert binding.current_lifecycle().snapshot.state is SourceConnectionStateV1.ACTIVE
        assert (
            _post(app, "/reconnect", [("csrf_token", "csrf-token"), ("generation", "3")]).status
            == 303
        )
        assert observed == ["existing-grant-discovery"]
        assert patches == ["3", "4"]
        assert (
            store.load(
                connector_installation_id="jira-acme", installation_generation=3
            ).snapshot.state
            is SourceConnectionStateV1.DISCONNECTED
        )
        assert binding.current_lifecycle().snapshot.installation_generation == 4
        assert (
            binding.current_lifecycle().snapshot.state is SourceConnectionStateV1.AUTHORITY_VERIFIED
        )
        next_config = runtime.jira_runtime_generation_v1(config.jira, 4)
        assert not (next_config.activation_directory / "jira-installation.json").exists()
        selection = app.handle("GET", "/", {}, b"", csrf_token="csrf-token")
        assert b'value="10001"' in selection.body
        assert b'value="10002"' not in selection.body
        assert (
            _post(
                app,
                "/selection",
                [("csrf_token", "csrf-token"), ("generation", "4"), ("resource_id", "10002")],
            ).status
            == 400
        )
        # An old form cannot mutate the latest generation.
        assert (
            _post(
                app,
                "/selection",
                [("csrf_token", "csrf-token"), ("generation", "3"), ("resource_id", "10001")],
            ).status
            == 400
        )
        _finish(app, 4)
        assert (
            config.jira.activation_directory / "jira-installation.json"
        ).read_bytes() == original
        assert (next_config.activation_directory / "jira-installation.json").is_file()
        request_count = len(requests)
        restored, restored_app = compose()
        assert restored.current_lifecycle().snapshot.installation_generation == 4
        assert restored.current_lifecycle().snapshot.state is SourceConnectionStateV1.ACTIVE
        assert (
            b"Jira connected"
            in restored_app.handle("GET", "/", {}, b"", csrf_token="csrf-token").body
        )
        assert len(requests) == request_count
        versions = store.credential_version_store(
            source_key="jira", connector_installation_id="jira-acme", installation_generation=4
        )
        assert versions.active().credential_version == 1
        with pytest.raises(TrialOnboardingError, match="no longer current"):
            predecessor_bridge._refresh_credential()
        restored.current_lifecycle().pause(installation_generation=4)
        assert (
            _post(
                restored_app, "/reconnect", [("csrf_token", "csrf-token"), ("generation", "4")]
            ).status
            == 400
        )
        assert restored.current_lifecycle().snapshot.state is SourceConnectionStateV1.PAUSED
        assert (
            store.latest_generation(connector_installation_id="jira-acme", minimum_generation=3)
            == 4
        )
        # A predecessor artifact cannot silently select another Jira site after restart.
        tampered = json.loads(original)
        tampered["cloud_id"] = "unreviewed-cloud"
        (config.jira.activation_directory / "jira-installation.json").write_text(
            json.dumps(tampered)
        )
        with pytest.raises(TrialOnboardingError, match="predecessor artifact"):
            compose()


@pytest.mark.parametrize(
    "failure", ["site", "different_site", "administrator", "account", "project"]
)
def test_jira_successor_failure_stays_disabled_and_explicit_correction_finishes(
    tmp_path: Path,
    connection_factory,
    monkeypatch: pytest.MonkeyPatch,
    failure: str,
) -> None:
    failed = _discovery_responses()
    if failure in {"site", "different_site"}:
        failed = []
    elif failure == "administrator":
        failed = [(200, {}, b'{"permissions":{"ADMINISTER":{"havePermission":false}}}')]
    elif failure == "account":
        identity = json.loads(failed[1][2])
        identity["accountId"] = "wrong-synthetic-account"
        failed[1] = (200, {}, json.dumps(identity).encode())
    elif failure == "project":
        projects = json.loads(failed[2][2])
        projects["values"] = [projects["values"][0]]
        projects["total"] = 1
        failed[2] = (200, {}, json.dumps(projects).encode())
    responses = [
        *_discovery_responses(),
        *_canary_responses(),
        *failed,
        *(_discovery_responses() if failure == "different_site" else []),
        *_discovery_responses(),
        *_canary_responses(),
    ]
    with mock_source(responses) as (origin, _requests):
        config, store, compose, binding, app, sites, _observed, _patches = _harness(
            tmp_path, connection_factory, monkeypatch, origin
        )
        if failure == "site":
            sites.clear()
        elif failure == "different_site":
            sites[:] = [
                type(SITE)(
                    cloud_id="other-cloud",
                    site_url="https://other.atlassian.net",
                    name="Other site",
                )
            ]
        denied = _post(app, "/reconnect", [("csrf_token", "csrf-token"), ("generation", "3")])
        assert denied.status == 400
        next_config = runtime.jira_runtime_generation_v1(config.jira, 4)
        assert not (next_config.activation_directory / "jira-installation.json").exists()
        assert (
            binding.current_lifecycle().snapshot.state
            is SourceConnectionStateV1.AUTHORIZATION_READY
        )
        # A restarted service discovers the disabled successor without changing the baseline config.
        binding, app = compose()
        if failure == "different_site":
            # Fresh OAuth cannot substitute another site with coincident project IDs.
            assert _callback(app).status == 303
            assert (
                _post(
                    app,
                    "/site",
                    [
                        ("csrf_token", "csrf-token"),
                        ("generation", "4"),
                        ("cloud_id", "other-cloud"),
                    ],
                ).status
                == 400
            )
            assert (
                binding.current_lifecycle().snapshot.state
                is SourceConnectionStateV1.AUTHORIZATION_READY
            )
        sites[:] = [SITE]
        assert (
            _post(app, "/review-grant", [("csrf_token", "csrf-token"), ("generation", "4")]).status
            == 303
        )
        _finish(app, 4)
        assert binding.current_lifecycle().snapshot.state is SourceConnectionStateV1.ACTIVE
        assert (
            store.load(
                connector_installation_id="jira-acme", installation_generation=3
            ).snapshot.state
            is SourceConnectionStateV1.DISCONNECTED
        )


@pytest.mark.parametrize("near_expiry", [False, True])
def test_jira_handoff_pins_old_refresh_before_disconnect_and_retires_old_claims(
    tmp_path: Path,
    connection_factory,
    monkeypatch: pytest.MonkeyPatch,
    near_expiry: bool,
) -> None:
    responses = [
        *_discovery_responses(),
        *_canary_responses(),
        *_discovery_responses(),
        *_canary_responses(),
    ]
    competing_claims = []
    old_versions = None

    def patch_hook(generation):
        if generation == "4":
            now = datetime.now(UTC)
            competing_claims.append(
                old_versions.claim_refresh(
                    1,
                    owner="queued-old-worker",
                    now=now,
                    lease_expires_at=now + timedelta(minutes=2),
                )
            )

    with mock_source(responses) as (origin, _requests):
        _config, store, _compose, binding, app, _sites, observed, _patches = _harness(
            tmp_path, connection_factory, monkeypatch, origin, patch_hook=patch_hook
        )
        old_versions = store.credential_version_store(
            source_key="jira", connector_installation_id="jira-acme", installation_generation=3
        )
        manager = app._current()[2]._credential_manager
        if near_expiry:
            manager._clock = FrozenClock(datetime(2030, 1, 1, 0, 59, tzinfo=UTC))
        now = manager._clock.now()
        assert old_versions.claim_refresh(
            1, owner="inflight-old-worker", now=now, lease_expires_at=now + timedelta(minutes=2)
        )
        original = binding.current_lifecycle().snapshot
        denied = _post(app, "/reconnect", [("csrf_token", "csrf-token"), ("generation", "3")])
        assert denied.status == 400
        assert (
            b"credential refresh could not complete"
            if near_expiry
            else b"credential handoff is pending"
        ) in denied.body
        assert binding.current_lifecycle().snapshot == original
        assert (
            store.latest_generation(connector_installation_id="jira-acme", minimum_generation=3)
            == 3
        )
        assert observed == []
        old_versions.release_refresh(1, owner="inflight-old-worker")
        manager._clock = SystemClock()
        assert (
            _post(app, "/reconnect", [("csrf_token", "csrf-token"), ("generation", "3")]).status
            == 303
        )
        assert competing_claims == [False]
        assert old_versions.active() is None
        now = datetime.now(UTC)
        assert not old_versions.claim_refresh(
            1, owner="late-old-worker", now=now, lease_expires_at=now + timedelta(minutes=2)
        )
        _finish(app, 4)
        assert binding.current_lifecycle().snapshot.state is SourceConnectionStateV1.ACTIVE


@pytest.mark.parametrize(
    "interruption", ["mounted_projection", "setup_after_custody", "lease_expired"]
)
def test_jira_handoff_pending_successor_recovers_own_projection_after_restart(
    tmp_path: Path,
    connection_factory,
    monkeypatch: pytest.MonkeyPatch,
    interruption: str,
) -> None:
    responses = [
        *_discovery_responses(),
        *_canary_responses(),
        *_discovery_responses(),
        *_canary_responses(),
    ]
    advanced = False

    class HandoffClock:
        @staticmethod
        def now(zone):
            return datetime.now(zone) + (timedelta(minutes=3) if advanced else timedelta())

    def patch_hook(generation):
        nonlocal advanced
        if interruption == "lease_expired" and generation == "4":
            advanced = True

    monkeypatch.setattr(runtime, "datetime", HandoffClock)
    with mock_source(responses) as (origin, _requests):
        _config, store, compose, binding, app, _sites, observed, patches = _harness(
            tmp_path, connection_factory, monkeypatch, origin, patch_hook=patch_hook
        )
        from fyralis.app.source_connection_lifecycle import SourceConnectionLifecycleV1

        original_record = SourceConnectionLifecycleV1.record_authorization_ready
        original_resolve = runtime.MountedKubernetesSourceCredentialResolverV1.resolve
        interrupted = True

        def record(self, *, installation_generation, secret_reference):
            if (
                interrupted
                and installation_generation == 4
                and interruption == "setup_after_custody"
            ):
                raise SourceCredentialProjectionPendingError("simulated exit after durable custody")
            return original_record(
                self,
                installation_generation=installation_generation,
                secret_reference=secret_reference,
            )

        def resolve(self, reference):
            if interrupted and "4" in patches and interruption == "mounted_projection":
                raise SourceCredentialProjectionPendingError("simulated mount projection lag")
            return original_resolve(self, reference)

        monkeypatch.setattr(SourceConnectionLifecycleV1, "record_authorization_ready", record)
        monkeypatch.setattr(runtime.MountedKubernetesSourceCredentialResolverV1, "resolve", resolve)
        denied = _post(app, "/reconnect", [("csrf_token", "csrf-token"), ("generation", "3")])
        assert denied.status == 400
        assert observed == []  # No provider review runs while pinned or before mount confirmation.
        old = store.credential_version_store(
            source_key="jira", connector_installation_id="jira-acme", installation_generation=3
        )
        assert (old.active() is not None) is (interruption == "lease_expired")
        with connection_factory() as connection:
            state = connection.execute(
                "SELECT state FROM connector_runtime.source_credential_versions "
                "WHERE installation_generation=4"
            ).fetchone()
            assert state == ("pending_projection",)
        expected_state = (
            SourceConnectionStateV1.SETUP
            if interruption == "setup_after_custody"
            else SourceConnectionStateV1.AUTHORIZATION_READY
        )
        assert binding.current_lifecycle().snapshot.state is expected_state
        interrupted = False
        binding, app = compose()
        assert (
            _post(app, "/review-grant", [("csrf_token", "csrf-token"), ("generation", "4")]).status
            == 303
        )
        _finish(app, 4)
        assert binding.current_lifecycle().snapshot.state is SourceConnectionStateV1.ACTIVE
        assert old.active() is None
