from __future__ import annotations

import base64
import json
from collections.abc import Mapping

import pytest

from fyralis.connectors.telegram.tdlib_adapter import TelegramTDLibProcessAdapterV1
from fyralis.connectors.telegram.types import (
    TelegramProcessCommandV1,
    TelegramProcessMethodV1,
    TelegramRawPageResponseV1,
    telegram_process_command_bytes_v1,
)
from tests.connectors.test_telegram_normalization import _configuration
from tests.connectors.test_telegram_tdlib_adapter import _exact, _user


class HistoryNative:
    """Inclusive, descending TDLib history; no actual native library/account."""

    def __init__(self, count: int = 20) -> None:
        self.ids = [i << 20 for i in range(2000, 2000 - count, -1)]
        self.requests: list[dict[str, object]] = []

    def request_exact(self, payload: Mapping[str, object], *, timeout_seconds: float):  # type: ignore[no-untyped-def]
        assert timeout_seconds == 10
        self.requests.append(dict(payload))
        kind = payload["@type"]
        if kind == "getChat":
            value = {
                "@type": "chat",
                "id": -100103,
                "title": "Selected",
                "type": {"@type": "chatTypeBasicGroup"},
            }
        elif kind == "getUser":
            value = _user()
            value["id"] = payload["user_id"]
        elif kind == "getChatHistory":
            before, limit = payload["from_message_id"], payload["limit"]
            assert isinstance(before, int) and isinstance(limit, int)
            ids = [i for i in self.ids if before == 0 or i <= before][:limit]
            value = {
                "@type": "messages",
                "messages": [
                    {
                        "@type": "message",
                        "id": i,
                        "chat_id": -100103,
                        "date": 1793265600,
                        "sender_id": {"@type": "messageSenderUser", "user_id": i},
                        "content": {
                            "@type": "messageText",
                            "text": {"@type": "formattedText", "text": str(i), "entities": []},
                        },
                    }
                    for i in ids
                ],
                "total_count": len(self.ids),
            }
        else:
            raise AssertionError(kind)
        return _exact(value)

    def poll_update_exact(self, *, timeout_seconds: float):  # type: ignore[no-untyped-def]
        raise AssertionError("history must not poll updates")


def page(adapter: TelegramTDLibProcessAdapterV1, cursor: str | None = None):  # type: ignore[no-untyped-def]
    response = TelegramRawPageResponseV1.model_validate_json(
        adapter.exchange(
            telegram_process_command_bytes_v1(
                TelegramProcessCommandV1(
                    method=TelegramProcessMethodV1.HISTORY_PAGE, chat_id=-100103, cursor=cursor
                )
            )
        ),
        strict=True,
    )
    return response, json.loads(base64.b64decode(response.provider_payload_base64))


def test_managed_history_stops_at_total_cap_across_cold_adapter_pages() -> None:
    client = HistoryNative()
    configuration = _configuration()
    configuration = configuration.model_copy(
        update={"limits": configuration.limits.model_copy(update={"max_history_items_per_page": 3})}
    )
    adapter = TelegramTDLibProcessAdapterV1(client, configuration, max_history_items_per_chat=5)
    first, provider = page(adapter)
    assert first.item_count == 3 and not first.complete
    assert [m["id"] for m in provider["messages"]] == [i << 20 for i in (2000, 1999, 1998)]
    # The only carried state is the persisted opaque cursor, not adapter memory.
    cold = TelegramTDLibProcessAdapterV1(client, configuration, max_history_items_per_chat=5)
    second, provider = page(cold, first.next_cursor)
    assert second.item_count == 2 and second.complete and second.next_cursor is None
    assert [m["id"] for m in provider["messages"]] == [i << 20 for i in (1997, 1996)]
    coverage = json.loads(provider["transport_sequence"])
    assert coverage["completion"] == "capped"
    assert coverage["count"] == coverage["cap"] == 5
    requests = [r for r in client.requests if r["@type"] == "getChatHistory"]
    assert [r["limit"] for r in requests] == [3, 3]
    assert [r["from_message_id"] for r in requests] == [0, 1998 << 20]


def test_managed_history_distinguishes_provider_exhaustion_and_rejects_legacy_cursor() -> None:
    client = HistoryNative(count=1)
    adapter = TelegramTDLibProcessAdapterV1(client, _configuration(), max_history_items_per_chat=5)
    first, _ = page(adapter)
    last, provider = page(adapter, first.next_cursor)
    assert last.complete and last.item_count == 0
    assert json.loads(provider["transport_sequence"])["completion"] == "provider_exhausted"
    before = len(client.requests)
    with pytest.raises(ValueError):
        page(adapter, "before:100")
    assert len(client.requests) == before


def test_standalone_history_keeps_legacy_cursor_default() -> None:
    first, _ = page(TelegramTDLibProcessAdapterV1(HistoryNative(), _configuration()))
    assert first.next_cursor is not None and first.next_cursor.startswith("before:")


@pytest.mark.parametrize(
    "change", [{"cap": 6}, {"count": 0}, {"count": 5}, {"chat_id": 123}, {"last_message_id": 0}]
)
def test_history_cursor_rejects_changed_policy_or_foreign_position_before_sdk(
    change: dict[str, int],
) -> None:
    from fyralis.connectors.telegram.history_policy import TelegramHistoryPositionV1

    cursor = TelegramHistoryPositionV1(-100103, 5, 3, 98).cursor()
    prefix, encoded = cursor.split(":", 1)
    value = json.loads(base64.urlsafe_b64decode(encoded))
    value.update(change)
    altered = (
        prefix
        + ":"
        + base64.urlsafe_b64encode(
            json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
        ).decode()
    )
    client = HistoryNative()
    adapter = TelegramTDLibProcessAdapterV1(client, _configuration(), max_history_items_per_chat=5)
    with pytest.raises(ValueError):
        page(adapter, altered)
    assert client.requests == []


def test_deleted_anchor_reports_one_exact_native_overlap_without_indexing_or_enriching_it() -> None:
    client = HistoryNative()
    config = _configuration()
    config = config.model_copy(
        update={"limits": config.limits.model_copy(update={"max_history_items_per_page": 3})}
    )
    first, _ = page(TelegramTDLibProcessAdapterV1(client, config, max_history_items_per_chat=5))
    client.ids.remove(1998 << 20)
    last, provider = page(
        TelegramTDLibProcessAdapterV1(client, config, max_history_items_per_chat=5),
        first.next_cursor,
    )
    assert last.complete and last.item_count == 2
    assert [m["id"] for m in provider["messages"]] == [1997 << 20, 1996 << 20]
    assert json.loads(provider["transport_sequence"])["native_extra_items"] == 1
    exact = next(r for r in provider["native_responses"] if r["operation"] == "getChatHistory")
    original = json.loads(base64.b64decode(exact["raw_base64"]))
    assert [m["id"] for m in original["messages"]] == [i << 20 for i in (1997, 1996, 1995)]
    assert not any(r.get("user_id") == 1995 << 20 for r in client.requests)


def test_managed_default_thousand_cap_is_not_reset_by_cold_adapter() -> None:
    from fyralis.connectors.telegram.history_policy import (
        TELEGRAM_MANAGED_HISTORY_ITEMS_PER_CHAT_V1,
    )

    client = HistoryNative(count=1100)
    config = _configuration()
    cursor = None
    ids = []
    for _ in range(1001):
        result, provider = page(
            TelegramTDLibProcessAdapterV1(
                client,
                config,
                max_history_items_per_chat=TELEGRAM_MANAGED_HISTORY_ITEMS_PER_CHAT_V1,
            ),
            cursor,
        )
        ids.extend(m["id"] for m in provider["messages"])
        cursor = result.next_cursor
        if result.complete:
            break
    assert ids == client.ids[:1000]
    assert len(set(ids)) == 1000 and result.complete
    coverage = json.loads(provider["transport_sequence"])
    assert coverage["completion"] == "capped" and coverage["count"] == coverage["cap"] == 1000
    requests = [r for r in client.requests if r["@type"] == "getChatHistory"]
    assert all(
        1 <= r["limit"] <= min(config.limits.max_history_items_per_page, 100) for r in requests
    )


def test_managed_single_item_page_requires_actionable_correction_before_sdk() -> None:
    config = _configuration()
    config = config.model_copy(
        update={"limits": config.limits.model_copy(update={"max_history_items_per_page": 1})}
    )
    client = HistoryNative()
    with pytest.raises(ValueError, match="at least 2 items per page; review history setup"):
        TelegramTDLibProcessAdapterV1(client, config, max_history_items_per_chat=5)
    assert client.requests == []
    result, provider = page(
        TelegramTDLibProcessAdapterV1(client, config, max_history_items_per_chat=1)
    )
    assert result.complete and result.item_count == 1
    assert json.loads(provider["transport_sequence"])["completion"] == "capped"


def test_managed_cap_keeps_existing_custody_and_normalizer_contracts() -> None:
    from fyralis.connectors.telegram.client import TelegramAcquisitionClientV1
    from fyralis.connectors.telegram.custody import telegram_raw_page_bundle_v1
    from fyralis.connectors.telegram.normalization import normalize_telegram_raw_page_v1

    config = _configuration()
    adapter = TelegramTDLibProcessAdapterV1(HistoryNative(), config, max_history_items_per_chat=5)
    client = TelegramAcquisitionClientV1(config, adapter, current_configuration=lambda: config)
    result = client.fetch_history_page(-100103)
    bundle = telegram_raw_page_bundle_v1(config, result)
    dossier = normalize_telegram_raw_page_v1(bundle, config)
    assert len(dossier.messages) == 5 and result.complete
    assert json.loads(bundle)["schema_version"] == "telegram-raw-page-v1"


def test_owned_cli_explicitly_opts_in_without_changing_json_client_limits(
    tmp_path, monkeypatch
) -> None:  # type: ignore[no-untyped-def]
    from fyralis.connectors.telegram import tdlib_owner_cli as cli
    from tests.connectors import test_telegram_tdlib_housekeeping as housekeeping

    original = cli.TelegramTDLibProcessAdapterV1
    selected = []

    def adapter(*args, **kwargs):  # type: ignore[no-untyped-def]
        selected.append(kwargs.get("max_history_items_per_chat"))
        return original(*args, **kwargs)

    monkeypatch.setattr(cli, "TelegramTDLibProcessAdapterV1", adapter)
    housekeeping.test_authenticated_cli_bootstrap_known_metadata_burst_reaches_ready_and_preserves_work(
        tmp_path, monkeypatch
    )
    assert selected == [1000]
