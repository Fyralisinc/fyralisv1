from __future__ import annotations

import base64
import hashlib
import json
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from typing import cast
from urllib.parse import parse_qs, urlencode, urlsplit

import pytest
from psycopg import Connection
from pydantic import SecretStr

from fyralis.app import source_onboarding_slack_notion_runtime as runtime
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceConnectionStateV1,
)
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_credential_versions import SourceCredentialVersionError
from fyralis.app.source_oauth_state import MemorySourceOAuthStateStoreV1
from fyralis.app.source_onboarding import TrialOnboardingError
from fyralis.app.source_onboarding_admin import SourceOnboardingAdminService
from fyralis.app.source_onboarding_admin_http import SourceOnboardingAdminHttpApp
from fyralis.app.trial_onboarding_oauth import SLACK_REQUIRED_USER_SCOPES, TrialOAuthError
from tests.connectors.test_source_http import mock_source


def configuration(
    tmp_path: Path, *, expected_slack_workspace_id: str | None = "T-ACME"
) -> runtime.SlackNotionSourceOnboardingRuntimeConfigV1:
    return runtime.SlackNotionSourceOnboardingRuntimeConfigV1.model_validate_json(
        json.dumps(
            {
                "installation_generation": 3,
                "canary_item_limit": 2,
                "expected_slack_workspace_id": expected_slack_workspace_id,
                "expected_notion_workspace_id": "workspace-1",
                "slack_client_id": "slack-client",
                "notion_client_id": "notion-client",
                "slack_client_secret_reference": {"variable_name": "SLACK_CLIENT_SECRET"},
                "slack_signing_secret_reference": {"variable_name": "SLACK_SIGNING_SECRET"},
                "notion_client_secret_reference": {"variable_name": "NOTION_CLIENT_SECRET"},
                "slack_token": {
                    "secret_namespace": "fyralis",
                    "secret_name": "slack-token",
                    "secret_mount_root": str(tmp_path / "slack"),
                },
                "notion_token": {
                    "secret_namespace": "fyralis",
                    "secret_name": "notion-token",
                    "secret_mount_root": str(tmp_path / "notion"),
                },
                "slack_signing_secret": {
                    "secret_namespace": "fyralis",
                    "secret_name": "slack-signing-secret",
                    "secret_mount_root": str(tmp_path / "slack-signing"),
                },
                "disabled_configuration_directory": str(tmp_path / "disabled"),
                "activation_directory": str(tmp_path / "active"),
                "slack_oldest_timestamp": "1.000000",
            }
        ),
        strict=True,
    )


class MemoryStore:
    """Serialize/restore lifecycle contracts across composition instances."""

    def __init__(self):
        self.rows = {}
        self.oauth_states = {}
        self.credential_versions = {}

    def oauth_state_store(self, **identity):
        key = tuple(sorted(identity.items()))
        return self.oauth_states.setdefault(key, MemorySourceOAuthStateStoreV1())

    def credential_version_store(self, **identity):
        key = tuple(sorted(identity.items()))
        return self.credential_versions.setdefault(key, MemoryCredentialVersions())

    def latest_generation(self, *, connector_installation_id, minimum_generation):
        return max(
            (
                generation
                for connector, generation in self.rows
                if connector == connector_installation_id
            ),
            default=minimum_generation,
        )

    def load(self, *, connector_installation_id, installation_generation):
        row = self.rows.get((connector_installation_id, installation_generation))
        if row is None:
            return None
        snapshot, receipts = row
        return SourceConnectionLifecycleV1.restore(
            snapshot=snapshot,
            receipts=receipts,
            commit_transition=self.commit_transition,
        )

    def load_single_with_prefix(self, *, connector_installation_prefix, installation_generation):
        matches = [
            connector_installation_id
            for connector_installation_id, generation in self.rows
            if generation == installation_generation
            and connector_installation_id.startswith(connector_installation_prefix)
        ]
        assert len(matches) <= 1
        if not matches:
            return None
        return self.load(
            connector_installation_id=matches[0],
            installation_generation=installation_generation,
        )

    def commit_transition(self, previous, replacement, receipt):
        key = (previous.connector_installation_id, previous.installation_generation)
        row = self.rows.get(key)
        assert row is None or row[0] == previous
        receipts = () if row is None else row[1]
        self.rows[key] = (replacement, (*receipts, receipt))


class MemoryCredentialVersions:
    def __init__(self):
        self.pending_digest = None
        self.version = 0

    def stage_projection(
        self,
        credential,
        *,
        now,
        provider_expires_at,
        expected_active_version=None,
        expected_refresh_owner=None,
    ):
        del now, provider_expires_at
        assert expected_active_version is None and expected_refresh_owner is None
        self.version += 1
        self.pending_digest = hashlib.sha256(credential.get_secret_value().encode()).hexdigest()
        return SimpleNamespace(credential_version=self.version)

    def confirm_mounted_projection(self, credential, *, now):
        del now
        digest = hashlib.sha256(credential.get_secret_value().encode()).hexdigest()
        if digest != self.pending_digest:
            raise SourceCredentialVersionError("projection digest does not match")
        return SimpleNamespace(credential_version=self.version)

    def require_reconnect(self, credential_version, *, now):
        del credential_version, now

    def active(self):
        return SimpleNamespace(credential_version=self.version)

    def pending(self):
        return None


def test_token_store_accepts_custody_before_projection_and_keeps_closed_reference(tmp_path):
    config = configuration(tmp_path)
    config.slack_token.secret_mount_root.mkdir()
    calls = []
    store = runtime.KubernetesSlackNotionTokenStoreV1(
        configuration=config,
        patch_secret=lambda **values: calls.append(values),
    )
    bundle = SecretStr(
        '{"access_token":"new-token","expires_at":"2026-11-09T00:00:00Z",'
        '"expires_in":43200,"issued_at":"2026-11-08T12:00:00Z",'
        '"refresh_token":"refresh","schema_version":'
        '"slack-oauth-user-token-bundle-v1","token_type":"Bearer"}'
    )
    store.put(runtime.SLACK_TOKEN_VARIABLE, bundle)
    (tmp_path / "slack" / "credential").write_text(bundle.get_secret_value())
    assert calls[0]["target"] == config.slack_token.target()
    assert store.resolve(runtime.SLACK_TOKEN_VARIABLE).get_secret_value() == "new-token"
    with pytest.raises(TrialOAuthError):
        store.put("UNCONFIGURED", SecretStr("token"))
    assert len(calls) == 1


def test_token_store_binds_provider_discovered_slack_workspace_before_custody(tmp_path):
    config = configuration(tmp_path, expected_slack_workspace_id=None)
    calls = []
    store = runtime.KubernetesSlackNotionTokenStoreV1(
        configuration=config,
        patch_secret=lambda **values: calls.append(values),
    )
    bundle = SecretStr(
        '{"access_token":"new-token","expires_at":"2026-11-09T00:00:00Z",'
        '"expires_in":43200,"issued_at":"2026-11-08T12:00:00Z",'
        '"refresh_token":"refresh","schema_version":'
        '"slack-oauth-user-token-bundle-v1","token_type":"Bearer"}'
    )

    with pytest.raises(TrialOAuthError, match="not bound"):
        store.put(runtime.SLACK_TOKEN_VARIABLE, bundle)
    store.bind_installation("slack", "T-DISCOVERED")
    store.put(runtime.SLACK_TOKEN_VARIABLE, bundle)
    assert store.installation_id("slack") == "trial-slack-T-DISCOVERED"
    assert len(calls) == 1

    with pytest.raises(TrialOAuthError, match="does not match"):
        store.bind_installation("slack", "T-OTHER")


@pytest.mark.parametrize(
    "change",
    [
        {"slack_api_origin": "https://untrusted.invalid"},
        {"expected_slack_workspace_id": ""},
        {"installation_generation": "3"},
        {"activation_directory": "relative"},
    ],
)
def test_strict_config_rejects_widening_and_coercion(tmp_path, change):
    values = configuration(tmp_path).model_dump(mode="json")
    with pytest.raises(ValueError):
        runtime.SlackNotionSourceOnboardingRuntimeConfigV1.model_validate_json(
            json.dumps({**values, **change}),
            strict=True,
        )


def test_config_rejects_overlapping_files_and_setup_opens_without_app_secrets(tmp_path):
    config = configuration(tmp_path)
    values = config.model_dump(mode="json")
    for change in (
        {"activation_directory": values["disabled_configuration_directory"]},
        {"notion_token": values["slack_token"]},
        {"expected_slack_workspace_id": " "},
    ):
        with pytest.raises(ValueError):
            runtime.SlackNotionSourceOnboardingRuntimeConfigV1.model_validate_json(
                json.dumps({**values, **change}),
                strict=True,
            )
    for name in ("slack", "notion"):
        (tmp_path / name).mkdir()
    patches = []
    composed = runtime.SlackNotionSourceOnboardingRuntimeV1(
        config,
        tenant_id="tenant-acme",
        origin="https://localhost:8790",
        environment={},
        store=cast(PostgresSourceConnectionStoreV1, MemoryStore()),
        patch_secret=lambda **values: patches.append(values),
    )
    page = composed.mounted_apps["slack"].handle("GET", "/", {}, b"", csrf_token="csrf")
    assert page.status == 200
    assert b"SLACK_SIGNING_SECRET" in page.body
    assert b"fyralis/slack-signing-secret" in page.body
    assert b"https://localhost:8790/oauth/slack/callback" in page.body
    assert b"loopback" in page.body
    assert patches == []


def provider_responses(provider):
    if provider == "slack":
        exchange = {
            "ok": True,
            "team": {"id": "T-ACME"},
            "authed_user": {
                "id": "U-ADMIN",
                "scope": ",".join(SLACK_REQUIRED_USER_SCOPES),
                "access_token": "synthetic-token",
                "refresh_token": "synthetic-refresh-token",
                "expires_in": 43200,
            },
        }
        discovery = [
            {"ok": True, "team_id": "T-ACME", "user_id": "U-ADMIN"},
            {
                "ok": True,
                "channels": [{"id": "C-ONE", "name": "general", "is_member": True}],
                "response_metadata": {"next_cursor": ""},
            },
        ]
        probe = [
            discovery[0],
            {"ok": True, "channel": {"id": "C-ONE"}},
            {"ok": True, "messages": [], "has_more": False},
        ]
        resource = "C-ONE"
    else:
        exchange = {
            "access_token": "synthetic-token",
            "refresh_token": "synthetic-refresh-token",
            "token_type": "bearer",
            "workspace_id": "workspace-1",
            "bot_id": "bot-authorized-notion",
        }
        resource = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
        discovery = [
            {
                "object": "user",
                "type": "bot",
                "id": "bot-authorized-notion",
                "bot": {"owner": {"type": "user"}, "workspace_name": "Acme"},
            },
            {
                "object": "list",
                "results": [
                    {
                        "object": "page",
                        "id": resource,
                        "url": "https://example.invalid/page",
                        "parent": {"type": "workspace", "workspace": True},
                        "properties": {"title": {"type": "title", "title": []}},
                    }
                ],
                "has_more": False,
                "next_cursor": None,
            },
        ]
        probe = [
            discovery[0],
            {
                "id": resource,
                "created_time": "2026-01-01T00:00:00Z",
                "last_edited_time": "2026-01-02T00:00:00Z",
                "properties": {},
            },
            {"results": [], "has_more": False, "next_cursor": None},
        ]
    return exchange, discovery, probe, resource


@pytest.mark.parametrize(
    ("provider", "malformed_canary"), [("slack", False), ("slack", True), ("notion", False)]
)
def test_concrete_oauth_custody_canary_activation_and_exact_restart(
    tmp_path,
    monkeypatch,
    provider,
    malformed_canary,
):
    config = configuration(tmp_path)
    if provider == "slack":
        config = config.model_copy(update={"expected_slack_workspace_id": None})
    if provider == "notion":
        config = config.model_copy(update={"expected_notion_workspace_id": None})
    for name in ("slack", "notion"):
        (tmp_path / name).mkdir()
    exchange, discovery, probe, resource = provider_responses(provider)
    mistaken_probe = []
    if malformed_canary:
        mistaken_probe = [
            *probe[:-1],
            {
                "ok": True,
                "messages": [{"ts": "1900000000.0", "text": "Mistaken work", "edited": "invalid"}],
                "has_more": False,
            },
        ]
        probe[-1] = {
            "ok": True,
            "messages": [
                {"ts": "1900000000.0", "user": "U-ADMIN", "text": "Corrected work sample"}
            ],
            "has_more": False,
        }
    responses = [
        (200, {}, json.dumps(value).encode())
        for value in [
            exchange,
            *discovery,
            *(discovery if provider == "slack" else []),
            *mistaken_probe,
            *probe,
            *discovery,
            *discovery,
        ]
    ]
    responses.append(
        (
            200,
            {},
            b'{"ok":true}' if provider == "slack" else b'{"request_id":"synthetic-revoke-receipt"}',
        )
    )
    saved = MemoryStore()
    patches = []
    environment = {"SLACK_CLIENT_SECRET": "client-secret"}
    if provider == "notion":
        environment["NOTION_CLIENT_SECRET"] = "client-secret"

    def patch(*, target, merge_patch):
        if target.secret_name == "slack-signing-secret":
            return
        patches.append(target)
        token = base64.b64decode(json.loads(merge_patch)["data"]["credential"])
        (tmp_path / target.secret_name.removesuffix("-token") / "credential").write_bytes(token)

    with mock_source(responses) as (base_url, requests):
        original = runtime.SlackNotionSourceOnboardingRuntimeConfigV1.oauth_settings

        def local_settings(self, origin):
            return original(self, origin).model_copy(
                update={
                    "slack_api_origin": base_url,
                    "notion_api_origin": base_url,
                }
            )

        monkeypatch.setattr(
            runtime.SlackNotionSourceOnboardingRuntimeConfigV1, "oauth_settings", local_settings
        )

        def compose():
            return runtime.SlackNotionSourceOnboardingRuntimeV1(
                config,
                tenant_id="tenant-acme",
                origin="https://fyralis.example",
                environment=environment,
                store=cast(PostgresSourceConnectionStoreV1, saved),
                patch_secret=patch,
            )

        composed = compose()
        lifecycle = composed.bindings[provider].lifecycle
        assert lifecycle.snapshot.state is SourceConnectionStateV1.SETUP
        start = composed.bridge.begin_oauth(provider, installation_generation=3)
        state = parse_qs(urlsplit(start).query)["state"][0]
        # The administrator may return after a pod restart; authorization state must
        # remain consumable exactly once across composition instances.
        composed = compose()
        lifecycle = composed.bindings[provider].lifecycle
        composed.bridge.complete_oauth(
            provider, installation_generation=3, state=state, code="code"
        )
        assert lifecycle.snapshot.state is SourceConnectionStateV1.AUTHORIZATION_READY
        composed = compose()
        lifecycle = composed.bindings[provider].lifecycle
        composed.bridge.verify_authority(provider, installation_generation=3)
        assert lifecycle.snapshot.state is SourceConnectionStateV1.AUTHORITY_VERIFIED
        with pytest.raises(TrialOAuthError):
            # One-use OAuth state rejects replay before a token can be replaced.
            composed.bridge._service.complete(provider, state=state, code="code")
        if provider == "slack":
            composed.bridge.save_slack_selection(
                installation_generation=3,
                conversation_ids=frozenset({resource}),
            )
        else:
            composed.bridge.save_notion_selection(
                installation_generation=3,
                page_ids=frozenset({resource}),
                page_compartments={resource: frozenset()},
            )

        def post(path):
            return composed.mounted_apps[provider].handle(
                "POST",
                path,
                {
                    "origin": "https://fyralis.example",
                    "content-type": "application/x-www-form-urlencoded",
                },
                urlencode({"csrf_token": "csrf", "generation": "3"}).encode(),
                csrf_token="csrf",
            )

        if provider == "slack":
            denied = post("/canary")
            assert denied.status == 400
            assert b"Signing Secret" in denied.body
            assert b"SLACK_SIGNING_SECRET" in denied.body
            assert b"restart" in denied.body
            assert lifecycle.snapshot.state is SourceConnectionStateV1.SCOPE_SELECTED
            assert not (tmp_path / "active" / "slack-installation.json").exists()
            # Explicit operator correction and runtime restart retain the reviewed scope.
            environment["SLACK_SIGNING_SECRET"] = "signing-secret"
            composed = compose()
            lifecycle = composed.bindings[provider].lifecycle
        if malformed_canary:
            from fyralis.connectors.runtime import TrialFileCustody

            selected = lifecycle.snapshot
            denied = post("/canary")
            assert denied.status == 400
            assert b"Run bounded canary" in denied.body
            assert lifecycle.snapshot == selected
            assert selected.state is SourceConnectionStateV1.SCOPE_SELECTED
            assert not (tmp_path / "active" / "slack-installation.json").exists()
            attempts = list(config.disabled_configuration_directory.glob("slack-canary-g3-*"))
            assert len(attempts) == 1
            assert not TrialFileCustody(attempts[0]).is_sealed()
        assert post("/canary").status == 303
        assert lifecycle.snapshot.state is SourceConnectionStateV1.CANARY_PASSED
        if malformed_canary:
            assert lifecycle.snapshot.canary_item_count == 1
            attempts = list(config.disabled_configuration_directory.glob("slack-canary-g3-*"))
            assert len(attempts) == 2
            assert sum(TrialFileCustody(path).is_sealed() for path in attempts) == 1
        composed.bridge.mark_ready(provider, installation_generation=3)
        if provider == "slack":
            del environment["SLACK_SIGNING_SECRET"]
            denied = post("/activate")
            assert denied.status == 400
            assert b"Signing Secret" in denied.body
            assert lifecycle.snapshot.state is SourceConnectionStateV1.READY
            assert not (tmp_path / "active" / "slack-installation.json").exists()
            environment["SLACK_SIGNING_SECRET"] = "signing-secret"
        assert post("/activate").status == 303
        assert lifecycle.snapshot.state is SourceConnectionStateV1.ACTIVE
        assert compose().bindings[provider].lifecycle.snapshot == lifecycle.snapshot
        active = tmp_path / "active" / f"{provider}-installation.json"
        changed = json.loads(active.read_text())
        changed["enabled"] = False
        active.write_text(json.dumps(changed))
        with pytest.raises(TrialOnboardingError, match="validation"):
            compose()
        composed.bridge.disconnect(provider, installation_generation=3)
        assert lifecycle.snapshot.state is SourceConnectionStateV1.DISCONNECTED
        retired = json.loads((tmp_path / provider / "credential").read_text())
        assert retired["access_token"].startswith("revoked-")
        assert retired["refresh_token"].startswith("revoked-")
        assert (
            compose().bindings[provider].lifecycle.snapshot.state
            is SourceConnectionStateV1.DISCONNECTED
        )
    assert len(patches) == 2
    assert len(requests) == (13 if provider == "slack" else 11) + (3 if malformed_canary else 0)
    assert "synthetic-token" not in repr(saved.rows)
    assert "client-secret" not in repr(saved.rows)


def test_callback_succeeds_before_projection_and_verification_is_retryable(tmp_path, monkeypatch):
    config = configuration(tmp_path)
    for name in ("slack", "notion"):
        (tmp_path / name).mkdir()
    exchange, _, _, _ = provider_responses("slack")
    with mock_source([(200, {}, json.dumps(exchange).encode())]) as (base_url, requests):
        original = runtime.SlackNotionSourceOnboardingRuntimeConfigV1.oauth_settings
        monkeypatch.setattr(
            runtime.SlackNotionSourceOnboardingRuntimeConfigV1,
            "oauth_settings",
            lambda self, origin: original(self, origin).model_copy(
                update={"slack_api_origin": base_url}
            ),
        )
        saved = MemoryStore()
        composed = runtime.SlackNotionSourceOnboardingRuntimeV1(
            config,
            tenant_id="tenant-acme",
            origin="https://fyralis.example",
            environment={
                "SLACK_CLIENT_SECRET": "client-secret",
                "SLACK_SIGNING_SECRET": "signing-secret",
                "NOTION_CLIENT_SECRET": "client-secret",
            },
            store=cast(PostgresSourceConnectionStoreV1, saved),
            patch_secret=lambda **_: None,
        )
        hub = SourceOnboardingAdminHttpApp(
            SourceOnboardingAdminService(bindings=composed.bindings),
            bootstrap_token=SecretStr("bootstrap-secret"),
            origin="https://fyralis.example",
            secure_cookie=True,
            mounted_apps=composed.mounted_apps,
        )
        url = composed.bridge.begin_oauth("slack", installation_generation=3)
        state = parse_qs(urlsplit(url).query)["state"][0]
        result = hub.handle("GET", f"/oauth/slack/callback?state={state}&code=code", {}, b"")
        assert result.status == 303
        assert (
            composed.bindings["slack"].lifecycle.snapshot.state
            is SourceConnectionStateV1.AUTHORIZATION_READY
        )
        verification = composed.mounted_apps["slack"].handle(
            "POST",
            "/verify",
            {
                "origin": "https://fyralis.example",
                "content-type": "application/x-www-form-urlencoded",
            },
            b"csrf_token=csrf&generation=3",
            csrf_token="csrf",
        )
        assert verification.status in {400, 409}
        assert (
            composed.bindings["slack"].lifecycle.snapshot.state
            is SourceConnectionStateV1.AUTHORIZATION_READY
        )
        assert saved.rows != {}
        assert len(requests) == 1


def test_factory_resumes_partial_authorization_commit_without_duplicate_receipt():
    from fyralis.app.source_connection_lifecycle import SourceSecretReferenceV1
    from fyralis.app.source_onboarding_slack_notion import SlackNotionSourceOnboardingBridgeV1
    from fyralis.app.trial_onboarding import TrialOnboardingService
    from tests.app.test_source_onboarding_slack_notion import StubTrialOnboardingService

    saved = MemoryStore()
    failed = False

    def commit(previous, replacement, receipt):
        nonlocal failed
        if receipt.sequence == 2 and not failed:
            failed = True
            raise RuntimeError("simulated database outage")
        saved.commit_transition(previous, replacement, receipt)

    lifecycle = SourceConnectionLifecycleV1(
        connector_installation_id="trial-slack-T-ACME",
        installation_generation=3,
        canary_item_limit=2,
        commit_transition=commit,
    )
    reference = SourceSecretReferenceV1(secret_id="secret://configured/slack")

    def bridge(current):
        return SlackNotionSourceOnboardingBridgeV1(
            cast(TrialOnboardingService, StubTrialOnboardingService()),
            installation_generation=3,
            canary_item_limit=2,
            slack_secret_reference=reference,
            notion_secret_reference=reference,
            create_lifecycle=lambda _: current,
        )

    first = bridge(lifecycle)
    first.complete_oauth("slack", installation_generation=3, state="state", code="code")
    with pytest.raises(RuntimeError, match="outage"):
        first.verify_authority("slack", installation_generation=3)
    assert lifecycle.snapshot.state is SourceConnectionStateV1.AUTHORIZATION_READY
    restored = saved.load(connector_installation_id="trial-slack-T-ACME", installation_generation=3)
    second = bridge(restored)
    second.attach_authorization_pending("slack", lifecycle=restored)
    second.verify_authority("slack", installation_generation=3)
    assert restored.snapshot.state is SourceConnectionStateV1.AUTHORITY_VERIFIED
    assert len(saved.rows[("trial-slack-T-ACME", 3)][1]) == 2


@pytest.mark.postgres
def test_postgres_callback_restart_confirms_projection_without_storing_slack_tokens(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
) -> None:
    config = configuration(tmp_path)
    for name in ("slack", "notion"):
        (tmp_path / name).mkdir()
    exchange, discovery, _, _ = provider_responses("slack")
    with mock_source(
        [(200, {}, json.dumps(value).encode()) for value in (exchange, *discovery)]
    ) as (base_url, requests):
        original = runtime.SlackNotionSourceOnboardingRuntimeConfigV1.oauth_settings
        monkeypatch.setattr(
            runtime.SlackNotionSourceOnboardingRuntimeConfigV1,
            "oauth_settings",
            lambda self, origin: original(self, origin).model_copy(
                update={"slack_api_origin": base_url}
            ),
        )
        store = PostgresSourceConnectionStoreV1(
            connection_factory, tenant_id="tenant-slack-postgres"
        )

        staged_credentials = []

        def patch(*, target, merge_patch):
            if target.secret_name == "slack-signing-secret":
                return
            credential = base64.b64decode(json.loads(merge_patch)["data"]["credential"])
            staged_credentials.append(credential)

        def compose() -> runtime.SlackNotionSourceOnboardingRuntimeV1:
            return runtime.SlackNotionSourceOnboardingRuntimeV1(
                config,
                tenant_id="tenant-slack-postgres",
                origin="https://fyralis.example",
                environment={
                    "SLACK_CLIENT_SECRET": "client-secret",
                    "SLACK_SIGNING_SECRET": "signing-secret",
                    "NOTION_CLIENT_SECRET": "client-secret",
                },
                store=store,
                patch_secret=patch,
            )

        first = compose()
        authorization = first.bridge.begin_oauth("slack", installation_generation=3)
        state = parse_qs(urlsplit(authorization).query)["state"][0]
        callback = first.mounted_apps["slack"].handle(
            "GET", f"/oauth/callback?state={state}&code=code", {}, b"", csrf_token=""
        )
        assert callback.status == 303
        assert (
            first.bindings["slack"].lifecycle.snapshot.state
            is SourceConnectionStateV1.AUTHORIZATION_READY
        )

        restarted = compose()
        mounted = restarted.mounted_apps["slack"]

        def verify():
            return mounted.handle(
                "POST",
                "/verify",
                {
                    "origin": "https://fyralis.example",
                    "content-type": "application/x-www-form-urlencoded",
                },
                b"csrf_token=csrf&generation=3",
                csrf_token="csrf",
            )

        pending = verify()
        assert pending.status == 409
        assert b"do not authorize again" in pending.body
        assert b'action="/sources/slack/setup/verify"' in pending.body
        assert b'name="csrf_token" value="csrf"' in pending.body
        assert b"/setup/oauth/start" not in pending.body
        assert len(requests) == 1 and len(staged_credentials) == 1
        with connection_factory() as connection:
            assert connection.execute(
                "SELECT credential_version, state "
                "FROM connector_runtime.source_credential_versions "
                "WHERE tenant_id = 'tenant-slack-postgres'"
            ).fetchall() == [(1, "pending_projection")]
        # Kubelet eventually projects the already-staged bytes; retry the exact form.
        (tmp_path / "slack" / "credential").write_bytes(staged_credentials[0])
        assert verify().status == 303
        assert len(requests) == 3 and len(staged_credentials) == 1
        assert sum(path == "/api/oauth.v2.access" for path, _ in requests) == 1
        assert (
            restarted.bindings["slack"].lifecycle.snapshot.state
            is SourceConnectionStateV1.AUTHORITY_VERIFIED
        )

    with connection_factory() as connection:
        persisted = connection.execute(
            """
            SELECT snapshots.snapshot, versions.credential_digest, versions.state
            FROM connector_runtime.source_connection_snapshots AS snapshots
            JOIN connector_runtime.source_credential_versions AS versions
              USING (tenant_id, connector_installation_id, installation_generation)
            WHERE snapshots.tenant_id = 'tenant-slack-postgres'
              AND versions.source_key = 'slack'
            """
        ).fetchone()
    assert persisted is not None
    assert persisted[2] == "active"
    serialized = json.dumps(persisted[0]) + str(persisted[1])
    assert "synthetic-token" not in serialized
    assert "synthetic-refresh-token" not in serialized


@pytest.mark.postgres
@pytest.mark.parametrize("credential_denial", [None, "invalid_auth", "token_revoked"])
def test_slack_native_successor_fences_old_grant_and_completes_after_workspace_correction(
    tmp_path, monkeypatch, credential_denial
):
    """Exact nonowner HTTP custody survives restart; reconnect never uninstalls the app."""
    from datetime import UTC, datetime, timedelta

    import psycopg

    from fyralis.app.database_access import bind_tenant_session
    from tests.deployment.test_database_access_postgres import _disposable_database

    config = configuration(tmp_path, expected_slack_workspace_id=None)
    for name in ("slack", "notion"):
        (tmp_path / name).mkdir()
    exchange, discovery, probe, resource = provider_responses("slack")
    queue = []

    def enqueue(*values):
        queue.extend((200, {}, json.dumps(value).encode()) for value in values)

    with _disposable_database() as (dsn, roles, passwords), mock_source(queue) as (url, requests):

        def connect():
            connection = psycopg.connect(
                dsn, user=roles["source-runtime"], password=passwords["source-runtime"]
            )
            bind_tenant_session(connection, "tenant-slack-successor")
            return connection

        with connect() as connection:
            assert connection.execute("SELECT current_user").fetchone() == (
                roles["source-runtime"],
            )
        store = PostgresSourceConnectionStoreV1(connect, tenant_id="tenant-slack-successor")
        original = runtime.SlackNotionSourceOnboardingRuntimeConfigV1.oauth_settings
        monkeypatch.setattr(
            runtime.SlackNotionSourceOnboardingRuntimeConfigV1,
            "oauth_settings",
            lambda self, origin: original(self, origin).model_copy(
                update={"slack_api_origin": url}
            ),
        )
        patches = []

        def patch(*, target, merge_patch):
            if target.secret_name == "slack-token":
                patches.append(merge_patch)
                (tmp_path / "slack" / "credential").write_bytes(
                    base64.b64decode(json.loads(merge_patch)["data"]["credential"])
                )

        def compose():
            return runtime.SlackNotionSourceOnboardingRuntimeV1(
                config,
                tenant_id="tenant-slack-successor",
                origin="https://fyralis.example",
                environment={
                    "SLACK_CLIENT_SECRET": "client-secret",
                    "SLACK_SIGNING_SECRET": "signing",
                },
                store=store,
                patch_secret=patch,
            )

        composed = compose()

        def post(path, generation, **extra):
            return composed.mounted_apps["slack"].handle(
                "POST",
                path,
                {
                    "origin": "https://fyralis.example",
                    "content-type": "application/x-www-form-urlencoded",
                },
                urlencode({"csrf_token": "csrf", "generation": str(generation), **extra}).encode(),
                csrf_token="csrf",
            )

        def begin():
            response = composed.mounted_apps["slack"].handle(
                "GET", "/oauth/start", {}, b"", csrf_token="csrf"
            )
            assert response.status == 303
            return parse_qs(urlsplit(response.headers["Location"]).query)["state"][0]

        def callback(state):
            return composed.mounted_apps["slack"].handle(
                "GET", f"/oauth/callback?state={state}&code=code", {}, b"", csrf_token=""
            )

        def approve(generation):
            enqueue(*discovery)
            assert post("/verify", generation).status == 303
            assert post("/selection", generation, resource_id=resource).status == 303
            enqueue(*probe)
            assert post("/canary", generation).status == 303
            assert post("/ready", generation).status == 303
            assert post("/activate", generation).status == 303

        enqueue(exchange)
        assert callback(begin()).status == 303
        approve(3)
        old_bridge = composed.bridge
        if credential_denial is not None:
            enqueue(
                {"ok": False, "error": credential_denial, "detail": "never-render-private-body"}
            )
            queue.append((400, {}, b'{"error":"invalid_grant"}'))
            composed = compose()
            assert (
                composed.bindings["slack"].current_lifecycle().snapshot.state
                is SourceConnectionStateV1.ACTION_REQUIRED
            )
            seen = len(requests)
            for _ in range(2):
                page = composed.mounted_apps["slack"].handle("GET", "/", {}, b"", csrf_token="csrf")
                assert page.status == 200 and b"Start reviewed reconnect" in page.body
                assert b"never-render-private-body" not in page.body
            composed = compose()
            assert len(requests) == seen
        old_active = (config.activation_directory / "slack-installation.json").read_bytes()
        old_approved = (
            config.disabled_configuration_directory / "slack-installation.json"
        ).read_bytes()
        old_receipts = store.load(
            connector_installation_id="trial-slack-T-ACME", installation_generation=3
        ).receipts
        before = len(requests), len(patches)
        versions = store.credential_version_store(
            source_key="slack",
            connector_installation_id="trial-slack-T-ACME",
            installation_generation=3,
        )
        if credential_denial is None:
            active = versions.active()
            now = datetime.now(UTC)
            assert versions.claim_refresh(
                active.credential_version,
                owner="source-runtime-test-worker",
                now=now,
                lease_expires_at=now + timedelta(minutes=1),
            )
            blocked = post("/reconnect", 3)
            assert blocked.status == 400 and b"in flight" in blocked.body
            assert (len(requests), len(patches)) == before
            versions.release_refresh(active.credential_version, owner="source-runtime-test-worker")
            versions.stage_projection(
                SecretStr(
                    (tmp_path / "slack" / "credential")
                    .read_text()
                    .replace("synthetic-token", "pending-unprojected")
                ),
                now=now,
                provider_expires_at=now + timedelta(hours=1),
            )
        else:
            assert versions.active() is None and versions.pending() is None
        assert post("/reconnect", 3).status == 303
        assert (len(requests), len(patches)) == before
        prior = store.load(
            connector_installation_id="trial-slack-T-ACME", installation_generation=3
        )
        assert prior.snapshot.state is SourceConnectionStateV1.DISCONNECTED
        assert prior.receipts[:-1] == old_receipts
        assert (
            store.credential_version_store(
                source_key="slack",
                connector_installation_id="trial-slack-T-ACME",
                installation_generation=3,
            ).active()
            is None
        )
        assert versions.pending() is None
        assert composed.bindings["slack"].current_lifecycle().snapshot.installation_generation == 4
        assert (
            composed.bindings["slack"].current_lifecycle().snapshot.state
            is SourceConnectionStateV1.SETUP
        )
        assert post("/activate", 3).status == 400
        with pytest.raises(TrialOnboardingError, match="stale"):
            old_bridge.begin_oauth("slack", installation_generation=3)
        with pytest.raises(TrialOnboardingError, match="stale"):
            old_bridge.verify_authority("slack", installation_generation=3)
        for action in (
            old_bridge.run_canary,
            old_bridge.mark_ready,
            old_bridge.activate,
            old_bridge.disconnect,
        ):
            with pytest.raises(TrialOnboardingError, match="stale"):
                action("slack", installation_generation=3)
        with pytest.raises(TrialOnboardingError, match="stale"):
            old_bridge.complete_oauth(
                "slack", installation_generation=3, state="stale", code="stale"
            )
        with pytest.raises(TrialOnboardingError, match="stale"):
            old_bridge.save_slack_selection(
                installation_generation=3, conversation_ids=frozenset({resource})
            )
        with pytest.raises(TrialOnboardingError, match="stale"):
            old_bridge._service._secrets.resolve("FYRALIS_COMPANY_SLACK_USER_TOKEN")
        with pytest.raises(TrialOnboardingError, match="stale"):
            old_bridge._service._credential_refresh["slack"]()
        assert (len(requests), len(patches)) == before
        # Floor configured no workspace, but successor still pins the original discovered realm.
        wrong = dict(exchange, team={"id": "T-OTHER"})
        enqueue(wrong)
        mistaken = begin()
        assert callback(mistaken).status == 400
        assert len(patches) == 1
        assert callback(mistaken).status == 400
        assert len(patches) == 1
        enqueue(exchange)
        corrected = begin()
        composed = compose()  # Fresh one-use state is durable across a native runtime restart.
        assert callback(corrected).status == 303
        assert post("/activate", 4).status == 400
        assert len(patches) == 2
        approve(4)
        effective = runtime.slack_runtime_generation_v1(config, 4)
        assert effective.activation_directory == config.activation_directory / "generation-4"
        assert (effective.activation_directory / "slack-installation.json").exists()
        assert (config.activation_directory / "slack-installation.json").read_bytes() == old_active
        assert (
            config.disabled_configuration_directory / "slack-installation.json"
        ).read_bytes() == old_approved
        enqueue(*discovery)
        composed = compose()
        assert (
            composed.bindings["slack"].current_lifecycle().snapshot.state
            is SourceConnectionStateV1.ACTIVE
        )
        assert composed.bindings["slack"].current_lifecycle().snapshot.installation_generation == 4
        assert composed.bindings["notion"].current_lifecycle().snapshot.installation_generation == 3
        assert not queue
        assert all("apps.uninstall" not in path for path, _ in requests)
