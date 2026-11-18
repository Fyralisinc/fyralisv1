"""First-time app preparation is actionable without granting source authority."""

from html import unescape
from types import SimpleNamespace
from urllib.parse import parse_qs, urlencode, urlsplit

import pytest

from fyralis.app.source_connection_lifecycle import SourceConnectionStateV1
from fyralis.app.source_onboarding_discord_http import DiscordSourceOnboardingHttpApp
from fyralis.app.source_onboarding_telegram_http import TelegramSourceOnboardingHttpApp
from fyralis.connectors.telegram import TelegramAuthorizationStateKindV1

APP, GUILD = "100000000000000001", "100000000000000003"
HEADERS = {"origin": "https://fyralis.example", "content-type": "application/x-www-form-urlencoded"}


def discord():
    bridge = SimpleNamespace(
        lifecycle=SimpleNamespace(snapshot=SimpleNamespace(state=SourceConnectionStateV1.SETUP)),
        inventory=None,
    )
    return DiscordSourceOnboardingHttpApp(
        bridge, installation_generation=3, origin=HEADERS["origin"], credential_entry=object()
    ), bridge


def install(app, **values):
    return app.handle(
        "POST",
        "/install-link",
        HEADERS,
        urlencode(
            {"csrf_token": "csrf", "generation": "3", "application_id": APP, "guild_id": GUILD}
            | values
        ).encode(),
        csrf_token="csrf",
    )


def test_first_time_discord_can_prepare_install_before_bot_inventory_without_authority_change():
    app, bridge = discord()
    initial = app.handle("GET", "/", {}, b"", csrf_token="csrf").body.decode()
    assert "New Application" in initial and "Copy Server ID" in initial
    assert "/sources/discord/setup/install-link" in initial
    result = install(app)
    assert result.status == 200
    body = unescape(result.body.decode())
    assert "not verified" in body
    assert "https://discord.com/oauth2/authorize?" in body
    url = body.split('href="https://discord.com/oauth2/authorize?', 1)[1].split('"', 1)[0]
    query = parse_qs(urlsplit("https://discord.com/oauth2/authorize?" + url).query)
    assert query == {
        "client_id": [APP],
        "guild_id": [GUILD],
        "permissions": ["66560"],
        "scope": ["bot"],
        "disable_guild_select": ["true"],
    }
    assert bridge.lifecycle.snapshot.state is SourceConnectionStateV1.SETUP
    assert bridge.inventory is None


@pytest.mark.parametrize(
    "values,status",
    [
        ({"csrf_token": "wrong"}, 403),
        ({"generation": "2"}, 400),
        ({"application_id": "not-an-id"}, 400),
        ({"guild_id": "1" * 21}, 400),
        ({"bot_token": "never-reflect-this-secret"}, 400),
    ],
)
def test_discord_install_preparation_rejects_unsafe_inputs_without_reflecting(values, status):
    app, bridge = discord()
    result = install(app, **values)
    assert result.status == status
    assert b"never-reflect-this-secret" not in result.body
    assert bridge.lifecycle.snapshot.state is SourceConnectionStateV1.SETUP


def telegram():
    bridge = SimpleNamespace(lifecycle_snapshot=SimpleNamespace(authority_reference=None))
    return TelegramSourceOnboardingHttpApp(bridge, installation_generation=3)


def test_telegram_app_setup_explains_first_app_and_generated_key_without_session_import():
    page = telegram()._app_page("csrf")
    assert "https://my.telegram.org/apps" in page
    assert "App title" in page and "Short name" in page
    assert "one API ID" in page
    assert "session encryption key" in page
    assert 'name="session' not in page
    assert 'name="api_hash" type="password"' in page


@pytest.mark.parametrize(
    "state,expected",
    [
        (TelegramAuthorizationStateKindV1.WAIT_PHONE_NUMBER, "international format"),
        (TelegramAuthorizationStateKindV1.WAIT_CODE, "Telegram app"),
        (TelegramAuthorizationStateKindV1.WAIT_PASSWORD, "two-step verification"),
    ],
)
def test_telegram_phone_stages_explain_next_action_and_back_preserves_login(state, expected):
    page = telegram()._authorization(state, "csrf")
    assert expected in page
    assert "Going back" in page and "does not cancel" in page


def test_discord_install_link_correction_completes_in_same_disabled_setup():
    app, bridge = discord()
    rejected = install(app, application_id="not-an-id")
    assert rejected.status == 400
    assert b"Application ID" in rejected.body and b"create the link again" in rejected.body
    corrected = install(app)
    assert corrected.status == 200
    assert bridge.lifecycle.snapshot.state is SourceConnectionStateV1.SETUP
    assert (
        app.handle(
            "POST",
            "/install-link",
            HEADERS | {"origin": "https://other.example"},
            b"",
            csrf_token="csrf",
        ).status
        == 403
    )
    bridge.lifecycle.snapshot.state = SourceConnectionStateV1.SCOPE_SELECTED
    assert install(app).status == 400


def test_first_time_discord_empty_guild_correction_reaches_actual_native_verification(tmp_path):
    from fyralis.app.source_onboarding_discord_runtime import (
        compose_discord_source_onboarding_runtime_v1,
    )
    from tests.app.test_source_onboarding_discord_runtime import (
        ORIGIN,
        _config,
        _discovery_responses,
        _identity_responses,
        _MemoryStore,
        _post,
        _project_token,
    )
    from tests.connectors.test_source_http import mock_source

    empty = _discovery_responses()
    empty[-1] = (200, {"Content-Type": "application/json"}, b"[]")
    responses = empty + _discovery_responses() + _identity_responses()
    with mock_source(responses) as (base_url, requests):
        config = _config(tmp_path, base_url)
        runtime = compose_discord_source_onboarding_runtime_v1(
            config,
            tenant_id="tenant-atlas",
            origin=ORIGIN,
            store=_MemoryStore(),
            patch_secret=_project_token(config.secret_mount_root),
        )
        app = runtime.mounted_app
        rejected = _post(app, "/connect", "csrf", bot_token="synthetic-only-token")
        assert rejected.status == 400
        assert b"/sources/discord/setup/install-link" in rejected.body
        assert b"synthetic-only-token" not in rejected.body
        calls = len(requests)
        prepared = _post(app, "/install-link", "csrf", application_id=APP, guild_id=GUILD)
        assert prepared.status == 200 and len(requests) == calls
        assert (
            runtime.binding.lifecycle.snapshot.state is SourceConnectionStateV1.AUTHORIZATION_READY
        )
        # The operator installs in Discord, then retries the original verification.
        assert _post(app, "/connect", "csrf", bot_token="synthetic-only-token").status == 303
        assert _post(app, "/guild", "csrf", guild_id=GUILD).status == 303
        assert (
            runtime.binding.lifecycle.snapshot.state is SourceConnectionStateV1.AUTHORITY_VERIFIED
        )
        assert not (config.activation_directory / "discord-native-authority.json").exists()
        assert not responses


def test_telegram_device_login_explains_link_and_explicit_cancel_without_session_import():
    from pydantic import SecretStr

    app = telegram()
    app._bridge.qr_login_link = lambda **kwargs: SecretStr("tg://login?token=synthetic")
    page = app._authorization(
        TelegramAuthorizationStateKindV1.WAIT_OTHER_DEVICE_CONFIRMATION, "csrf"
    )
    assert "already signed-in Telegram app" in page
    assert "does not display a scannable QR image" in page
    assert "/connect/cancel-qr" in page
    assert "encryption key stay the same" in page
    assert "does not cancel" in page


def test_discord_install_link_uses_existing_authenticated_hub_and_csrf_boundary():
    from pydantic import SecretStr

    from fyralis.app.source_onboarding_admin_http import (
        SourceDetailView,
        SourceOnboardingAdminHttpApp,
    )

    source, bridge = discord()
    controller = SimpleNamespace(
        get_source=lambda key: (
            SourceDetailView(
                key="discord",
                name="Discord",
                status="Needs setup",
                prerequisites=(),
                current_step="Prepare app",
                next_action="Continue",
                generation=3,
            )
            if key == "discord"
            else None
        )
    )
    tokens = iter(("session-synthetic", "csrf-synthetic"))
    hub = SourceOnboardingAdminHttpApp(
        controller,
        bootstrap_token=SecretStr("synthetic-operator-test-only"),
        origin=HEADERS["origin"],
        secure_cookie=False,
        token_factory=lambda: next(tokens),
        mounted_apps={"discord": source},
    )
    route = "/sources/discord/setup/install-link"
    assert hub.handle("POST", route, {}, b"").status == 401
    login = hub.handle(
        "POST",
        "/session",
        {"Content-Type": HEADERS["content-type"]},
        b"token=synthetic-operator-test-only",
    )
    cookie = login.headers["Set-Cookie"].split(";", 1)[0]
    body = urlencode(
        {
            "csrf_token": "csrf-synthetic",
            "generation": "3",
            "application_id": APP,
            "guild_id": GUILD,
        }
    ).encode()
    result = hub.handle(
        "POST",
        route,
        {"Cookie": cookie, "Origin": HEADERS["origin"], "Content-Type": HEADERS["content-type"]},
        body,
    )
    assert result.status == 200
    assert b"permissions=66560" in result.body
    assert "no-store" in result.headers["Cache-Control"]
    assert bridge.lifecycle.snapshot.state is SourceConnectionStateV1.SETUP


def test_discord_generated_install_can_use_provider_server_picker_without_manual_server_id():
    app, bridge = discord()
    result = install(app, guild_id="")
    assert result.status == 200
    text = unescape(result.body.decode())
    link = text.split('href="https://discord.com/oauth2/authorize?', 1)[1].split('"', 1)[0]
    query = parse_qs(link)
    assert query == {"client_id": [APP], "permissions": ["66560"], "scope": ["bot"]}
    assert (
        bridge.inventory is None
        and bridge.lifecycle.snapshot.state is SourceConnectionStateV1.SETUP
    )
