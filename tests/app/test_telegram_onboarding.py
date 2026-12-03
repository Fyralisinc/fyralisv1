from __future__ import annotations

import io
import json
from pathlib import Path

import pytest
from pydantic import SecretStr

from fyralis.app.cli import main as cli_main
from fyralis.app.telegram_onboarding import (
    TelegramOnboardingError,
    TelegramOnboardingService,
    write_telegram_installation_v1,
)
from fyralis.app.telegram_onboarding_http import TelegramOnboardingHttpApp
from fyralis.connectors.http import EnvironmentSecretReferenceV1
from fyralis.connectors.telegram import (
    TelegramAuthorizationStateKindV1,
    TelegramDialogSelectionPolicyV1,
    TelegramOnboardingAuthorityV1,
    TelegramOnboardingClientV1,
)
from fyralis.foundation import PrincipalId, SourceInstanceId, TenantId

FIXTURES = Path(__file__).parents[1] / "connectors" / "fixtures" / "telegram" / "contracts_v1"


class _Process:
    def __init__(self, *responses: bytes) -> None:
        self.responses = list(responses)
        self.requests: list[bytes] = []

    def exchange(self, request: bytes) -> bytes:
        self.requests.append(request)
        return self.responses.pop(0)


def _fixture(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


def _ready() -> bytes:
    return (
        b'{"authorization":{"state":"ready"},"method":"authorization_state","protocol_version":1}'
    )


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


def _service(process: _Process) -> TelegramOnboardingService:
    authority = _authority()
    return TelegramOnboardingService(
        authority,
        TelegramOnboardingClientV1(authority, process),
    )


def test_qr_login_is_available_to_operator_but_never_serialized() -> None:
    process = _Process(_fixture("authorization_qr.json"))
    service = _service(process)

    snapshot = service.connect_with_qr()

    assert snapshot.phase == "authenticating"
    assert (
        snapshot.authorization_state
        is TelegramAuthorizationStateKindV1.WAIT_OTHER_DEVICE_CONFIRMATION
    )
    assert service.qr_login_link().get_secret_value().startswith("tg://login?")
    assert "synthetic-ephemeral-login-token" not in snapshot.model_dump_json()
    assert "synthetic-ephemeral-login-token" not in repr(service)


def test_phone_code_and_password_are_accepted_only_for_matching_states() -> None:
    process = _Process(
        _fixture("authorization_code.json"),
        _fixture("authorization_password.json"),
        _ready(),
    )
    service = _service(process)

    service.connect_with_phone(SecretStr("+15550100001"))
    service.submit_code(SecretStr("12345"))
    service.submit_password(SecretStr("never-log-me"))

    assert service.snapshot().authorization_state is TelegramAuthorizationStateKindV1.READY
    serialized = service.snapshot().model_dump_json()
    assert "+15550100001" not in serialized
    assert "12345" not in serialized
    assert "never-log-me" not in serialized
    with pytest.raises(TelegramOnboardingError, match="does not expect an authentication code"):
        service.submit_code(SecretStr("99999"))


def test_ready_account_inventory_and_activation_are_authority_bound() -> None:
    process = _Process(
        _ready(),
        _fixture("account.json"),
        _fixture("dialogs_page.json"),
    )
    service = _service(process)

    inventoried = service.refresh()

    assert inventoried.phase == "selecting_scope"
    assert inventoried.account is not None
    assert inventoried.account.user_id == 900000001
    assert len(inventoried.dialogs) == 6
    assert [item.chat_id for item in inventoried.selected_dialogs] == [
        -100104,
        -100103,
        -106,
        -102,
    ]
    assert inventoried.unsupported_secret_chat_ids == (105,)

    installation = service.activate(
        policy=TelegramDialogSelectionPolicyV1(),
        direct_message_consent=False,
        non_private_allowed_principal_ids=(PrincipalId("principal:telegram-reader"),),
        telegram_terms_acknowledged=True,
    )

    assert installation.enabled is True
    assert installation.expected_account_user_id == 900000001
    assert installation.installation_generation == 3
    assert {item.chat_id for item in installation.dialog_audiences} == {
        item.chat_id for item in installation.selected_dialogs
    }
    assert all(
        item.allowed_principal_ids == ("principal:telegram-reader",)
        for item in installation.dialog_audiences
    )
    assert service.snapshot().phase == "connected"


def test_dm_activation_requires_explicit_consent_and_terms_acknowledgement() -> None:
    process = _Process(
        _ready(),
        _fixture("account.json"),
        _fixture("dialogs_page.json"),
    )
    service = _service(process)
    service.refresh()
    dm_policy = TelegramDialogSelectionPolicyV1(
        explicitly_included_dialog_ids=(101,),
    )

    with pytest.raises(TelegramOnboardingError, match="Telegram terms"):
        service.activate(
            policy=dm_policy,
            direct_message_consent=True,
            non_private_allowed_principal_ids=(PrincipalId("principal:reader"),),
            telegram_terms_acknowledged=False,
        )
    with pytest.raises(ValueError, match="direct-message consent"):
        service.activate(
            policy=dm_policy,
            direct_message_consent=False,
            non_private_allowed_principal_ids=(PrincipalId("principal:reader"),),
            telegram_terms_acknowledged=True,
        )


def test_inventory_rejects_cursor_cycles_and_duplicate_dialogs_across_pages() -> None:
    first = json.loads(_fixture("dialogs_page.json"))
    first["complete"] = False
    first["next_cursor"] = "page-2"
    second = json.loads(_fixture("dialogs_page.json"))
    second["request_cursor"] = "page-2"
    process = _Process(
        _ready(),
        _fixture("account.json"),
        json.dumps(first).encode(),
        json.dumps(second).encode(),
    )
    service = _service(process)

    with pytest.raises(TelegramOnboardingError, match="duplicate dialog"):
        service.refresh()


def test_loopback_http_supports_click_connect_without_leaking_login_secret_in_status() -> None:
    process = _Process(_fixture("authorization_qr.json"))
    service = _service(process)
    app = TelegramOnboardingHttpApp(service)

    connected = app.handle(
        "POST",
        "/telegram/connect/qr",
        f"csrf_token={service.csrf_token}".encode(),
    )
    status = app.handle("GET", "/api/status")
    page = app.handle("GET", "/")

    assert connected.status == 303
    assert status.status == 200
    assert b"synthetic-ephemeral-login-token" not in status.body
    assert b"Open Telegram" in page.body
    assert b"tg://login?token=synthetic-ephemeral-login-token" in page.body
    assert page.headers["Cache-Control"] == "no-store"


def test_activation_callback_writes_only_the_reference_based_installation(tmp_path: Path) -> None:
    import socket
    from http.client import HTTPConnection, HTTPResponse
    from threading import Thread

    from fyralis.app.telegram_onboarding_http import build_telegram_onboarding_server

    process = _Process(
        _ready(),
        _fixture("account.json"),
        _fixture("dialogs_page.json"),
    )
    service = _service(process)
    service.refresh()
    output = tmp_path / "telegram-installation.json"
    app = TelegramOnboardingHttpApp(
        service,
        on_activation=lambda value: write_telegram_installation_v1(output, value),
    )
    selected = "&".join(f"dialog_id={item.chat_id}" for item in service.snapshot().selected_dialogs)
    form = (
        f"csrf_token={service.csrf_token}&{selected}&"
        "audience_principal_id=principal%3Areader&"
        "telegram_terms_acknowledged=yes"
    ).encode()

    with socket.socket() as reservation:
        reservation.bind(("127.0.0.1", 0))
        port = reservation.getsockname()[1]
    server = build_telegram_onboarding_server(app, host="127.0.0.1", port=port)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    before = tuple(process.requests)
    try:
        with socket.create_connection(server.server_address, timeout=2) as partial:
            partial.sendall(
                f"POST /telegram/activate HTTP/1.0\r\nContent-Length: {len(form) + 3}\r\n\r\n".encode()
                + form
            )
            partial.shutdown(socket.SHUT_WR)
            response = HTTPResponse(partial)
            response.begin()
            assert response.status == 400
            assert b"resend the complete request" in response.read()
        assert not output.exists() and tuple(process.requests) == before
        corrected = HTTPConnection(*server.server_address, timeout=2)
        try:
            corrected.request(
                "POST",
                "/telegram/activate",
                form.replace(service.csrf_token.encode(), b"wrong-csrf"),
            )
            denied = corrected.getresponse()
            assert denied.status == 400
            denied.read()
            assert not output.exists() and tuple(process.requests) == before
            corrected.request("POST", "/telegram/activate", form)
            response = corrected.getresponse()
            assert response.status == 303
            response.read()
        finally:
            corrected.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
    assert output.stat().st_mode & 0o777 == 0o600
    raw = output.read_text()
    assert '"enabled":true' in raw
    assert "FYRALIS_TELEGRAM_API_HASH" in raw
    assert "synthetic-ephemeral-login-token" not in raw
    assert "api-hash" not in raw


def test_cli_rejects_non_loopback_before_loading_native_runtime(tmp_path: Path) -> None:
    error = io.StringIO()

    result = cli_main(
        (
            "telegram-onboarding",
            "--host",
            "0.0.0.0",
            "--authority",
            str(tmp_path / "authority.json"),
            "--library",
            str(tmp_path / "libtdjson.so"),
            "--native-pin",
            str(tmp_path / "pin.json"),
            "--session-root",
            str(tmp_path / "session"),
            "--output",
            str(tmp_path / "installation.json"),
        ),
        stderr=error,
    )

    assert result == 78
    assert "127.0.0.1" in error.getvalue()
