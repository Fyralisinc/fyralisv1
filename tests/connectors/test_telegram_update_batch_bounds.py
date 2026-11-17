"""Physical TDLib update work and pre-custody recovery; no provider/session calls."""

from __future__ import annotations

import base64
import hashlib
import json

from fyralis.connectors.telegram.client import TelegramAcquisitionClientV1
from fyralis.connectors.telegram.tdlib_adapter import (
    TelegramTDLibAdapterError,
    TelegramTDLibProcessAdapterV1,
)
from fyralis.connectors.telegram.types import TelegramRawPageResponseV1
from tests.connectors.test_telegram_normalization import _configuration
from tests.connectors.test_telegram_tdlib_adapter import ScriptedTDLib, _exact


class CountingTDLib(ScriptedTDLib):
    polls = 0

    def poll_update_exact(self, *, timeout_seconds):
        self.polls += 1
        return super().poll_update_exact(timeout_seconds=timeout_seconds)


def configuration(*, updates=2, maximum_bytes=8_388_608):
    config = _configuration()
    return config.model_copy(
        update={
            "limits": config.limits.model_copy(
                update={
                    "max_updates_per_batch": updates,
                    "max_process_response_bytes": maximum_bytes,
                }
            )
        }
    )


def acquisition(client, config):
    return TelegramAcquisitionClientV1(
        config, TelegramTDLibProcessAdapterV1(client, config), current_configuration=lambda: config
    )


def deletion(*ids):
    return _exact(
        {
            "@type": "updateDeleteMessages",
            "chat_id": -100103,
            "is_permanent": True,
            "from_cache": False,
            "message_ids": list(ids),
        }
    )


def payload(page):
    process = TelegramRawPageResponseV1.model_validate_json(page.raw_response)
    return json.loads(base64.b64decode(process.provider_payload_base64))


def test_ignored_selected_and_unselected_frames_are_physically_bounded():
    config = configuration(updates=2)
    client = CountingTDLib(
        updates=[
            _exact({"@type": "updateNewMessage", "message": {"chat_id": -100999}}) for _ in range(5)
        ]
        + [None]
    )
    assert acquisition(client, config).fetch_update_batch().item_count == 0
    assert client.polls <= config.limits.max_updates_per_batch
    assert len(client.updates) >= 3


def test_same_message_edit_coalescing_does_not_evade_physical_work_bound():
    config = configuration(updates=2)
    chat = _exact(
        {
            "@type": "chat",
            "id": -100103,
            "title": "selected",
            "type": {"@type": "chatTypeSupergroup", "supergroup_id": 103},
        }
    )
    current = _exact(
        {
            "@type": "message",
            "chat_id": -100103,
            "id": 7002,
            "date": 1793265600,
            "sender_id": {"@type": "messageSenderChat", "chat_id": -100103},
            "content": {"@type": "messageText", "text": {"text": "Current", "entities": []}},
        }
    )
    edit = _exact({"@type": "updateMessageEdited", "chat_id": -100103, "message_id": 7002})
    client = CountingTDLib(
        chat, *[current for _ in range(5)], updates=[edit for _ in range(5)] + [None]
    )
    page = acquisition(client, config).fetch_update_batch()
    assert page.item_count == 1
    assert client.polls <= config.limits.max_updates_per_batch
    assert (
        sum(r["@type"] == "getMessage" for r in client.requests)
        <= config.limits.max_updates_per_batch
    )


def test_bulk_delete_remaining_capacity_does_not_lose_consumed_restrictions_on_retry():
    config = configuration(updates=2)
    client = CountingTDLib(updates=[deletion(1), deletion(2, 3), None])
    api = acquisition(client, config)
    observed = []
    failures = []
    for _ in range(3):
        try:
            page = api.fetch_update_batch()
            observed.extend(e["resource_id"] for e in payload(page)["events"])
        except TelegramTDLibAdapterError as error:
            failures.append(str(error))
    assert observed == [1, 2, 3], {"returned": observed, "failures": failures}


def test_process_byte_ceiling_does_not_destructively_drop_pre_custody_updates():
    config = configuration(updates=100, maximum_bytes=6000)
    first, second = deletion(*range(1, 21)), deletion(*range(21, 41))
    client = CountingTDLib(updates=[first, second, None])
    api = acquisition(client, config)
    observed, original = [], []
    failures = []
    for _ in range(3):
        try:
            page = api.fetch_update_batch()
            assert len(page.raw_response) <= config.limits.max_process_response_bytes
            provider = payload(page)
            observed.extend(e["resource_id"] for e in provider["events"])
            original.extend(base64.b64decode(r["raw_base64"]) for r in provider["native_responses"])
        except TelegramTDLibAdapterError as error:
            failures.append(str(error))
    assert observed == list(range(1, 41)), {"returned": observed, "failures": failures}
    assert original == [first.raw, second.raw]


def split_pages(ids, *, cap=2):
    config = configuration(updates=cap)
    exact = deletion(*ids)
    client = CountingTDLib(updates=[exact, None])
    api = acquisition(client, config)
    pages = []
    cursor = None
    for _ in range(len(ids) + 2):
        page = api.fetch_update_batch(cursor=cursor)
        pages.append(page)
        cursor = page.next_cursor
        if page.complete:
            break
    return config, exact, client, api, pages


def test_large_delete_slices_bind_original_bytes_sequential_cursor_and_duplicate_ids():
    from fyralis.connectors.telegram.custody import telegram_raw_page_bundle_v1
    from fyralis.connectors.telegram.lifecycle import normalize_telegram_lifecycle_updates_v1

    config, exact, client, _, pages = split_pages([1, 1, 2, 3, 3])
    actual = []
    for version, page in enumerate(pages):
        provider = payload(page)
        assert len(provider["native_responses"]) == 1
        native = provider["native_responses"][0]
        assert base64.b64decode(native["raw_base64"]) == exact.raw
        assert native["raw_sha256"] == hashlib.sha256(exact.raw).hexdigest()
        mutations = normalize_telegram_lifecycle_updates_v1(
            telegram_raw_page_bundle_v1(config, page), config, collection_version=version
        )
        actual.extend(m.resource_id for m in mutations)
        assert page.item_count <= 2
    assert actual == [1, 2, 3, 3]
    assert client.polls == 1
    assert len(pages) == 3


def test_cold_or_forged_continuation_denies_before_poll_then_exact_cursor_completes():

    import pytest

    from fyralis.connectors.telegram.update_slicing import deletion_cursor_v1

    config = configuration(updates=2)
    exact = deletion(1, 2, 3)
    client = CountingTDLib(updates=[exact, None])
    api = acquisition(client, config)
    first = api.fetch_update_batch()
    assert first.next_cursor
    forged = deletion_cursor_v1(hashlib.sha256(exact.raw).hexdigest(), 3, 3)
    with pytest.raises(TelegramTDLibAdapterError, match="continuation"):
        api.fetch_update_batch(cursor=forged)
    assert client.polls == 1
    final = api.fetch_update_batch(cursor=first.next_cursor)
    assert [e["resource_id"] for e in payload(final)["events"]] == [3]
    assert final.complete
    cold = CountingTDLib(updates=[deletion(9), None])
    with pytest.raises(TelegramTDLibAdapterError, match="reviewed recovery required"):
        acquisition(cold, config).fetch_update_batch(cursor=first.next_cursor)
    assert cold.polls == 0


def test_delete_slice_validator_rejects_forged_offsets_scope_and_unprovenance_then_corrects():
    import copy

    import pytest

    from fyralis.connectors.telegram.errors import TelegramAcquisitionError
    from fyralis.connectors.telegram.types import TelegramRawPageResponseV1
    from fyralis.connectors.telegram.update_slicing import (
        deletion_sequence_v1,
        validate_telegram_delete_slice_v1,
    )

    _, _, _, _, pages = split_pages([1, 2, 3])
    page = pages[0]
    process = TelegramRawPageResponseV1.model_validate_json(page.raw_response)
    provider = payload(page)
    for mutate in [
        lambda p: p.update(
            transport_sequence=deletion_sequence_v1(p["native_responses"][0]["raw_sha256"], 1, 3, 3)
        ),
        lambda p: p["events"][0].update(resource_id=999),
        lambda p: p["events"][0].update(chat_id=-100999),
        lambda p: p.update(transport_sequence="updates:initial"),
        lambda p: p.update(messages=[{"id": 1}]),
    ]:
        forged = copy.deepcopy(provider)
        mutate(forged)
        with pytest.raises(TelegramAcquisitionError):
            validate_telegram_delete_slice_v1(forged, process, maximum_ids=2)
    validate_telegram_delete_slice_v1(provider, process, maximum_ids=2)


def test_individually_unrepresentable_native_frame_requires_review_without_more_polls():
    import pytest

    config = configuration(updates=100, maximum_bytes=1024)
    exact = deletion(*range(1, 51))
    assert len(exact.raw) < config.limits.max_process_response_bytes
    client = CountingTDLib(updates=[exact, deletion(99), None])
    api = acquisition(client, config)
    for _ in range(2):
        with pytest.raises(TelegramTDLibAdapterError, match="reviewed recovery required"):
            api.fetch_update_batch()
        assert client.polls == 1
    assert len(client.updates) == 2


def test_repeated_deletion_ids_across_frames_normalize_once_without_loss():
    from fyralis.connectors.telegram.custody import telegram_raw_page_bundle_v1
    from fyralis.connectors.telegram.lifecycle import normalize_telegram_lifecycle_updates_v1

    config = configuration(updates=2)
    client = CountingTDLib(updates=[deletion(1, 1), deletion(1, 2), None])
    page = acquisition(client, config).fetch_update_batch()
    mutations = normalize_telegram_lifecycle_updates_v1(
        telegram_raw_page_bundle_v1(config, page), config, collection_version=1
    )
    assert [m.resource_id for m in mutations] == [1, 2]
    assert client.polls == 2
    assert len(payload(page)["native_responses"]) == 2
