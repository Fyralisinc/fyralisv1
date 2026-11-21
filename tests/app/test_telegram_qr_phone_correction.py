"""Explicit unverified QR cancellation into phone auth through the native adapter."""

from __future__ import annotations

import hashlib
from pathlib import Path
from urllib.parse import urlencode

import pytest

from fyralis.app import source_onboarding_telegram_runtime as runtime
from fyralis.app.source_connection_lifecycle import SourceConnectionStateV1
from fyralis.app.source_onboarding_telegram_managed import (
    compose_telegram_source_onboarding_runtime_v2,
)
from fyralis.app.telegram_onboarding_runtime import _load_authority
from fyralis.connectors.telegram.tdlib_adapter import TelegramTDLibProcessAdapterV1
from tests.app.test_telegram_app_credentials import FakePatch, guided_config, key_fingerprint
from tests.app.test_telegram_app_credentials import telegram_source_store as _telegram_source_store
from tests.connectors.test_telegram_tdlib_adapter import _exact

telegram_source_store = _telegram_source_store
ORIGIN = "https://fyralis.example"


@pytest.mark.parametrize("cold_restart", [False, True])
def test_managed_qr_choice_explicit_cancel_reopens_same_key_and_reaches_native_phone_code(
    tmp_path, telegram_source_store, monkeypatch, cold_restart
):
    _exercise_managed_qr_correction(
        tmp_path, telegram_source_store, monkeypatch, cold_restart=cold_restart
    )


def test_managed_late_ready_cancel_preserves_login_and_offers_check_connection(
    tmp_path, telegram_source_store, monkeypatch
):
    _exercise_managed_qr_correction(tmp_path, telegram_source_store, monkeypatch, late_ready=True)


def test_cold_phone_choice_reveals_qr_without_native_phone_then_explicit_cancel_completes(
    tmp_path, telegram_source_store, monkeypatch
):
    _exercise_managed_qr_correction(
        tmp_path, telegram_source_store, monkeypatch, cold_restart=True, cold_phone=True
    )


def _exercise_managed_qr_correction(
    tmp_path,
    telegram_source_store,
    monkeypatch,
    *,
    cold_restart=False,
    late_ready=False,
    cold_phone=False,
):
    config = guided_config(tmp_path)
    patch = FakePatch(config)
    state = ["authorizationStateWaitPhoneNumber"]
    calls, opened, running = [], [], []

    class Native:
        def request_exact(self, payload, *, timeout_seconds):
            kind = payload["@type"]
            calls.append(kind)
            if kind == "requestQrCodeAuthentication":
                assert state[0] == "authorizationStateWaitPhoneNumber"
                state[0] = "authorizationStateWaitOtherDeviceConfirmation"
                return _exact({"@type": "ok"})
            if kind == "logOut":
                assert state[0] == "authorizationStateWaitOtherDeviceConfirmation"
                state[0] = "authorizationStateClosed"
                return _exact({"@type": "ok"})
            if kind == "setAuthenticationPhoneNumber":
                assert state[0] == "authorizationStateWaitPhoneNumber"
                assert payload["phone_number"] == "+15555550123"
                state[0] = "authorizationStateWaitCode"
                return _exact({"@type": "ok"})
            assert kind == "getAuthorizationState"
            value = {"@type": state[0]}
            if state[0] == "authorizationStateWaitOtherDeviceConfirmation":
                value["link"] = "tg://login?token=synthetic-pending-link"
            if state[0] == "authorizationStateWaitCode":
                value["code_info"] = {
                    "type": {"@type": "authenticationCodeTypeTelegramMessage"},
                    "timeout": 30,
                }
            return _exact(value)

        def poll_update_exact(self, *, timeout_seconds):
            assert state[0] == "authorizationStateClosed"
            calls.append("closed-observed")
            return _exact(
                {"@type": "updateAuthorizationState", "authorization_state": {"@type": state[0]}}
            )

    class Owner:
        def __init__(self, command, **kwargs):
            assert not running
            if state[0] == "authorizationStateClosed":
                assert "closed-observed" in calls
                state[0] = "authorizationStateWaitPhoneNumber"
            path = Path(command[command.index("--configuration") + 1])
            session = Path(command[command.index("--session-root") + 1])
            opened.append(
                (
                    path,
                    session,
                    hashlib.sha256(
                        kwargs["environment"]["FYRALIS_TELEGRAM_SESSION_KEY"].encode()
                    ).hexdigest(),
                )
            )
            self.adapter = TelegramTDLibProcessAdapterV1(Native(), _load_authority(path))
            running.append(self)

        def exchange(self, request):
            return self.adapter.exchange(request)

        def close(self):
            running.remove(self)
            calls.append("owner-closed")

    monkeypatch.setattr(runtime, "TelegramOfficialOwnerProcessTransportV1", Owner)

    def compose():
        return compose_telegram_source_onboarding_runtime_v2(
            config,
            tenant_id="tenant-acme",
            origin=ORIGIN,
            store=telegram_source_store,
            environment={},
            patch_secret=patch,
        )

    current = compose()

    def post(path, **fields):
        return current.mounted_app.handle(
            "POST",
            path,
            {"origin": ORIGIN, "content-type": "application/x-www-form-urlencoded"},
            urlencode({"csrf_token": "csrf", "installation_generation": "3"} | fields).encode(),
            csrf_token="csrf",
        )

    assert post("/app/save", api_id="12345", api_hash="a" * 32).status == 303
    key_before = key_fingerprint(patch.value)
    patch.mount()
    assert post("/app/confirm").status == 303
    assert post("/connect/qr").status == 303
    if cold_restart:
        current.close()
        current = compose()
        assert not running
        cold_page = current.mounted_app.handle("GET", "/", {}, b"", csrf_token="csrf")
        assert b"Check connection" in cold_page.body
        assert b'action="/sources/telegram/setup/refresh"' in cold_page.body
        if cold_phone:
            calls_before_phone = len(calls)
            assert post("/connect/phone", phone_number="+15555550123").status == 303
            assert calls[calls_before_phone:] == ["getAuthorizationState"]
            assert "setAuthenticationPhoneNumber" not in calls
        else:
            assert post("/refresh").status == 303
    page = current.mounted_app.handle("GET", "/", {}, b"", csrf_token="csrf")
    assert b"Cancel this QR login and use phone" in page.body
    calls_before_rejections = list(calls)
    for overrides, bad_origin, expected in (
        ({"csrf_token": "wrong"}, ORIGIN, 403),
        ({"installation_generation": "2"}, ORIGIN, 400),
        ({}, "https://evil.invalid", 403),
    ):
        rejected = current.mounted_app.handle(
            "POST",
            "/connect/cancel-qr",
            {"origin": bad_origin, "content-type": "application/x-www-form-urlencoded"},
            urlencode({"csrf_token": "csrf", "installation_generation": "3"} | overrides).encode(),
            csrf_token="csrf",
        )
        assert rejected.status == expected and calls == calls_before_rejections
    assert current.acquisition_transport.current_configuration() is None
    version = telegram_source_store.credential_version_store(
        source_key="telegram_app",
        connector_installation_id="telegram-acme",
        installation_generation=3,
    )
    active_before = version.active()
    if late_ready:
        state[0] = "authorizationStateReady"
        before = len(calls)
        rejected = post("/connect/cancel-qr")
        assert rejected.status == 400 and b"Check connection" in rejected.body
        assert calls[before:] == ["getAuthorizationState"]
        assert "logOut" not in calls and running
        assert version.active() == active_before and version.pending() is None
        assert current.binding.current_lifecycle().snapshot.state is SourceConnectionStateV1.SETUP
        current.close()
        return
    assert post("/connect/cancel-qr").status == 303
    page = current.mounted_app.handle("GET", "/", {}, b"", csrf_token="csrf")
    assert b'name="phone_number"' in page.body
    assert post("/connect/phone", phone_number="+15555550123").status == 303
    page = current.mounted_app.handle("GET", "/", {}, b"", csrf_token="csrf")
    assert b'name="code"' in page.body
    assert (
        calls.index("logOut")
        < calls.index("closed-observed")
        < calls.index("owner-closed", calls.index("closed-observed"))
        < calls.index("setAuthenticationPhoneNumber")
    )
    assert all(item == opened[0] for item in opened) and opened[0][2] == key_before
    assert key_fingerprint(patch.value) == key_before
    assert version.active() == active_before and version.pending() is None
    assert current.binding.current_lifecycle().snapshot.state is SourceConnectionStateV1.SETUP
    assert not config.active_installation_path.exists()
    current.close()


def test_fresh_native_ready_observation_never_logs_out_an_obsolete_qr_form():
    import json

    from tests.connectors.test_telegram_contracts import _authority
    from tests.connectors.test_telegram_tdlib_adapter import ScriptedTDLib

    native = ScriptedTDLib(_exact({"@type": "authorizationStateReady"}))
    adapter = TelegramTDLibProcessAdapterV1(native, _authority())
    response = json.loads(adapter.exchange(b'{"protocol_version":1,"method":"cancel_pending_qr"}'))
    assert response["authorization"]["state"] == "ready"
    assert native.requests == [{"@type": "getAuthorizationState"}]


def test_active_native_installation_never_accepts_pending_login_cancellation():
    import pytest

    from fyralis.connectors.telegram.tdlib_adapter import TelegramTDLibAdapterError
    from tests.connectors.test_telegram_normalization import _configuration
    from tests.connectors.test_telegram_tdlib_adapter import ScriptedTDLib

    native = ScriptedTDLib()
    adapter = TelegramTDLibProcessAdapterV1(native, _configuration())
    with pytest.raises(TelegramTDLibAdapterError, match="unverified onboarding"):
        adapter.exchange(b'{"protocol_version":1,"method":"cancel_pending_qr"}')
    assert native.requests == []


def test_verified_and_active_source_cancel_posts_reject_before_native_request(tmp_path):
    from tests.app.test_source_onboarding_telegram_http import _application, _login, _post

    app, bridge, _ = _application(tmp_path)
    cookie = _login(app)
    assert _post(app, cookie, "/refresh") == 303
    assert bridge.lifecycle_snapshot.state is SourceConnectionStateV1.AUTHORITY_VERIFIED
    assert _post(app, cookie, "/connect/cancel-qr") == 400
    assert (
        _post(
            app,
            cookie,
            "/selection",
            {
                "dialog_id": [item.chat_id for item in bridge.snapshot.selected_dialogs],
                "audience_principal_id": "principal:telegram-reader",
                "telegram_terms_acknowledged": "yes",
            },
        )
        == 303
    )
    assert _post(app, cookie, "/canary") == 303
    assert _post(app, cookie, "/ready") == 303
    assert _post(app, cookie, "/activate") == 303
    assert _post(app, cookie, "/connect/cancel-qr") == 400
    assert bridge.lifecycle_snapshot.state is SourceConnectionStateV1.ACTIVE


def test_pending_qr_logout_without_closed_update_cannot_acknowledge_cancellation():
    import pytest

    from fyralis.connectors.telegram.tdlib_adapter import TelegramTDLibAdapterError
    from tests.connectors.test_telegram_contracts import _authority
    from tests.connectors.test_telegram_tdlib_adapter import ScriptedTDLib

    class ClosingNative(ScriptedTDLib):
        def poll_update_exact(self, *, timeout_seconds):
            assert 0 < timeout_seconds <= 10
            return self.updates.pop(0)

    native = ClosingNative(
        _exact(
            {
                "@type": "authorizationStateWaitOtherDeviceConfirmation",
                "link": "tg://login?token=synthetic",
            }
        ),
        _exact({"@type": "ok"}),
        updates=[
            _exact(
                {
                    "@type": "updateAuthorizationState",
                    "authorization_state": {"@type": "authorizationStateClosing"},
                }
            ),
            None,
        ],
    )
    adapter = TelegramTDLibProcessAdapterV1(native, _authority())
    with pytest.raises(TelegramTDLibAdapterError, match="did not close"):
        adapter.exchange(b'{"protocol_version":1,"method":"cancel_pending_qr"}')
    assert native.requests == [{"@type": "getAuthorizationState"}, {"@type": "logOut"}]


def test_pending_qr_logout_closed_wait_keeps_original_deadline(monkeypatch):
    import pytest

    from fyralis.connectors.telegram.tdlib_adapter import TelegramTDLibAdapterError
    from tests.connectors.test_telegram_contracts import _authority
    from tests.connectors.test_telegram_tdlib_adapter import ScriptedTDLib

    class FloodNative(ScriptedTDLib):
        def poll_update_exact(self, *, timeout_seconds):
            return _exact({"@type": "updateOption"})

    native = FloodNative(
        _exact(
            {
                "@type": "authorizationStateWaitOtherDeviceConfirmation",
                "link": "tg://login?token=synthetic",
            }
        ),
        _exact({"@type": "ok"}),
    )
    times = iter([0.0, 0.5, 10.1])
    monkeypatch.setattr(
        "fyralis.connectors.telegram.tdlib_adapter.time.monotonic", lambda: next(times)
    )
    with pytest.raises(TelegramTDLibAdapterError, match="did not close"):
        TelegramTDLibProcessAdapterV1(native, _authority()).exchange(
            b'{"protocol_version":1,"method":"cancel_pending_qr"}'
        )
