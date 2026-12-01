from __future__ import annotations

from pathlib import Path
from urllib.parse import urlencode

from pydantic import SecretStr

from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceConnectionStateV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_onboarding_admin_http import (
    SourceCardView,
    SourceDetailView,
    SourceOnboardingAdminHttpApp,
)
from fyralis.app.source_onboarding_telegram_bridge import TelegramSourceOnboardingBridgeV1
from fyralis.app.source_onboarding_telegram_http import TelegramSourceOnboardingHttpApp
from fyralis.app.telegram_onboarding import TelegramOnboardingService
from fyralis.connectors import (
    EnvironmentSecretReferenceV1,
    TelegramInstallationConfigV1,
    TelegramOnboardingAuthorityV1,
    TelegramOnboardingClientV1,
)
from fyralis.foundation import PrincipalId, SourceInstanceId, TenantId

FIXTURES = Path(__file__).parents[1] / "connectors" / "fixtures" / "telegram" / "contracts_v1"
ORIGIN = "http://127.0.0.1:9080"
_FORM_CONTENT_TYPE = "application/x-www-form-urlencoded"


class _Controller:
    def list_sources(self) -> tuple[SourceCardView, ...]:
        return (SourceCardView(key="telegram", name="Telegram", status="Needs setup"),)

    def get_source(self, source_key: str) -> SourceDetailView | None:
        if source_key != "telegram":
            return None
        return SourceDetailView(
            key="telegram",
            name="Telegram",
            status="Needs setup",
            prerequisites=("Telegram API application",),
            current_step="Authorize the account.",
            next_action="Continue Telegram setup.",
            generation=3,
        )

    def apply_action(self, *, source_key: str, generation: int, action: str) -> None:
        raise AssertionError((source_key, generation, action))


class _Process:
    def __init__(self, *responses: bytes) -> None:
        self.responses = list(responses)

    def exchange(self, request: bytes) -> bytes:
        del request
        return self.responses.pop(0)


def _fixture(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


def _authority() -> TelegramOnboardingAuthorityV1:
    return TelegramOnboardingAuthorityV1(
        tenant_id=TenantId("tenant-acme"),
        source_instance_id=SourceInstanceId("telegram:acme"),
        connector_installation_id="telegram-acme",
        installation_generation=3,
        api_id_reference=EnvironmentSecretReferenceV1(variable_name="FYRALIS_TELEGRAM_API_ID"),
        api_hash_reference=EnvironmentSecretReferenceV1(variable_name="FYRALIS_TELEGRAM_API_HASH"),
        session_encryption_key_reference=EnvironmentSecretReferenceV1(
            variable_name="FYRALIS_TELEGRAM_SESSION_KEY"
        ),
        account_owner_principal_id=PrincipalId("principal:telegram-owner"),
    )


def _application(
    tmp_path: Path,
) -> tuple[
    SourceOnboardingAdminHttpApp,
    TelegramSourceOnboardingBridgeV1,
    list[TelegramInstallationConfigV1],
]:
    authority = _authority()
    process = _Process(
        b'{"authorization":{"state":"ready"},"method":"authorization_state","protocol_version":1}',
        _fixture("account.json"),
        _fixture("dialogs_page.json"),
    )
    service = TelegramOnboardingService(
        authority,
        TelegramOnboardingClientV1(authority, process),
    )
    lifecycle = SourceConnectionLifecycleV1(
        connector_installation_id=authority.connector_installation_id,
        installation_generation=3,
        canary_item_limit=5,
    )
    bridge = TelegramSourceOnboardingBridgeV1(
        authority=authority,
        service=service,
        lifecycle=lifecycle,
        session_secret_reference=SourceSecretReferenceV1(
            secret_id="vault://fyralis/telegram/acme/session"
        ),
        run_bounded_canary=lambda installation, limit: (
            2 if not installation.enabled and limit == 5 else -1
        ),
        prepared_installation_path=tmp_path / "prepared-telegram-installation.json",
        active_installation_path=tmp_path / "active-telegram-installation.json",
    )
    activated: list[TelegramInstallationConfigV1] = []
    telegram = TelegramSourceOnboardingHttpApp(
        bridge,
        installation_generation=3,
        origin=ORIGIN,
        on_activation=activated.append,
    )
    tokens = iter(("session-secret", "csrf-secret"))
    application = SourceOnboardingAdminHttpApp(
        _Controller(),
        bootstrap_token=SecretStr("bootstrap-secret"),
        origin=ORIGIN,
        secure_cookie=False,
        token_factory=lambda: next(tokens),
        mounted_apps={"telegram": telegram},
    )
    return application, bridge, activated


def _login(application: SourceOnboardingAdminHttpApp) -> str:
    response = application.handle(
        "POST",
        "/session",
        {"Content-Type": "application/x-www-form-urlencoded"},
        b"token=bootstrap-secret",
    )
    assert response.status == 303
    return response.headers["Set-Cookie"].split(";", 1)[0]


def _post(
    application: SourceOnboardingAdminHttpApp,
    cookie: str,
    path: str,
    values: dict[str, object] | None = None,
) -> int:
    body = urlencode({"csrf_token": "csrf-secret"} | (values or {}), doseq=True).encode()
    return application.handle(
        "POST",
        f"/sources/telegram/setup{path}",
        {
            "Cookie": cookie,
            "Origin": ORIGIN,
            "Content-Type": "application/x-www-form-urlencoded",
        },
        body,
    ).status


def _assert_state(
    bridge: TelegramSourceOnboardingBridgeV1, expected: SourceConnectionStateV1
) -> None:
    assert bridge.lifecycle_snapshot.state is expected


def test_hub_session_drives_disabled_canary_and_explicit_telegram_activation(
    tmp_path: Path,
) -> None:
    application, bridge, activated = _application(tmp_path)

    assert application.handle("GET", "/sources/telegram/setup", {}, b"").status == 401
    cookie = _login(application)
    detail = application.handle("GET", "/sources/telegram", {"Cookie": cookie}, b"")
    assert detail.status == 200
    assert b"Continue setup" in detail.body

    assert _post(application, cookie, "/refresh") == 303
    _assert_state(bridge, SourceConnectionStateV1.AUTHORITY_VERIFIED)
    selection_page = application.handle("GET", "/sources/telegram/setup", {"Cookie": cookie}, b"")
    assert selection_page.status == 200
    assert b"Choose Telegram chats" in selection_page.body
    assert b"vault://fyralis" not in selection_page.body

    selected = [item.chat_id for item in bridge.snapshot.selected_dialogs]
    assert (
        _post(
            application,
            cookie,
            "/selection",
            {
                "dialog_id": selected,
                "audience_principal_id": "principal:telegram-reader",
                "telegram_terms_acknowledged": "yes",
            },
        )
        == 303
    )
    _assert_state(bridge, SourceConnectionStateV1.SCOPE_SELECTED)
    assert _post(application, cookie, "/canary") == 303
    _assert_state(bridge, SourceConnectionStateV1.CANARY_PASSED)
    assert _post(application, cookie, "/ready") == 303
    _assert_state(bridge, SourceConnectionStateV1.READY)
    assert _post(application, cookie, "/activate") == 303

    _assert_state(bridge, SourceConnectionStateV1.ACTIVE)
    assert len(activated) == 1
    assert activated[0].enabled is True


def test_telegram_mounted_posts_require_hub_csrf_origin_and_form_content_type(
    tmp_path: Path,
) -> None:
    application, bridge, _activated = _application(tmp_path)
    cookie = _login(application)
    body = b"csrf_token=wrong"

    rejected_csrf = application.handle(
        "POST",
        "/sources/telegram/setup/refresh",
        {"Cookie": cookie, "Origin": ORIGIN, "Content-Type": _FORM_CONTENT_TYPE},
        body,
    )
    rejected_origin = application.handle(
        "POST",
        "/sources/telegram/setup/refresh",
        {
            "Cookie": cookie,
            "Origin": "https://evil.invalid",
            "Content-Type": _FORM_CONTENT_TYPE,
        },
        b"csrf_token=csrf-secret",
    )

    assert rejected_csrf.status == 403
    assert rejected_origin.status == 403
    assert bridge.lifecycle_snapshot.state is SourceConnectionStateV1.SETUP


def test_busy_session_feedback_allows_explicit_owner_handoff_and_setup_completion(
    tmp_path, monkeypatch
):
    from fyralis.app.telegram_session_ownership import TelegramSessionBusyError

    application, bridge, activated = _application(tmp_path)
    cookie = _login(application)
    refresh = bridge.refresh

    def busy(**kwargs):
        raise TelegramSessionBusyError("Telegram session is in use")

    monkeypatch.setattr(bridge, "refresh", busy)
    response = application.handle(
        "POST",
        "/sources/telegram/setup/refresh",
        {"Cookie": cookie, "Origin": ORIGIN, "Content-Type": "application/x-www-form-urlencoded"},
        urlencode({"csrf_token": "csrf-secret"}).encode(),
    )
    assert response.status == 400
    assert b"Pause current capture" in response.body and b"then retry" in response.body
    assert not activated
    monkeypatch.setattr(bridge, "refresh", refresh)
    assert _post(application, cookie, "/refresh") == 303
    assert (
        _post(
            application,
            cookie,
            "/selection",
            {
                "dialog_id": ["-102"],
                "audience_principal_id": "principal:team",
                "telegram_terms_acknowledged": "yes",
            },
        )
        == 303
    )
    assert _post(application, cookie, "/canary") == 303
    assert _post(application, cookie, "/ready") == 303
    assert _post(application, cookie, "/activate") == 303
    assert len(activated) == 1
