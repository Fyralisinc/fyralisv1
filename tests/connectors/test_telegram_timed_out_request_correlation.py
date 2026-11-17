"""Unqualified real JSON-client boundary: timeout then exact late correlated reply."""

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
