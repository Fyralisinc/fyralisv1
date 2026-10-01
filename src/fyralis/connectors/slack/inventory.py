from __future__ import annotations

import hashlib
import json
import re
from datetime import UTC, datetime
from typing import Annotated, Literal

from pydantic import Field, field_validator, model_validator

from fyralis.foundation import Contract

from .governed import SlackResourcePageV1

Positive = Annotated[int, Field(ge=1)]
Sha256Hex = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
NonBlank = Annotated[str, Field(min_length=1, max_length=1024, pattern=r"\S")]
ChannelId = Annotated[str, Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")]
_TIMESTAMP = re.compile(r"^[0-9]{1,20}\.[0-9]{1,10}$")
_FILE_ID = re.compile(r"^[A-Za-z0-9_-]{1,255}$")
_CHANNEL_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


class SlackPublicCaptureInventoryV1(Contract):
    """Complete, digest-bound inventory of one selected public-channel window."""

    schema_version: Literal["slack-public-capture-inventory-v1"] = (
        "slack-public-capture-inventory-v1"
    )
    installation_generation: Positive
    range_start_micros: Positive
    range_end_micros: Positive
    complete: Literal[True] = True
    channel_ids: Annotated[tuple[ChannelId, ...], Field(min_length=1)]
    message_item_keys: tuple[NonBlank, ...]
    file_item_keys: tuple[NonBlank, ...]
    resource_page_digests: Annotated[
        tuple[tuple[NonBlank, str, Sha256Hex], ...], Field(min_length=1)
    ]
    inventory_digest: Sha256Hex

    @field_validator("channel_ids", "message_item_keys", "file_item_keys")
    @classmethod
    def inventory_values_are_unique_and_sorted(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        if tuple(sorted(values)) != values or len(values) != len(set(values)):
            raise ValueError("Slack public inventory values must be unique and sorted")
        return values

    @field_validator("resource_page_digests")
    @classmethod
    def page_digests_are_unique_and_sorted(
        cls, values: tuple[tuple[str, str, str], ...]
    ) -> tuple[tuple[str, str, str], ...]:
        if tuple(sorted(values)) != values or len(values) != len(set(values)):
            raise ValueError("Slack public inventory page digests must be unique and sorted")
        return values

    @model_validator(mode="after")
    def digest_and_range_are_valid(self) -> SlackPublicCaptureInventoryV1:
        if self.range_end_micros <= self.range_start_micros:
            raise ValueError("Slack public inventory range must increase")
        if self.inventory_digest != _inventory_digest(self):
            raise ValueError("Slack public inventory digest does not match its content")
        return self


def build_slack_public_capture_inventory_v1(
    pages: tuple[SlackResourcePageV1, ...],
    *,
    installation_generation: int,
    channel_ids: tuple[str, ...],
    range_start: datetime,
    range_end: datetime,
) -> SlackPublicCaptureInventoryV1:
    """Earn a complete inventory from exact governed window, thread and file pages."""
    if type(pages) is not tuple or type(channel_ids) is not tuple:
        raise TypeError("Slack public inventory inputs must be exact tuples")
    if range_start.tzinfo is None or range_end.tzinfo is None:
        raise ValueError("Slack public inventory range must be timezone-aware")
    start = _micros(range_start)
    end = _micros(range_end)
    if end <= start:
        raise ValueError("Slack public inventory range must increase")
    selected = tuple(sorted(channel_ids))
    if (
        not selected
        or len(selected) != len(set(selected))
        or any(_CHANNEL_ID.fullmatch(value) is None for value in selected)
    ):
        raise ValueError("Slack public inventory channels must be unique and non-empty")

    grouped: dict[str, list[SlackResourcePageV1]] = {}
    page_digests: list[tuple[str, str, str]] = []
    for page in pages:
        if page.installation_generation != installation_generation:
            raise ValueError("Slack public inventory page generation drift")
        if hashlib.sha256(page.raw_response).hexdigest() != page.raw_digest:
            raise ValueError("Slack public inventory page failed digest verification")
        grouped.setdefault(page.resource_id, []).append(page)
        page_digests.append((page.resource_id, page.request_cursor or "", page.raw_digest))

    expected_roots = {channel: f"channel/{channel}/window/{start}/{end}" for channel in selected}
    messages: set[str] = set()
    expected_threads: set[str] = set()
    expected_files: set[str] = set()
    consumed: set[str] = set()

    for channel, resource_id in expected_roots.items():
        chain = _complete_chain(grouped.get(resource_id), resource_kind="slack_channel_history")
        consumed.add(resource_id)
        for page in chain:
            for message in _messages(page):
                timestamp = _message_timestamp(message)
                messages.add(f"{channel}:{timestamp}")
                reply_count = message.get("reply_count", 0)
                if type(reply_count) is not int or reply_count < 0:
                    raise ValueError("Slack public inventory reply count is malformed")
                if reply_count:
                    expected_threads.add(
                        f"channel/{channel}/thread/{timestamp}/window/{start}/{end}"
                    )
                expected_files.update(_file_resources(message, channel, start, end))

    for resource_id in sorted(expected_threads):
        chain = _complete_chain(grouped.get(resource_id), resource_kind="slack_thread_replies")
        consumed.add(resource_id)
        parts = resource_id.split("/")
        channel = parts[1]
        for page in chain:
            for message in _messages(page):
                timestamp = _message_timestamp(message)
                messages.add(f"{channel}:{timestamp}")
                expected_files.update(_file_resources(message, channel, start, end))

    file_items: set[str] = set()
    for resource_id in sorted(expected_files):
        file_pages = grouped.get(resource_id)
        if file_pages is None:
            raise ValueError("Slack public inventory discovered file is not captured")
        if len(file_pages) != 1:
            raise ValueError("Slack public inventory file must have one captured page")
        page = file_pages[0]
        if (
            page.resource_kind != "slack_message_file"
            or page.request_cursor is not None
            or page.next_cursor is not None
            or not page.complete
        ):
            raise ValueError("Slack public inventory file capture is incomplete")
        consumed.add(resource_id)
        parts = resource_id.split("/")
        file_items.add(f"{parts[1]}:{parts[2]}:file:{parts[3]}")

    extras = set(grouped) - consumed
    if extras:
        if any(value.startswith("file/") for value in extras):
            raise ValueError("Slack public inventory file was not discovered")
        raise ValueError("Slack public inventory contains an unrelated resource")

    values = {
        "schema_version": "slack-public-capture-inventory-v1",
        "installation_generation": installation_generation,
        "range_start_micros": start,
        "range_end_micros": end,
        "complete": True,
        "channel_ids": selected,
        "message_item_keys": tuple(sorted(messages)),
        "file_item_keys": tuple(sorted(file_items)),
        "resource_page_digests": tuple(sorted(page_digests)),
    }
    digest = hashlib.sha256(_canonical(values)).hexdigest()
    return SlackPublicCaptureInventoryV1(
        installation_generation=installation_generation,
        range_start_micros=start,
        range_end_micros=end,
        channel_ids=selected,
        message_item_keys=tuple(sorted(messages)),
        file_item_keys=tuple(sorted(file_items)),
        resource_page_digests=tuple(sorted(page_digests)),
        inventory_digest=digest,
    )


def _complete_chain(
    pages: list[SlackResourcePageV1] | None, *, resource_kind: str
) -> tuple[SlackResourcePageV1, ...]:
    if not pages:
        raise ValueError("Slack public inventory resource lacks a terminal page chain")
    by_cursor: dict[str | None, SlackResourcePageV1] = {}
    for page in pages:
        if page.resource_kind != resource_kind or page.request_cursor in by_cursor:
            raise ValueError("Slack public inventory page chain is ambiguous")
        by_cursor[page.request_cursor] = page
    ordered: list[SlackResourcePageV1] = []
    cursor: str | None = None
    while cursor in by_cursor:
        page = by_cursor.pop(cursor)
        ordered.append(page)
        payload = _decode_page(page.raw_response)
        metadata = payload["response_metadata"]
        assert isinstance(metadata, dict)
        raw_cursor = metadata.get("next_cursor")
        if raw_cursor is not None and type(raw_cursor) is not str:
            raise ValueError("Slack public inventory cursor is malformed")
        decoded_cursor = None if raw_cursor in {None, ""} else raw_cursor
        if decoded_cursor != page.next_cursor:
            raise ValueError("Slack public inventory cursor disagrees with captured metadata")
        if page.complete != (page.next_cursor is None):
            raise ValueError("Slack public inventory page completion is inconsistent")
        has_more = payload.get("has_more")
        if type(has_more) is not bool or has_more != (page.next_cursor is not None):
            raise ValueError("Slack public inventory pagination is inconsistent")
        if page.next_cursor is None:
            break
        cursor = page.next_cursor
    if by_cursor or not ordered[-1].complete:
        raise ValueError("Slack public inventory resource lacks a terminal page chain")
    return tuple(ordered)


def _messages(page: SlackResourcePageV1) -> list[dict[str, object]]:
    payload = _decode_page(page.raw_response)
    values = payload["messages"]
    assert isinstance(values, list)
    result: list[dict[str, object]] = []
    for value in values:
        if type(value) is not dict:
            raise ValueError("Slack public inventory message is malformed")
        result.append(value)
    return result


def _decode_page(raw: bytes) -> dict[str, object]:
    try:
        value = json.loads(raw, object_pairs_hook=_reject_duplicates)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as error:
        raise ValueError("Slack public inventory page is malformed") from error
    if (
        type(value) is not dict
        or value.get("ok") is not True
        or type(value.get("messages")) is not list
        or type(value.get("response_metadata")) is not dict
    ):
        raise ValueError("Slack public inventory page is malformed")
    return value


def _message_timestamp(message: dict[str, object]) -> str:
    timestamp = message.get("ts")
    if type(timestamp) is not str or _TIMESTAMP.fullmatch(timestamp) is None:
        raise ValueError("Slack public inventory message identity is malformed")
    return timestamp


def _file_resources(message: dict[str, object], channel: str, start: int, end: int) -> set[str]:
    timestamp = _message_timestamp(message)
    files = message.get("files", [])
    if type(files) is not list or len(files) > 100:
        raise ValueError("Slack public inventory file list is malformed")
    result: set[str] = set()
    for item in files:
        if type(item) is not dict:
            raise ValueError("Slack public inventory file identity is malformed")
        file_id = item.get("id")
        if type(file_id) is not str or _FILE_ID.fullmatch(file_id) is None:
            raise ValueError("Slack public inventory file identity is malformed")
        result.add(f"file/{channel}/{timestamp}/{file_id}/window/{start}/{end}")
    return result


def _inventory_digest(value: SlackPublicCaptureInventoryV1) -> str:
    payload = value.model_dump(mode="json", exclude={"inventory_digest"})
    return hashlib.sha256(_canonical(payload)).hexdigest()


def _canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def _reject_duplicates(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate Slack public inventory field")
        result[key] = value
    return result


def _micros(value: datetime) -> int:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("Slack public inventory time must be timezone-aware")
    delta = value.astimezone(UTC) - datetime(1970, 1, 1, tzinfo=UTC)
    return delta.days * 86_400_000_000 + delta.seconds * 1_000_000 + delta.microseconds
