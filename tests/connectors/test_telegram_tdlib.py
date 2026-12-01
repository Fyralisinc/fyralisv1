from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import cast

import pytest

from fyralis.connectors.telegram.tdlib import (
    TDLibJsonBindingV1,
    TDLibJsonClientV1,
    TDLibNativePinV1,
    TelegramTDLibRuntimeError,
)


class FakeFunction:
    def __init__(self, result: bytes | None = None) -> None:
        self.result = result
        self.calls: list[tuple[object, ...]] = []
        self.argtypes: object = None
        self.restype: object = None

    def __call__(self, *arguments: object) -> bytes | None:
        self.calls.append(arguments)
        return self.result


class FakeTDLib:
    def __init__(
        self,
        response: bytes | None = None,
        *,
        received: list[bytes | None] | None = None,
    ) -> None:
        self.td_create_client_id = FakeFunction(17)  # type: ignore[arg-type]
        self.td_send = FakeFunction()
        self.td_receive = ReceivingFunction(received or [])
        self.td_execute = FakeFunction(response)


class ReceivingFunction(FakeFunction):
    def __init__(self, received: list[bytes | None]) -> None:
        super().__init__()
        self._received = list(received)

    def __call__(self, *arguments: object) -> bytes | None:
        self.calls.append(arguments)
        return self._received.pop(0) if self._received else None


class ReceivingFakeTDLib(FakeTDLib):
    def __init__(self, response: bytes, received: list[bytes | None]) -> None:
        super().__init__(response, received=received)


def _pin(path: Path) -> TDLibNativePinV1:
    return TDLibNativePinV1(
        library_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
        source_commit="4c6377aa7386c39217878a9a56d581922ad37ca4",
        expected_version="1.8.69",
        target_platform="linux/amd64",
    )


def test_tdlib_binding_verifies_bytes_platform_and_native_version(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    library = tmp_path / "libtdjson.so"
    library.write_bytes(b"synthetic native library")
    fake = FakeTDLib(b'{"@type":"optionValueString","value":"1.8.69"}')
    monkeypatch.setattr("fyralis.connectors.telegram.tdlib.ctypes.CDLL", lambda _: fake)
    monkeypatch.setattr("fyralis.connectors.telegram.tdlib.platform.system", lambda: "Linux")
    monkeypatch.setattr("fyralis.connectors.telegram.tdlib.platform.machine", lambda: "x86_64")

    binding = TDLibJsonBindingV1(library, _pin(library))

    assert binding.version == "1.8.69"
    request = json.loads(cast(bytes, fake.td_execute.calls[0][0]))
    assert request == {"@type": "getOption", "name": "version"}
    assert "1.8.69" in repr(binding)
    assert str(library) not in repr(binding)


def test_tdlib_binding_fails_closed_on_substitution_or_wrong_version(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    library = tmp_path / "libtdjson.so"
    library.write_bytes(b"synthetic native library")
    pin = _pin(library)
    library.write_bytes(b"substituted")

    with pytest.raises(TelegramTDLibRuntimeError, match="digest"):
        TDLibJsonBindingV1(library, pin)

    pin = _pin(library)
    fake = FakeTDLib(b'{"@type":"optionValueString","value":"different"}')
    monkeypatch.setattr("fyralis.connectors.telegram.tdlib.ctypes.CDLL", lambda _: fake)
    monkeypatch.setattr("fyralis.connectors.telegram.tdlib.platform.system", lambda: "Linux")
    monkeypatch.setattr("fyralis.connectors.telegram.tdlib.platform.machine", lambda: "x86_64")
    with pytest.raises(TelegramTDLibRuntimeError, match="version"):
        TDLibJsonBindingV1(library, pin)


def test_tdlib_client_correlates_response_and_preserves_unsolicited_update(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    library = tmp_path / "libtdjson.so"
    library.write_bytes(b"synthetic native library")
    fake = ReceivingFakeTDLib(
        b'{"@type":"optionValueString","value":"1.8.69"}',
        [
            b'{"@client_id":17,"@type":"updateConnectionState","state":{"@type":"connectionStateReady"}}',
            b'{"@client_id":17,"@extra":"fyralis:17:1","@type":"ok"}',
        ],
    )
    monkeypatch.setattr("fyralis.connectors.telegram.tdlib.ctypes.CDLL", lambda _: fake)
    monkeypatch.setattr("fyralis.connectors.telegram.tdlib.platform.system", lambda: "Linux")
    monkeypatch.setattr("fyralis.connectors.telegram.tdlib.platform.machine", lambda: "x86_64")
    binding = TDLibJsonBindingV1(library, _pin(library))
    client = TDLibJsonClientV1(binding, max_response_bytes=1024, max_buffered_updates=2)

    exact = client.request_exact({"@type": "getMe"}, timeout_seconds=1)
    assert exact.raw == b'{"@client_id":17,"@extra":"fyralis:17:1","@type":"ok"}'
    assert exact.value == {
        "@client_id": 17,
        "@extra": "fyralis:17:1",
        "@type": "ok",
    }
    assert json.loads(cast(bytes, fake.td_send.calls[0][1])) == {
        "@extra": "fyralis:17:1",
        "@type": "getMe",
    }
    assert client.poll_update(timeout_seconds=0) == {
        "@client_id": 17,
        "@type": "updateConnectionState",
        "state": {"@type": "connectionStateReady"},
    }


def test_tdlib_client_fails_closed_on_bad_framing_or_update_overflow(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    library = tmp_path / "libtdjson.so"
    library.write_bytes(b"synthetic native library")
    update = b'{"@client_id":17,"@type":"updateConnectionState"}'
    fake = ReceivingFakeTDLib(
        b'{"@type":"optionValueString","value":"1.8.69"}',
        [update, update],
    )
    monkeypatch.setattr("fyralis.connectors.telegram.tdlib.ctypes.CDLL", lambda _: fake)
    monkeypatch.setattr("fyralis.connectors.telegram.tdlib.platform.system", lambda: "Linux")
    monkeypatch.setattr("fyralis.connectors.telegram.tdlib.platform.machine", lambda: "x86_64")
    client = TDLibJsonClientV1(
        TDLibJsonBindingV1(library, _pin(library)),
        max_response_bytes=1024,
        max_buffered_updates=1,
    )

    with pytest.raises(TelegramTDLibRuntimeError, match="buffer"):
        client.request({"@type": "getMe"}, timeout_seconds=1)

    fake = ReceivingFakeTDLib(
        b'{"@type":"optionValueString","value":"1.8.69"}',
        [b"{" + (b"x" * 1024) + b"}"],
    )
    monkeypatch.setattr("fyralis.connectors.telegram.tdlib.ctypes.CDLL", lambda _: fake)
    client = TDLibJsonClientV1(
        TDLibJsonBindingV1(library, _pin(library)),
        max_response_bytes=1024,
        max_buffered_updates=1,
    )
    with pytest.raises(TelegramTDLibRuntimeError, match="size"):
        client.request({"@type": "getMe"}, timeout_seconds=1)


def test_tdlib_binding_allows_one_owner_and_rejects_nonstandard_json(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    library = tmp_path / "libtdjson.so"
    library.write_bytes(b"synthetic native library")
    fake = ReceivingFakeTDLib(
        b'{"@type":"optionValueString","value":"1.8.69"}',
        [b'{"@client_id":17,"@extra":"fyralis:17:1","@type":"ok","value":NaN}'],
    )
    monkeypatch.setattr("fyralis.connectors.telegram.tdlib.ctypes.CDLL", lambda _: fake)
    monkeypatch.setattr("fyralis.connectors.telegram.tdlib.platform.system", lambda: "Linux")
    monkeypatch.setattr("fyralis.connectors.telegram.tdlib.platform.machine", lambda: "x86_64")
    binding = TDLibJsonBindingV1(library, _pin(library))
    client = TDLibJsonClientV1(binding, max_response_bytes=1024, max_buffered_updates=1)

    with pytest.raises(TelegramTDLibRuntimeError, match="malformed JSON"):
        client.request({"@type": "getMe"}, timeout_seconds=1)
    with pytest.raises(TelegramTDLibRuntimeError, match="already has an owner"):
        TDLibJsonClientV1(binding, max_response_bytes=1024, max_buffered_updates=1)


def test_tdlib_bootstrap_option_burst_does_not_consume_content_buffer(tmp_path):
    from pydantic import SecretStr

    from fyralis.connectors.telegram.tdlib_session import (
        TDLibSessionBootstrapConfigV1,
        bootstrap_tdlib_session_v1,
        prepare_tdlib_session_root_v1,
    )

    class BootstrapBinding:
        def __init__(self):
            self.responses = []
            self.auth_requests = 0
            self.preserved = []

        def create_client_id(self):
            return 17

        def send(self, client_id, raw):
            command = json.loads(raw)
            extra = command["@extra"]
            # TDLib emits initial option updates before correlated bootstrap replies.
            self.responses.extend(
                json.dumps(
                    {
                        "@client_id": 17,
                        "@type": "updateOption",
                        "name": "synthetic_option",
                        "value": {"@type": "optionValueInteger", "value": index},
                    }
                ).encode()
                for index in range(50)
            )
            if command["@type"] == "getAuthorizationState":
                self.auth_requests += 1
                kind = (
                    "authorizationStateWaitTdlibParameters"
                    if self.auth_requests == 1
                    else "authorizationStateWaitPhoneNumber"
                )
                if self.auth_requests == 1:
                    self.preserved = [
                        {
                            "@client_id": 17,
                            "@type": "updateAuthorizationState",
                            "authorization_state": {"@type": kind},
                        },
                        {"@client_id": 17, "@type": "updateNewMessage", "message": {"id": 1}},
                        {
                            "@client_id": 17,
                            "@type": "updateMessageContent",
                            "chat_id": -102,
                            "message_id": 1,
                        },
                    ]
                    self.responses.extend(json.dumps(item).encode() for item in self.preserved)
            else:
                assert command["@type"] == "setTdlibParameters"
                kind = "ok"
            self.responses.append(
                json.dumps({"@client_id": 17, "@type": kind, "@extra": extra}).encode()
            )

        def receive(self, timeout):
            return self.responses.pop(0) if self.responses else None

    binding = BootstrapBinding()
    client = TDLibJsonClientV1(binding, max_response_bytes=8388608, max_buffered_updates=20)
    paths = prepare_tdlib_session_root_v1(tmp_path / "new-private-session")
    state = bootstrap_tdlib_session_v1(
        client,
        TDLibSessionBootstrapConfigV1(
            api_id=123456,
            api_hash=SecretStr("a" * 32),
            database_encryption_key=SecretStr("b" * 64),
            application_version="offline-bootstrap-test",
        ),
        paths,
    )
    assert state.value["@type"] == "authorizationStateWaitPhoneNumber"
    assert [client.poll_update(timeout_seconds=0) for _ in range(3)] == binding.preserved
    assert client.poll_update(timeout_seconds=0) is None


@pytest.mark.parametrize("kind", ["updateNewMessage", "updateMessageContent"])
def test_tdlib_content_update_overflow_still_rejects_at_original_twenty_bound(kind):
    class ContentBinding:
        def create_client_id(self):
            return 17

        def send(self, client_id, raw):
            self.responses = [json.dumps({"@client_id": 17, "@type": kind}).encode()] * 21

        def receive(self, timeout):
            return self.responses.pop(0) if self.responses else None

    client = TDLibJsonClientV1(
        ContentBinding(), max_response_bytes=8388608, max_buffered_updates=20
    )
    with pytest.raises(TelegramTDLibRuntimeError, match="buffer exceeded"):
        client.request({"@type": "getAuthorizationState"}, timeout_seconds=1)


def test_tdlib_option_only_flood_still_expires_original_request_deadline(monkeypatch):
    class OptionBinding:
        def create_client_id(self):
            return 17

        def send(self, client_id, raw):
            pass

        def receive(self, timeout):
            return (
                b'{"@client_id":17,"@type":"updateOption","name":"synthetic",'
                b'"value":{"@type":"optionValueEmpty"}}'
            )

    times = iter([0.0, 0.5, 1.1])
    monkeypatch.setattr("fyralis.connectors.telegram.tdlib.time.monotonic", lambda: next(times))
    client = TDLibJsonClientV1(OptionBinding(), max_response_bytes=1024, max_buffered_updates=20)
    with pytest.raises(TelegramTDLibRuntimeError, match="request timed out"):
        client.request({"@type": "getAuthorizationState"}, timeout_seconds=1)
