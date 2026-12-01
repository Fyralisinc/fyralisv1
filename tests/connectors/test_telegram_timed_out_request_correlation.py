"""Native JSON-client boundary: resume one timed-out command with exact reply custody."""

import json

import pytest

from fyralis.connectors.telegram.errors import TelegramOwnerFailureCodeV1
from fyralis.connectors.telegram.tdlib import TDLibJsonClientV1, TelegramTDLibRuntimeError


class LateBinding:
    def __init__(self):
        self.sent = []
        self.frames = [
            None,
            json.dumps(
                {"@type": "user", "id": 501, "@client_id": 17, "@extra": "fyralis:17:1"}
            ).encode(),
        ]

    def create_client_id(self):
        return 17

    def send(self, client_id, raw):
        self.sent.append(json.loads(raw))

    def receive(self, timeout_seconds):
        return self.frames.pop(0) if self.frames else None


def test_exact_late_reply_after_timeout_can_complete_same_original_request_without_resend():
    binding = LateBinding()
    client = TDLibJsonClientV1(binding, max_response_bytes=1024, max_buffered_updates=2)
    request = {"@type": "getUser", "user_id": 501}
    with pytest.raises(TelegramTDLibRuntimeError) as caught:
        client.request_exact(request, timeout_seconds=1)
    assert caught.value.failure_code == TelegramOwnerFailureCodeV1.TIMEOUT
    reply = client.request_exact(request, timeout_seconds=1)
    assert reply.value["id"] == 501
    assert len(binding.sent) == 1


def test_exact_late_reply_after_timeout_is_not_foreign_update_on_following_poll():
    binding = LateBinding()
    client = TDLibJsonClientV1(binding, max_response_bytes=1024, max_buffered_updates=2)
    with pytest.raises(TelegramTDLibRuntimeError):
        client.request_exact({"@type": "getUser", "user_id": 501}, timeout_seconds=1)
    assert client.poll_update_exact(timeout_seconds=0) is None
    reply = client.request_exact({"@type": "getUser", "user_id": 501}, timeout_seconds=1)
    assert reply.value["id"] == 501
    assert len(binding.sent) == 1


def test_different_command_rejects_before_io_then_original_request_completes():
    binding = LateBinding()
    client = TDLibJsonClientV1(binding, max_response_bytes=1024, max_buffered_updates=2)
    original = {"@type": "getUser", "user_id": 501}
    with pytest.raises(TelegramTDLibRuntimeError):
        client.request_exact(original, timeout_seconds=1)
    before = list(binding.frames)
    with pytest.raises(TelegramTDLibRuntimeError, match="outstanding request"):
        client.request_exact({"@type": "getUser", "user_id": 502}, timeout_seconds=1)
    assert binding.frames == before and len(binding.sent) == 1
    expected_raw = binding.frames[0]
    reply = client.request_exact(dict(reversed(list(original.items()))), timeout_seconds=1)
    assert reply.raw == expected_raw and len(binding.sent) == 1


@pytest.mark.parametrize("via_poll", [False, True])
@pytest.mark.parametrize("extra", ["fyralis:17:2", "foreign:17:1", None])
def test_unclaimed_or_future_reply_is_never_adopted_as_timed_out_reply(via_poll, extra):
    binding = LateBinding()
    binding.frames[1] = json.dumps(
        {"@type": "user", "id": 501, "@client_id": 17, "@extra": extra}
    ).encode()
    client = TDLibJsonClientV1(binding, max_response_bytes=1024, max_buffered_updates=2)
    original = {"@type": "getUser", "user_id": 501}
    with pytest.raises(TelegramTDLibRuntimeError):
        client.request_exact(original, timeout_seconds=1)
    with pytest.raises(TelegramTDLibRuntimeError) as rejected:
        if via_poll:
            client.poll_update_exact(timeout_seconds=0)
        else:
            client.request_exact(original, timeout_seconds=1)
    assert rejected.value.failure_code == TelegramOwnerFailureCodeV1.INTERNAL
    assert len(binding.sent) == 1


def test_repeated_timeout_keeps_one_token_and_late_reply_does_not_consume_update_capacity():
    binding = LateBinding()
    exact = binding.frames.pop()
    update = b'{"@client_id":17,"@type":"updateNewMessage","message":{"id":7002}}'
    binding.frames += [update, None, exact]
    client = TDLibJsonClientV1(binding, max_response_bytes=1024, max_buffered_updates=1)
    original = {"@type": "getUser", "user_id": 501}
    for _ in range(2):
        with pytest.raises(TelegramTDLibRuntimeError) as caught:
            client.request_exact(original, timeout_seconds=1)
        assert caught.value.failure_code == TelegramOwnerFailureCodeV1.TIMEOUT
    assert len(binding.sent) == 1
    assert client.poll_update_exact(timeout_seconds=0).raw == update
    assert client.poll_update_exact(timeout_seconds=0) is None
    assert client.request_exact(original, timeout_seconds=1).raw == exact
    assert len(binding.sent) == 1


@pytest.mark.parametrize("code", [401, 403])
def test_late_native_authority_error_keeps_original_error_bytes(code):
    binding = LateBinding()
    raw = json.dumps(
        {
            "@type": "error",
            "code": code,
            "message": "denied",
            "@client_id": 17,
            "@extra": "fyralis:17:1",
        }
    ).encode()
    binding.frames[1] = raw
    client = TDLibJsonClientV1(binding, max_response_bytes=1024, max_buffered_updates=2)
    original = {"@type": "getUser", "user_id": 501}
    with pytest.raises(TelegramTDLibRuntimeError):
        client.request_exact(original, timeout_seconds=1)
    assert client.poll_update_exact(timeout_seconds=0) is None
    reply = client.request_exact(original, timeout_seconds=1)
    assert reply.raw == raw and reply.value["code"] == code
    assert len(binding.sent) == 1
