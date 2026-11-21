"""Pinned known no-op admission before the bounded selected-work queue."""

from __future__ import annotations

import io
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from pydantic import SecretStr

from fyralis.connectors.telegram import tdlib_owner_cli as cli
from fyralis.connectors.telegram.errors import TelegramOwnerFailureCodeV1, TelegramUpdateCategoryV1
from fyralis.connectors.telegram.tdlib import (
    TDLibJsonClientV1,
    TDLibNativePinV1,
    TelegramTDLibRuntimeError,
)
from tests.connectors.test_telegram_contracts import _authority

KINDS = (
    "updateOption",
    "updateConnectionState",
    "updateChatNotificationSettings",
    "updateScopeNotificationSettings",
    "updateReactionNotificationSettings",
    "updateDefaultBackground",
    "updateLanguagePackStrings",
    "updateDefaultReactionType",
)
WORK = (
    "updateAuthorizationState",
    "updateUser",
    "updateNewChat",
    "updateBasicGroup",
    "updateSupergroup",
    "updateChatReadInbox",
    "updateChatPermissions",
    "updateNewMessage",
    "updateMessageContent",
    "updateDeleteMessages",
    "updateUnknownFuture",
)


def test_authenticated_cli_bootstrap_known_metadata_burst_reaches_ready_and_preserves_work(
    tmp_path, monkeypatch
):
    class Binding:
        version = "1.8.69"

        def __init__(self, *args):
            self.responses = []
            self.burst = True
            self.work = []

        def create_client_id(self):
            return 17

        def send(self, client, raw):
            command = json.loads(raw)
            if self.burst:
                self.responses.extend(
                    json.dumps({"@client_id": 17, "@type": kind}).encode()
                    for _ in range(30)
                    for kind in KINDS
                )
                self.work = [
                    json.dumps({"@client_id": 17, "@type": kind, "ordinal": index}).encode()
                    for index, kind in enumerate(WORK)
                ]
                self.responses.extend(self.work)
                self.burst = False
            self.responses.append(
                json.dumps(
                    {
                        "@client_id": 17,
                        "@extra": command["@extra"],
                        "@type": "authorizationStateReady",
                    }
                ).encode()
            )

        def receive(self, timeout):
            return self.responses.pop(0) if self.responses else None

    pin = TDLibNativePinV1(
        library_sha256="a" * 64,
        source_commit="4c6377aa7386c39217878a9a56d581922ad37ca4",
        expected_version="1.8.69",
        target_platform="linux/amd64",
    )
    authority = _authority().model_copy(
        update={"limits": _authority().limits.model_copy(update={"max_updates_per_batch": 20})}
    )
    monkeypatch.setattr(
        cli,
        "_arguments",
        lambda: SimpleNamespace(
            configuration=Path("/unused"),
            library=Path("/unused"),
            native_pin=Path("/unused"),
            session_root=tmp_path / "synthetic-session",
            application_version="test",
        ),
    )
    monkeypatch.setattr(cli, "_configuration", lambda _: authority)
    monkeypatch.setattr(cli, "load_tdlib_native_pin_v1", lambda _: pin)
    monkeypatch.setattr(
        cli, "_secret", lambda name: SecretStr("123456" if name.endswith("API_ID") else "a" * 64)
    )
    monkeypatch.setattr(cli, "TDLibJsonBindingV1", Binding)
    clients = []
    real_client = cli.TDLibJsonClientV1

    def client(*args, **kwargs):
        result = real_client(*args, **kwargs)
        clients.append(result)
        return result

    monkeypatch.setattr(cli, "TDLibJsonClientV1", client)
    output = io.BytesIO()
    monkeypatch.setattr(
        cli.sys,
        "stdin",
        io.TextIOWrapper(io.BytesIO(b'{"protocol_version":1,"method":"authorization_state"}\n')),
    )
    monkeypatch.setattr(cli.sys, "stdout", io.TextIOWrapper(output))
    assert cli.main() == 0
    frames = [json.loads(line) for line in output.getvalue().splitlines()]
    assert frames[0]["schema_version"] == "fyralis-telegram-tdlib-owner-handshake-v1"
    assert frames[1]["authorization"]["state"] == "ready"
    retained = [clients[0].poll_update_exact(timeout_seconds=0).raw]
    assert retained == [
        item
        for item in clients[0]._binding.work
        if json.loads(item)["@type"] == "updateAuthorizationState"
    ]
    assert clients[0]._max_buffered_updates == 20


@pytest.mark.parametrize("kind", WORK)
def test_work_auth_access_and_unknown_overflow_remain_twenty_with_safe_histogram(kind):
    class Binding:
        def create_client_id(self):
            return 17

        def send(self, client, raw):
            pass

        def receive(self, timeout):
            return json.dumps(
                {"@client_id": 17, "@type": kind, "message": "PRIVATE-BODY-CANARY"}
            ).encode()

    client = TDLibJsonClientV1(
        Binding(), max_response_bytes=1024, max_buffered_updates=20, discard_non_work_updates=True
    )
    with pytest.raises(TelegramTDLibRuntimeError) as caught:
        client.request({"@type": "getAuthorizationState"}, timeout_seconds=1)
    assert caught.value.failure_code is TelegramOwnerFailureCodeV1.BUFFER_LIMIT
    assert len(client._updates) == 20
    assert sum(caught.value.buffer_counts.values()) == 21
    assert all(
        isinstance(category, TelegramUpdateCategoryV1) for category in caught.value.buffer_counts
    )
    if kind == "updateUnknownFuture":
        assert caught.value.buffer_counts == {TelegramUpdateCategoryV1.OTHER: 21}


def test_known_nonwork_only_flood_cannot_extend_original_request_deadline(monkeypatch):
    class Binding:
        def create_client_id(self):
            return 17

        def send(self, client, raw):
            pass

        def receive(self, timeout):
            return b'{"@client_id":17,"@type":"updateChatNotificationSettings"}'

    times = iter([0.0, 0.5, 1.1])
    monkeypatch.setattr("fyralis.connectors.telegram.tdlib.time.monotonic", lambda: next(times))
    client = TDLibJsonClientV1(
        Binding(), max_response_bytes=1024, max_buffered_updates=20, discard_non_work_updates=True
    )
    with pytest.raises(TelegramTDLibRuntimeError) as caught:
        client.request({"@type": "getAuthorizationState"}, timeout_seconds=1)
    assert caught.value.failure_code is TelegramOwnerFailureCodeV1.TIMEOUT
    assert caught.value.buffer_counts is None and not client._updates


def test_known_housekeeping_with_foreign_correlation_is_never_discarded():
    class Binding:
        def create_client_id(self):
            return 17

        def send(self, client, raw):
            pass

        def receive(self, timeout):
            return b'{"@client_id":17,"@extra":"foreign","@type":"updateConnectionState"}'

    client = TDLibJsonClientV1(
        Binding(), max_response_bytes=1024, max_buffered_updates=20, discard_non_work_updates=True
    )
    with pytest.raises(TelegramTDLibRuntimeError, match="correlation changed"):
        client.request({"@type": "getAuthorizationState"}, timeout_seconds=1)
