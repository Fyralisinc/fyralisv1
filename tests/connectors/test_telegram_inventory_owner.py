"""Inventory-only CLI instances are not the finalized selected-work consumer."""

import io
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from pydantic import SecretStr

from fyralis.connectors.telegram import tdlib_owner_cli as cli
from fyralis.connectors.telegram.tdlib import TDLibNativePinV1
from tests.connectors.test_telegram_contracts import _authority
from tests.connectors.test_telegram_normalization import _configuration


def run_cli(tmp_path, monkeypatch, model, burst_phase="loadChats", content=False):
    class Binding:
        version = "1.8.69"

        def __init__(self, *args):
            self.responses = []
            self.sent = False
            self.auth = []

        def create_client_id(self):
            return 17

        def send(self, client, raw):
            request = json.loads(raw)
            kind = request["@type"]
            if kind == burst_phase and not self.sent:
                self.sent = True
                names = (
                    ["updateNewMessage"] * 21
                    if content
                    else [
                        "updateChatLastMessage",
                        "updateChatPosition",
                        "updateUser",
                        "updateUnknownFuture",
                    ]
                    * 30
                )
                self.responses.extend(
                    json.dumps(
                        {"@client_id": 17, "@type": name, "private": "PRIVATE-CONTENT-CANARY"}
                    ).encode()
                    for name in names
                )
                if not content:
                    self.auth = [
                        json.dumps(
                            {
                                "@client_id": 17,
                                "@type": "updateAuthorizationState",
                                "authorization_state": {"@type": state},
                            }
                        ).encode()
                        for state in (
                            "authorizationStateWaitPhoneNumber",
                            "authorizationStateReady",
                        )
                    ]
                    self.responses.extend(self.auth)
            values = {
                "getAuthorizationState": {"@type": "authorizationStateReady"},
                "getMe": {
                    "@type": "user",
                    "id": 900000001,
                    "first_name": "Synthetic",
                    "type": {"@type": "userTypeRegular"},
                },
                "loadChats": {"@type": "ok"},
                "getChats": {"@type": "chats", "chat_ids": [-102], "total_count": 1},
                "getChat": {
                    "@type": "chat",
                    "id": -102,
                    "title": "Explicit current picker snapshot",
                    "type": {"@type": "chatTypePrivate", "user_id": 900000001},
                },
            }
            value = values[kind] | {"@client_id": 17, "@extra": request["@extra"]}
            self.responses.append(json.dumps(value).encode())

        def receive(self, timeout):
            return self.responses.pop(0) if self.responses else None

    pin = TDLibNativePinV1(
        library_sha256="a" * 64,
        source_commit="4c6377aa7386c39217878a9a56d581922ad37ca4",
        expected_version="1.8.69",
        target_platform="linux/amd64",
    )
    model = model.model_copy(
        update={"limits": model.limits.model_copy(update={"max_updates_per_batch": 20})}
    )
    monkeypatch.setattr(
        cli,
        "_arguments",
        lambda: SimpleNamespace(
            configuration=Path("/unused"),
            library=Path("/unused"),
            native_pin=Path("/unused"),
            session_root=tmp_path / "synthetic-private-root",
            application_version="test",
        ),
    )
    monkeypatch.setattr(cli, "_configuration", lambda _: model)
    monkeypatch.setattr(cli, "load_tdlib_native_pin_v1", lambda _: pin)
    monkeypatch.setattr(
        cli, "_secret", lambda name: SecretStr("123456" if name.endswith("API_ID") else "a" * 64)
    )
    monkeypatch.setattr(cli, "TDLibJsonBindingV1", Binding)
    clients = []
    original = cli.TDLibJsonClientV1

    def client(*args, **kwargs):
        result = original(*args, **kwargs)
        clients.append(result)
        return result

    monkeypatch.setattr(cli, "TDLibJsonClientV1", client)
    requests = b"".join(
        json.dumps({"protocol_version": 1, "method": method}).encode() + b"\n"
        for method in ("authorization_state", "account_identity", "dialog_page")
    )
    output = io.BytesIO()
    monkeypatch.setattr(cli.sys, "stdin", io.TextIOWrapper(io.BytesIO(requests)))
    monkeypatch.setattr(cli.sys, "stdout", io.TextIOWrapper(output))
    result = cli.main()
    return result, [json.loads(line) for line in output.getvalue().splitlines()], clients[0]


@pytest.mark.parametrize("phase", ["getAuthorizationState", "loadChats"])
def test_authority_inventory_cli_bootstrap_and_dialog_burst_reach_explicit_picker(
    tmp_path, monkeypatch, phase
):
    result, frames, client = run_cli(tmp_path, monkeypatch, _authority(), phase)
    assert (
        result == 0 and frames[0]["schema_version"] == "fyralis-telegram-tdlib-owner-handshake-v1"
    )
    assert frames[1]["authorization"]["state"] == "ready"
    assert frames[2]["account"]["user_id"] == 900000001
    assert frames[3]["dialogs"][0]["title"] == "Explicit current picker snapshot"
    assert [
        client.poll_update_exact(timeout_seconds=0).raw for _ in range(2)
    ] == client._binding.auth
    assert client._max_buffered_updates == 20


@pytest.mark.parametrize("enabled", [False, True])
def test_finalized_prepared_and_active_cli_preserve_selected_work_overflow(
    tmp_path, monkeypatch, enabled
):
    result, frames, client = run_cli(
        tmp_path,
        monkeypatch,
        _configuration().model_copy(update={"enabled": enabled}),
        "getAuthorizationState",
        True,
    )
    assert result == 1 and frames[0]["failure_code"] == "BUFFER_LIMIT"
    assert frames[0]["buffer_counts"] == {"MESSAGE": 21}
    assert len(client._updates) == 20


@pytest.mark.parametrize("fault", ["correlation", "client", "bytes", "nonupdate"])
def test_inventory_discard_keeps_identity_correlation_byte_and_unknown_record_guards(fault):
    from fyralis.connectors.telegram.tdlib import TDLibJsonClientV1, TelegramTDLibRuntimeError

    class Binding:
        def create_client_id(self):
            return 17

        def send(self, client, raw):
            pass

        def receive(self, timeout):
            if fault == "bytes":
                return b"x" * 1025
            value = {"@client_id": 18 if fault == "client" else 17, "@type": "updateUnknownFuture"}
            if fault == "correlation":
                value["@extra"] = "foreign"
            if fault == "nonupdate":
                value["@type"] = "unexpectedResponse"
            return json.dumps(value).encode()

    client = TDLibJsonClientV1(
        Binding(), max_response_bytes=1024, max_buffered_updates=20, inventory_only=True
    )
    with pytest.raises(TelegramTDLibRuntimeError):
        client.request({"@type": "getAuthorizationState"}, timeout_seconds=1)
    assert not client._updates


def test_inventory_retains_qr_and_closed_auth_bytes_and_original_deadline(monkeypatch):
    from fyralis.connectors.telegram.tdlib import TDLibJsonClientV1, TelegramTDLibRuntimeError

    class Binding:
        def create_client_id(self):
            return 17

        def send(self, client, raw):
            token = json.loads(raw)["@extra"]
            self.auth = [
                json.dumps(
                    {
                        "@client_id": 17,
                        "@type": "updateAuthorizationState",
                        "authorization_state": state,
                    }
                ).encode()
                for state in (
                    {
                        "@type": "authorizationStateWaitOtherDeviceConfirmation",
                        "link": "tg://login?token=synthetic",
                    },
                    {"@type": "authorizationStateClosed"},
                )
            ]
            self.responses = [
                b'{"@client_id":17,"@type":"updateUnknownFuture"}',
                *self.auth,
                json.dumps(
                    {"@client_id": 17, "@extra": token, "@type": "authorizationStateClosed"}
                ).encode(),
            ]

        def receive(self, timeout):
            return self.responses.pop(0)

    binding = Binding()
    client = TDLibJsonClientV1(
        binding, max_response_bytes=1024, max_buffered_updates=20, inventory_only=True
    )
    assert (
        client.request({"@type": "getAuthorizationState"}, timeout_seconds=1)["@type"]
        == "authorizationStateClosed"
    )
    assert [client.poll_update_exact(timeout_seconds=0).raw for _ in range(2)] == binding.auth

    class Flood(Binding):
        def receive(self, timeout):
            return b'{"@client_id":17,"@type":"updateUnknownFuture"}'

    times = iter([0.0, 0.5, 1.1])
    monkeypatch.setattr("fyralis.connectors.telegram.tdlib.time.monotonic", lambda: next(times))
    with pytest.raises(TelegramTDLibRuntimeError, match="request timed out"):
        TDLibJsonClientV1(
            Flood(), max_response_bytes=1024, max_buffered_updates=20, inventory_only=True
        ).request({"@type": "getAuthorizationState"}, timeout_seconds=1)
