"""Aggregate TDLib exchange budget and selected-unit transient recovery, provider-free."""

from __future__ import annotations

import pytest

from fyralis.connectors.telegram import tdlib_adapter
from fyralis.connectors.telegram.errors import (
    TelegramOwnerFailureCodeV1,
    TelegramProcessRuntimeError,
)
from tests.connectors.test_telegram_tdlib_adapter import _exact, _user
from tests.connectors.test_telegram_update_batch_bounds import (
    CountingTDLib,
    acquisition,
    configuration,
    deletion,
    payload,
)


def chat():
    return _exact(
        {
            "@type": "chat",
            "id": -100103,
            "title": "selected",
            "type": {"@type": "chatTypeSupergroup", "supergroup_id": 103},
        }
    )


def current(*, user=False):
    return _exact(
        {
            "@type": "message",
            "chat_id": -100103,
            "id": 7002,
            "date": 1793265600,
            "sender_id": {"@type": "messageSenderUser", "user_id": 501}
            if user
            else {"@type": "messageSenderChat", "chat_id": -100103},
            "content": {
                "@type": "messageText",
                "text": {"text": "Original selected body", "entities": []},
            },
        }
    )


def edit():
    return _exact({"@type": "updateMessageEdited", "chat_id": -100103, "message_id": 7002})


class ScriptedFaultTDLib(CountingTDLib):
    def __init__(self, *replies, updates=None):
        super().__init__(updates=updates)
        self.replies = list(replies)
        self.timeouts = []

    def request_exact(self, payload, *, timeout_seconds):
        self.requests.append(dict(payload))
        self.timeouts.append(timeout_seconds)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


def timeout():
    return TelegramProcessRuntimeError(
        "synthetic bounded request timeout", failure_code=TelegramOwnerFailureCodeV1.TIMEOUT
    )


def test_aggregate_enrichment_stops_before_existing_sixty_second_exchange_budget(monkeypatch):
    class Clock:
        now = 0.0

        def monotonic(self):
            return self.now

    clock = Clock()
    monkeypatch.setattr(tdlib_adapter.time, "monotonic", clock.monotonic)

    class Slow(ScriptedFaultTDLib):
        def request_exact(self, payload, *, timeout_seconds):
            # Each individual successful call stays below its ten-second bound.
            if timeout_seconds < 9:
                clock.now += timeout_seconds
                self.requests.append(dict(payload))
                self.timeouts.append(timeout_seconds)
                raise timeout()
            clock.now += 9
            return super().request_exact(payload, timeout_seconds=timeout_seconds)

    client = Slow(
        chat(),
        *[current() for _ in range(7)],
        updates=[deletion(1)] + [edit() for _ in range(7)] + [None],
    )
    page = acquisition(client, configuration(updates=20)).fetch_update_batch()
    assert page.item_count >= 1
    assert clock.now < 60, {"elapsed": clock.now, "requests": len(client.requests)}
    assert max(client.timeouts) <= 10


@pytest.mark.parametrize("failed_operation", ["getMessage", "getUser"])
def test_valid_prefix_survives_later_transient_then_original_unit_completes(failed_operation):
    message = current(user=failed_operation == "getUser")
    replies = (
        [chat(), timeout(), message]
        if failed_operation == "getMessage"
        else [chat(), message, timeout(), _exact(_user())]
    )
    client = ScriptedFaultTDLib(*replies, updates=[deletion(1), edit(), None])
    api = acquisition(client, configuration(updates=2))
    first = api.fetch_update_batch()
    assert [e["resource_id"] for e in payload(first)["events"]] == [1]
    second = api.fetch_update_batch(cursor=first.next_cursor)
    provider = payload(second)
    assert [m["id"] for m in provider["messages"]] == [7002]
    assert provider["messages"][0]["text"] == "Original selected body"
    assert sum(r["@type"] == "getMessage" for r in client.requests) == (
        2 if failed_operation == "getMessage" else 1
    )
    assert sum(r["operation"] == "updateMessageEdited" for r in provider["native_responses"]) == 1


@pytest.mark.parametrize(
    "failure",
    [
        TelegramProcessRuntimeError(
            "safe auth denial",
            failure_code=TelegramOwnerFailureCodeV1.NATIVE_REJECTED,
            native_error_code=401,
        ),
        TelegramProcessRuntimeError("unknown internal failure"),
    ],
)
def test_authority_or_unknown_failure_never_returns_healthy_partial_prefix(failure):
    client = ScriptedFaultTDLib(chat(), failure, updates=[deletion(1), edit(), None])
    with pytest.raises(TelegramProcessRuntimeError) as caught:
        acquisition(client, configuration(updates=2)).fetch_update_batch()
    assert caught.value is failure


def test_empty_prefix_timeout_retains_original_frame_and_requires_exact_issued_cursor():
    client = ScriptedFaultTDLib(chat(), timeout(), current(), updates=[edit(), None])
    api = acquisition(client, configuration(updates=2))
    first = api.fetch_update_batch()
    assert first.item_count == 0 and not first.complete and first.next_cursor
    polled = client.polls
    requests = len(client.requests)
    for dropped in [None, "updates:initial", first.next_cursor + "0"]:
        with pytest.raises(TelegramProcessRuntimeError, match="continuation"):
            api.fetch_update_batch(cursor=dropped)
        assert client.polls == polled and len(client.requests) == requests
    second = api.fetch_update_batch(cursor=first.next_cursor)
    provider = payload(second)
    assert [m["id"] for m in provider["messages"]] == [7002]
    assert {r["operation"] for r in provider["native_responses"]} >= {
        "updateMessageEdited",
        "getChat",
        "getMessage",
    }


def test_fatal_update_fault_stays_fenced_on_same_adapter_without_more_effects():
    failure = TelegramProcessRuntimeError(
        "safe access denial",
        failure_code=TelegramOwnerFailureCodeV1.NATIVE_REJECTED,
        native_error_code=403,
    )
    client = ScriptedFaultTDLib(chat(), failure, current(), updates=[deletion(1), edit(), None])
    api = acquisition(client, configuration(updates=2))
    for _ in range(2):
        with pytest.raises(TelegramProcessRuntimeError) as caught:
            api.fetch_update_batch()
        assert caught.value is failure
        assert len(client.requests) == 2 and client.polls == 2


def test_total_budget_reserves_serialization_and_next_cycle_retries_original_unit(monkeypatch):
    class Clock:
        now = 0.0

        def monotonic(self):
            return self.now

    clock = Clock()
    monkeypatch.setattr(tdlib_adapter.time, "monotonic", clock.monotonic)
    encode = tdlib_adapter._canonical_bytes

    def serialization(value):
        wire = encode(value)
        clock.now += 0.05
        return wire

    monkeypatch.setattr(tdlib_adapter, "_canonical_bytes", serialization)

    class Slow(ScriptedFaultTDLib):
        def request_exact(self, payload, *, timeout_seconds):
            if timeout_seconds < 9:
                clock.now += timeout_seconds
                self.requests.append(dict(payload))
                self.timeouts.append(timeout_seconds)
                raise timeout()
            clock.now += 9
            return super().request_exact(payload, timeout_seconds=timeout_seconds)

    client = Slow(
        chat(),
        *[current() for _ in range(7)],
        updates=[deletion(1)] + [edit() for _ in range(7)] + [None],
    )
    api = acquisition(client, configuration(updates=20))
    first = api.fetch_update_batch()
    assert 59 <= clock.now < 60
    assert not first.complete and first.next_cursor
    assert client.timeouts[-1] < 10
    before = clock.now
    final = api.fetch_update_batch(cursor=first.next_cursor)
    assert final.complete and clock.now - before < 60
    assert payload(final)["messages"][0]["id"] == 7002


def test_versioned_timeout_marker_never_forges_success_or_pending_authority():
    import copy

    from fyralis.connectors.telegram.custody import telegram_raw_page_bundle_v1
    from fyralis.connectors.telegram.errors import TelegramAcquisitionError
    from fyralis.connectors.telegram.lifecycle import normalize_telegram_lifecycle_updates_v1
    from fyralis.connectors.telegram.types import TelegramRawPageResponseV1
    from fyralis.connectors.telegram.update_slicing import validate_telegram_delete_slice_v1

    config = configuration(updates=2)
    client = ScriptedFaultTDLib(chat(), timeout(), current(), updates=[edit(), None])
    api = acquisition(client, config)
    partial = api.fetch_update_batch()
    assert (
        normalize_telegram_lifecycle_updates_v1(
            telegram_raw_page_bundle_v1(config, partial), config, collection_version=1
        )
        == ()
    )
    process = TelegramRawPageResponseV1.model_validate_json(partial.raw_response)
    original = payload(partial)
    forged = copy.deepcopy(original)
    forged["transport_sequence"] = forged["transport_sequence"].replace("TIMEOUT", "HEALTHY")
    with pytest.raises(TelegramAcquisitionError, match="yield cursor"):
        validate_telegram_delete_slice_v1(forged, process, maximum_ids=2)
    corrected = api.fetch_update_batch(cursor=partial.next_cursor)
    validated = payload(corrected)
    response = TelegramRawPageResponseV1.model_validate_json(corrected.raw_response)
    validate_telegram_delete_slice_v1(validated, response, maximum_ids=2)
    assert validated["messages"][0]["id"] == 7002
