import json
from pathlib import Path
from typing import cast
from urllib.parse import parse_qs, urlencode, urlsplit

import pytest
from pydantic import SecretStr

from fyralis.app.source_connection_lifecycle import (
    SourceConnectionStateV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_onboarding import TrialOnboardingError
from fyralis.app.source_onboarding_admin_http import (
    SourceCardView,
    SourceDetailView,
    SourceOnboardingAdminHttpApp,
)
from fyralis.app.source_onboarding_slack_notion import SlackNotionSourceOnboardingBridgeV1
from fyralis.app.source_onboarding_slack_notion_http import SlackNotionSourceOnboardingHttpApp
from fyralis.app.trial_onboarding import (
    TrialOnboardingSaveResultV1,
    TrialOnboardingService,
    TrialOnboardingSnapshotV1,
)
from fyralis.app.trial_onboarding_oauth import (
    TrialOAuthConnectionV1,
    TrialOAuthError,
    TrialOAuthProvider,
)
from fyralis.connectors.notion import NotionDiscoveredPageV1, NotionDiscoveryResultV1
from fyralis.connectors.slack import SlackDiscoveredConversationV1, SlackDiscoveryResultV1


class StubService:
    def __init__(self) -> None:
        self.current = TrialOnboardingSnapshotV1()
        self.calls: list[tuple[object, ...]] = []

    def begin(self, provider: TrialOAuthProvider) -> str:
        self.calls.append(("begin", provider))
        return f"https://provider.example/authorize/{provider}"

    def complete_authorization(
        self, provider: TrialOAuthProvider, *, state: str, code: str
    ) -> TrialOAuthConnectionV1:
        self.calls.append(("complete", provider, state, code))
        return TrialOAuthConnectionV1(
            provider=provider,
            external_installation_id=("T-ACME" if provider == "slack" else "workspace-1"),
            external_user_id="U-ADMIN" if provider == "slack" else None,
            workspace_name="Acme",
            token_variable_name="TOKEN",
            granted_scopes=(),
        )

    def verify_authority(
        self, provider: TrialOAuthProvider, expected_workspace_identity: str
    ) -> TrialOnboardingSnapshotV1:
        self.calls.append(("verify", provider, expected_workspace_identity))
        if provider == "slack":
            update = {
                "slack": SlackDiscoveryResultV1(
                    workspace_id="T-ACME",
                    workspace_name="Acme",
                    authorizing_user_id="U-ADMIN",
                    conversations=(
                        SlackDiscoveredConversationV1(
                            conversation_id="C-GENERAL",
                            display_name="general",
                            kind="public_channel",
                            is_member=True,
                        ),
                    ),
                )
            }
        else:
            update = {
                "notion": NotionDiscoveryResultV1(
                    workspace_identity="workspace-1",
                    workspace_name="Acme docs",
                    pages=(
                        NotionDiscoveredPageV1(
                            page_id="aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
                            display_name="Roadmap",
                            url="https://notion.example/roadmap",
                        ),
                    ),
                )
            }
        self.current = self.current.model_copy(update=update)
        return self.current

    def deny(self, provider: TrialOAuthProvider, *, state: str, error: str) -> None:
        self.calls.append(("deny", provider, state, error))

    def snapshot(self) -> TrialOnboardingSnapshotV1:
        return self.current

    def save_selection(
        self,
        *,
        slack_conversation_ids: frozenset[str],
        notion_page_ids: frozenset[str],
    ) -> TrialOnboardingSaveResultV1:
        self.calls.append(("save", slack_conversation_ids, notion_page_ids))
        if slack_conversation_ids == frozenset({"C-GENERAL"}):
            return TrialOnboardingSaveResultV1(
                slack_configuration_path=Path("/private/slack-installation.json")
            )
        if notion_page_ids == frozenset({"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"}):
            return TrialOnboardingSaveResultV1(
                notion_configuration_path=Path("/private/notion-installation.json")
            )
        raise TrialOnboardingError("selection is outside discovered scope")


class Controller:
    def list_sources(self) -> tuple[SourceCardView, ...]:
        return (SourceCardView(key="slack", name="Slack", status="needs setup"),)

    def get_source(self, source_key: str) -> SourceDetailView | None:
        if source_key != "slack":
            return None
        return SourceDetailView(
            key="slack",
            name="Slack",
            status="needs setup",
            prerequisites=(),
            current_step="Authorize",
            next_action="Select scope",
            generation=7,
        )

    def apply_action(self, *, source_key: str, generation: int, action: str) -> None:
        del source_key, generation, action


def _bridge(service: StubService) -> SlackNotionSourceOnboardingBridgeV1:
    return SlackNotionSourceOnboardingBridgeV1(
        cast(TrialOnboardingService, service),
        installation_generation=7,
        canary_item_limit=10,
        slack_secret_reference=SourceSecretReferenceV1(
            secret_id="trial-vault://oauth/slack-user-token"
        ),
        notion_secret_reference=SourceSecretReferenceV1(
            secret_id="trial-vault://oauth/notion-access-token"
        ),
    )


def _login(app: SourceOnboardingAdminHttpApp) -> str:
    response = app.handle(
        "POST",
        "/session",
        {"Content-Type": "application/x-www-form-urlencoded"},
        b"token=bootstrap-secret",
    )
    assert response.status == 303
    return response.headers["Set-Cookie"].split(";", 1)[0]


@pytest.mark.parametrize("failure", [TrialOAuthError, RuntimeError])
def test_unknown_slack_callback_failure_never_invents_scope_diagnosis_or_renders_details(failure):
    class MissingScopeService(StubService):
        def complete_authorization(
            self, provider: TrialOAuthProvider, *, state: str, code: str
        ) -> TrialOAuthConnectionV1:
            raise failure("synthetic-private-provider-response xoxp-private refresh-secret")

    mounted = SlackNotionSourceOnboardingHttpApp(
        _bridge(MissingScopeService()), provider="slack", installation_generation=7
    )
    response = mounted.handle(
        "GET",
        "/oauth/callback?state=state-slack&code=code-slack",
        {},
        b"",
        csrf_token="csrf",
    )
    assert response.status == 400
    assert b"exchange_failed" in response.body
    assert b"files:read" not in response.body
    assert b"start a new authorization" in response.body
    assert b"synthetic-private-provider-response" not in response.body
    assert b"xoxp-private" not in response.body
    assert b"refresh-secret" not in response.body


@pytest.mark.parametrize("provider", ["slack", "notion"])
def test_callback_projection_pending_links_back_without_an_unauthenticated_retry_form(provider):
    from fyralis.app.source_onboarding_credential_custody import (
        SourceCredentialProjectionPendingError,
    )

    class PendingService(StubService):
        def complete_authorization(self, provider, *, state, code):
            raise SourceCredentialProjectionPendingError("private-credential-bytes")

    mounted = SlackNotionSourceOnboardingHttpApp(
        _bridge(PendingService()), provider=provider, installation_generation=7
    )
    response = mounted.handle(
        "GET", "/oauth/callback?state=state&code=code", {}, b"", csrf_token=""
    )
    assert response.status == 409
    assert response.headers["Content-Type"].startswith("text/html")
    assert f'href="/sources/{provider}/setup"'.encode() in response.body
    assert b"retry verification" in response.body
    assert b"do not authorize again" in response.body
    assert b"<form" not in response.body and b"csrf_token" not in response.body
    assert b"private-credential-bytes" not in response.body


def test_slack_oauth_callback_and_selection_run_through_sources_hub() -> None:
    service = StubService()
    bridge = _bridge(service)
    mounted = SlackNotionSourceOnboardingHttpApp(
        bridge,
        provider="slack",
        installation_generation=7,
        origin="http://127.0.0.1:9080",
    )
    tokens = iter(("session-secret", "csrf-secret"))
    hub = SourceOnboardingAdminHttpApp(
        Controller(),
        bootstrap_token=SecretStr("bootstrap-secret"),
        origin="http://127.0.0.1:9080",
        secure_cookie=False,
        token_factory=lambda: next(tokens),
        mounted_apps={"slack": mounted},
    )
    cookie = _login(hub)

    start = hub.handle("GET", "/sources/slack/setup/oauth/start", {"Cookie": cookie}, b"")
    assert start.status == 303
    assert start.headers["Location"] == "https://provider.example/authorize/slack"

    callback = hub.handle(
        "GET",
        "/oauth/slack/callback?state=state-slack&code=code-slack",
        {},
        b"",
    )
    assert callback.status == 303
    assert callback.headers["Location"] == "/sources/slack/setup"

    pending = hub.handle("GET", "/sources/slack/setup", {"Cookie": cookie}, b"")
    assert b"authorization saved" in pending.body
    verified = hub.handle(
        "POST",
        "/sources/slack/setup/verify",
        {
            "Cookie": cookie,
            "Origin": "http://127.0.0.1:9080",
            "Content-Type": "application/x-www-form-urlencoded",
        },
        urlencode({"csrf_token": "csrf-secret", "generation": "7"}).encode(),
    )
    assert verified.status == 303

    page = hub.handle("GET", "/sources/slack/setup", {"Cookie": cookie}, b"")
    assert page.status == 200
    text = page.body.decode()
    assert "Verified authority: <b>Acme</b>" in text
    assert "general" in text
    assert "trial-vault" not in text

    selection = urlencode(
        {
            "csrf_token": "csrf-secret",
            "generation": "7",
            "resource_id": "C-GENERAL",
        }
    ).encode()
    saved = hub.handle(
        "POST",
        "/sources/slack/setup/selection",
        {
            "Cookie": cookie,
            "Origin": "http://127.0.0.1:9080",
            "Content-Type": "application/x-www-form-urlencoded",
        },
        selection,
    )
    assert saved.status == 303
    assert bridge.lifecycle("slack").snapshot.state is SourceConnectionStateV1.SCOPE_SELECTED
    disabled = hub.handle("GET", "/sources/slack/setup", {"Cookie": cookie}, b"")
    assert "installation remains disabled" in disabled.body.decode()
    assert "Activate" not in disabled.body.decode()


def test_callback_surface_is_exact_and_denial_does_not_create_installation() -> None:
    service = StubService()
    mounted = SlackNotionSourceOnboardingHttpApp(
        _bridge(service), provider="notion", installation_generation=7
    )

    assert mounted.allows_unauthenticated("GET", "/oauth/callback?state=x&code=y")
    assert not mounted.allows_unauthenticated("POST", "/oauth/callback?state=x&code=y")
    assert not mounted.allows_unauthenticated("GET", "/oauth/start")
    denied = mounted.handle(
        "GET",
        "/oauth/callback?state=state-notion&error=access_denied",
        {},
        b"",
        csrf_token="",
    )
    assert denied.status == 400
    assert service.calls == [("deny", "notion", "state-notion", "access_denied")]
    malformed = mounted.handle(
        "GET",
        "/oauth/callback?state=x&code=y&unexpected=z",
        {},
        b"",
        csrf_token="",
    )
    assert malformed.status == 400


def test_byoc_app_setup_is_complete_in_product_and_slack_manifest_is_generated() -> None:
    slack = SlackNotionSourceOnboardingHttpApp(
        _bridge(StubService()),
        provider="slack",
        installation_generation=7,
        origin="https://fyralis.example",
    )
    page = slack.handle("GET", "/", {}, b"", csrf_token="csrf").body.decode()
    assert "Create Slack app with prefilled manifest" in page
    assert "Download the generated Fyralis manifest" in page
    assert "Public message edits/deletes require a verified Events API endpoint" in page
    assert "are not covered by this event handler" in page
    assert page.count("/sources/slack/setup/oauth/start") == 1
    assert page.index("/sources/slack/setup/oauth/start") < page.index(
        "Download the generated Fyralis manifest"
    )
    assert "https://fyralis.example/oauth/slack/callback" in page
    assert "https://fyralis.example/webhooks/slack" in page
    assert "Signing Secret" in page
    assert "verifying-requests-from-slack" in page
    manifest_response = slack.handle("GET", "/app-manifest", {}, b"", csrf_token="csrf")
    assert manifest_response.status == 200
    assert manifest_response.headers["Cache-Control"] == "no-store"
    manifest = json.loads(manifest_response.body)
    assert manifest["oauth_config"]["redirect_urls"] == [
        "https://fyralis.example/oauth/slack/callback"
    ]
    assert manifest["settings"]["token_rotation_enabled"] is True
    assert manifest["settings"]["event_subscriptions"] == {
        "request_url": "https://fyralis.example/webhooks/slack",
        "user_events": ["message.channels", "app_uninstalled", "tokens_revoked"],
    }
    assert "bot" not in manifest["oauth_config"]["scopes"]

    notion = SlackNotionSourceOnboardingHttpApp(
        _bridge(StubService()),
        provider="notion",
        installation_generation=7,
        origin="https://fyralis.example",
    )
    notion_page = notion.handle("GET", "/", {}, b"", csrf_token="csrf").body.decode()
    assert "Create the customer-owned Notion OAuth integration" in notion_page
    assert "cannot be changed later" in notion_page
    assert "https://fyralis.example/oauth/notion/callback" in notion_page
    assert notion_page.count("/sources/notion/setup/oauth/start") == 1
    assert notion_page.index("Create the customer-owned Notion") < notion_page.index(
        "/sources/notion/setup/oauth/start"
    )
    assert "App credentials saved" not in notion_page
    assert "Change app credentials (optional)" not in notion_page
    assert notion.handle("GET", "/app-manifest", {}, b"", csrf_token="csrf").status == 404


def test_mounted_review_actions_exist_only_with_bound_source_callbacks() -> None:
    service = StubService()
    activated: list[tuple[object, ...]] = []
    disconnected: list[str] = []
    retired: list[str] = []
    retirement_attempts = 0

    def retire(provider: TrialOAuthProvider) -> None:
        nonlocal retirement_attempts
        retirement_attempts += 1
        if retirement_attempts == 1:
            raise TrialOAuthError("synthetic private provider response")
        retired.append(provider)

    def canary(provider: TrialOAuthProvider, path: Path, limit: int) -> int:
        assert (provider, path.name, limit) == ("slack", "slack-installation.json", 10)
        return 2

    bridge = SlackNotionSourceOnboardingBridgeV1(
        cast(TrialOnboardingService, service),
        installation_generation=7,
        canary_item_limit=10,
        slack_secret_reference=SourceSecretReferenceV1(
            secret_id="trial-vault://oauth/slack-user-token"
        ),
        notion_secret_reference=SourceSecretReferenceV1(
            secret_id="trial-vault://oauth/notion-access-token"
        ),
        run_bounded_canary=canary,
        activate_installation=lambda provider, path, generation, authority: activated.append(
            (provider, path, generation, authority)
        ),
        disconnect_installation=disconnected.append,
        retire_credential=retire,
    )
    bridge.complete_oauth(
        "slack", installation_generation=7, state="state-slack", code="code-slack"
    )
    bridge.verify_authority("slack", installation_generation=7)
    bridge.save_slack_selection(
        installation_generation=7,
        conversation_ids=frozenset({"C-GENERAL"}),
    )
    mounted = SlackNotionSourceOnboardingHttpApp(
        bridge,
        provider="slack",
        installation_generation=7,
        origin="http://127.0.0.1:9080",
    )
    headers = {
        "origin": "http://127.0.0.1:9080",
        "content-type": "application/x-www-form-urlencoded",
    }
    body = urlencode({"csrf_token": "csrf", "generation": "7"}).encode()

    selected = mounted.handle("GET", "/", {}, b"", csrf_token="csrf")
    assert b"Run bounded canary" in selected.body
    assert mounted.handle("POST", "/canary", headers, body, csrf_token="csrf").status == 303
    review = mounted.handle("GET", "/", {}, b"", csrf_token="csrf")
    assert b"returned 2 item(s)" in review.body
    assert mounted.handle("POST", "/ready", headers, body, csrf_token="csrf").status == 303
    assert mounted.handle("POST", "/activate", headers, body, csrf_token="csrf").status == 303

    assert bridge.lifecycle("slack").snapshot.state is SourceConnectionStateV1.ACTIVE
    assert activated == [("slack", Path("/private/slack-installation.json"), 7, "T-ACME")]
    connected = mounted.handle("GET", "/", {}, b"", csrf_token="csrf")
    assert b"apps.uninstall" in connected.body
    failed_retirement = mounted.handle("POST", "/disconnect", headers, body, csrf_token="csrf")
    assert failed_retirement.status == 400
    assert b"synthetic private provider response" not in failed_retirement.body
    assert bridge.lifecycle("slack").snapshot.state is SourceConnectionStateV1.DISCONNECTED
    assert disconnected == ["slack"]
    assert retired == []
    disconnected_page = mounted.handle("GET", "/", {}, b"", csrf_token="csrf")
    assert b"Retire local credentials again" in disconnected_page.body
    assert mounted.handle("POST", "/disconnect", headers, body, csrf_token="csrf").status == 303
    assert disconnected == ["slack"]
    assert retired == ["slack"]


def test_notion_disconnect_uses_native_revoke_and_explains_separate_connection_removal() -> None:
    service = StubService()
    disconnected: list[str] = []
    bridge = SlackNotionSourceOnboardingBridgeV1(
        cast(TrialOnboardingService, service),
        installation_generation=7,
        canary_item_limit=10,
        slack_secret_reference=SourceSecretReferenceV1(
            secret_id="trial-vault://oauth/slack-user-token"
        ),
        notion_secret_reference=SourceSecretReferenceV1(
            secret_id="trial-vault://oauth/notion-access-token"
        ),
        run_bounded_canary=lambda _provider, _path, _limit: 1,
        activate_installation=lambda *_arguments: None,
        disconnect_installation=disconnected.append,
        retire_credential=lambda _provider: None,
    )
    bridge.complete_oauth(
        "notion", installation_generation=7, state="state-notion", code="code-notion"
    )
    bridge.verify_authority("notion", installation_generation=7)
    bridge.save_notion_selection(
        installation_generation=7,
        page_ids=frozenset({"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"}),
    )
    bridge.run_canary("notion", installation_generation=7)
    bridge.mark_ready("notion", installation_generation=7)
    bridge.activate("notion", installation_generation=7)
    mounted = SlackNotionSourceOnboardingHttpApp(
        bridge,
        provider="notion",
        installation_generation=7,
        origin="http://127.0.0.1:9080",
    )
    headers = {
        "origin": "http://127.0.0.1:9080",
        "content-type": "application/x-www-form-urlencoded",
    }
    base = {"csrf_token": "csrf", "generation": "7"}

    page = mounted.handle("GET", "/", {}, b"", csrf_token="csrf")
    assert b"Revoke the current access token" in page.body
    assert b"separate administrator action" in page.body
    assert b"provider_cleanup_confirmed" not in page.body
    assert (
        mounted.handle(
            "POST",
            "/disconnect",
            headers,
            urlencode({**base, "csrf_token": "wrong"}).encode(),
            csrf_token="csrf",
        ).status
        == 403
    )
    assert disconnected == []
    confirmed = urlencode(base).encode()
    assert (
        mounted.handle("POST", "/disconnect", headers, confirmed, csrf_token="csrf").status == 303
    )
    assert disconnected == ["notion"]


def test_selection_rejects_wrong_origin_csrf_and_generation_before_provider_save() -> None:
    service = StubService()
    bridge = _bridge(service)
    bridge.complete_oauth(
        "slack", installation_generation=7, state="state-slack", code="code-slack"
    )
    bridge.verify_authority("slack", installation_generation=7)
    mounted = SlackNotionSourceOnboardingHttpApp(
        bridge,
        provider="slack",
        installation_generation=7,
        origin="http://127.0.0.1:9080",
    )
    body = urlencode({"csrf_token": "csrf", "generation": "7", "resource_id": "C-GENERAL"}).encode()
    content = {"content-type": "application/x-www-form-urlencoded"}

    assert (
        mounted.handle(
            "POST",
            "/selection",
            content | {"origin": "https://evil.invalid"},
            body,
            csrf_token="csrf",
        ).status
        == 403
    )
    assert (
        mounted.handle(
            "POST",
            "/selection",
            content | {"origin": "http://127.0.0.1:9080"},
            urlencode(
                {"csrf_token": "wrong", "generation": "7", "resource_id": "C-GENERAL"}
            ).encode(),
            csrf_token="csrf",
        ).status
        == 403
    )
    assert (
        mounted.handle(
            "POST",
            "/selection",
            content | {"origin": "http://127.0.0.1:9080"},
            body.replace(b"generation=7", b"generation=6"),
            csrf_token="csrf",
        ).status
        == 400
    )
    assert not any(call[0] == "save" for call in service.calls)


@pytest.mark.parametrize(
    "change, expected_code, expected_hint",
    [
        ({"refresh_token": None}, "rotation_required", "Enable token rotation"),
        ({"expires_in": None}, "rotation_required", "positive token lifetime"),
        ({"expires_in": 0}, "rotation_required", "OAuth &amp; Permissions"),
        ({"scope": "channels:read"}, "user_scopes_missing", "files:read"),
        ({"error": "invalid_client_id"}, "client_id_invalid", "client ID"),
        ({"error": "bad_client_secret"}, "client_secret_invalid", "client secret"),
        (
            {"error": "bad_redirect_uri"},
            "redirect_mismatch",
            "https://fyralis.example/oauth/slack/callback",
        ),
        ({"error": "invalid_code"}, "code_invalid", "already used authorization code"),
        ({"error": "ratelimited"}, "exchange_unavailable", "temporarily unavailable"),
        (
            {"error": "private-provider-error token-secret"},
            "exchange_failed",
            "recognized safe diagnosis",
        ),
    ],
)
def test_native_slack_callback_correction_requires_fresh_state_and_saves_rotating_grant(
    tmp_path, monkeypatch, change, expected_code, expected_hint
):
    from fyralis.app.trial_onboarding_oauth import (
        SLACK_REQUIRED_USER_SCOPES,
        SLACK_TOKEN_VARIABLE,
        TrialOAuthCoordinator,
        TrialOAuthStateStore,
    )
    from tests.app.test_trial_onboarding_oauth import secret_store, settings
    from tests.connectors.test_source_http import mock_source

    good = {
        "ok": True,
        "team": {"id": "T-ACME"},
        "authed_user": {
            "id": "U-ADMIN",
            "scope": ",".join(SLACK_REQUIRED_USER_SCOPES),
            "access_token": "xoxp-private-access",
            "refresh_token": "private-refresh-token",
            "expires_in": 43200,
        },
    }
    bad = json.loads(json.dumps(good))
    if "error" in change:
        bad.update(ok=False, error=change["error"], private_body="private-provider-body")
    else:
        bad["authed_user"].update(change)
    monkeypatch.setenv("FYRALIS_SLACK_CLIENT_SECRET", "private-client-secret")
    vault_path = tmp_path / "vault.gpg"
    with mock_source([(200, {}, json.dumps(value).encode()) for value in (bad, good)]) as (
        base,
        requests,
    ):
        sequence = iter(["state-first", "state-corrected"])
        oauth = TrialOAuthCoordinator(
            settings(base),
            TrialOAuthStateStore(token_factory=lambda: next(sequence)),
            secret_store(vault_path),
        )

        class Service(StubService):
            def begin(self, provider):
                return oauth.begin(provider)

            def complete_authorization(self, provider, *, state, code):
                return oauth.complete(provider, state=state, code=code)

        bridge = _bridge(Service())
        mounted = SlackNotionSourceOnboardingHttpApp(
            bridge, provider="slack", installation_generation=7, origin="https://fyralis.example"
        )

        def start():
            response = mounted.handle("GET", "/oauth/start", {}, b"", csrf_token="csrf")
            assert response.status == 303
            return parse_qs(urlsplit(response.headers["Location"]).query)["state"][0]

        def callback(state):
            return mounted.handle(
                "GET",
                "/oauth/callback?" + urlencode({"state": state, "code": "temporary-code"}),
                {},
                b"",
                csrf_token="csrf",
            )

        state = start()
        failed = callback(state)
        assert failed.status == 400
        assert expected_code.encode() in failed.body
        assert expected_hint.encode() in failed.body
        assert b"fresh one-use state" in failed.body
        assert b"/sources/slack/setup" in failed.body
        for protected in (
            "xoxp-private-access",
            "private-refresh-token",
            "private-client-secret",
            "private-provider-error",
            "private-provider-body",
            "token-secret",
        ):
            assert protected.encode() not in failed.body
        assert not vault_path.exists()
        replay = callback(state)
        assert replay.status == 400 and b"state_invalid" in replay.body
        assert len(requests) == 1
        corrected_state = start()
        assert corrected_state != state
        corrected = callback(corrected_state)
        assert corrected.status == 303
        assert corrected.headers["Location"] == "/sources/slack/setup"
        assert len(requests) == 2
        assert (
            bridge.lifecycle("slack").snapshot.state is SourceConnectionStateV1.AUTHORIZATION_READY
        )
        bundle = secret_store(vault_path).resolve(SLACK_TOKEN_VARIABLE)
        assert json.loads(bundle.get_secret_value())["refresh_token"] == "private-refresh-token"
