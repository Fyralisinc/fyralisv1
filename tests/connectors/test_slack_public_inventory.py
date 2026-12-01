from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime

import pytest

from fyralis.connectors.slack import (
    SlackPublicCaptureInventoryV1,
    SlackResourcePageV1,
    build_slack_public_capture_inventory_v1,
)

START = datetime(2026, 10, 1, 15, 50, tzinfo=UTC)
END = datetime(2026, 10, 1, 16, 0, tzinfo=UTC)
START_MICROS = 1790869800000000
END_MICROS = 1790870400000000


def _json_page(
    resource_id: str,
    messages: list[dict[str, object]],
    *,
    request_cursor: str | None = None,
    next_cursor: str | None = None,
    generation: int = 3,
) -> SlackResourcePageV1:
    raw = json.dumps(
        {
            "has_more": next_cursor is not None,
            "messages": messages,
            "ok": True,
            "response_metadata": {"next_cursor": next_cursor or ""},
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    return SlackResourcePageV1(
        installation_generation=generation,
        resource_kind=(
            "slack_thread_replies" if "/thread/" in resource_id else "slack_channel_history"
        ),
        resource_id=resource_id,
        request_cursor=request_cursor,
        next_cursor=next_cursor,
        complete=next_cursor is None,
        raw_response=raw,
        raw_digest=hashlib.sha256(raw).hexdigest(),
    )


def _file_page(channel: str, timestamp: str, file_id: str, raw: bytes) -> SlackResourcePageV1:
    resource_id = f"file/{channel}/{timestamp}/{file_id}/window/{START_MICROS}/{END_MICROS}"
    return SlackResourcePageV1(
        installation_generation=3,
        resource_kind="slack_message_file",
        resource_id=resource_id,
        request_cursor=None,
        next_cursor=None,
        complete=True,
        raw_response=raw,
        raw_digest=hashlib.sha256(raw).hexdigest(),
    )


def _complete_pages() -> tuple[SlackResourcePageV1, ...]:
    c1 = f"channel/C-ONE/window/{START_MICROS}/{END_MICROS}"
    thread = f"channel/C-ONE/thread/1790869900.000000/window/{START_MICROS}/{END_MICROS}"
    c2 = f"channel/C-TWO/window/{START_MICROS}/{END_MICROS}"
    return (
        _json_page(
            c1,
            [
                {
                    "files": [{"id": "F-ROOT"}],
                    "reply_count": 7,
                    "text": "root",
                    "ts": "1790869900.000000",
                    "type": "message",
                }
            ],
            next_cursor="next-c1",
        ),
        _json_page(
            c1,
            [{"text": "second", "ts": "1790869950.000000", "type": "message"}],
            request_cursor="next-c1",
        ),
        _json_page(
            thread,
            [
                {"text": "root", "ts": "1790869900.000000", "type": "message"},
                {
                    "files": [{"id": "F-REPLY"}],
                    "text": "reply",
                    "ts": "1790869910.000000",
                    "type": "message",
                },
            ],
        ),
        _json_page(c2, []),
        _file_page("C-ONE", "1790869900.000000", "F-ROOT", b"root file"),
        _file_page("C-ONE", "1790869910.000000", "F-REPLY", b"reply file"),
    )


def test_complete_public_inventory_covers_channels_threads_and_files() -> None:
    pages = _complete_pages()

    inventory = build_slack_public_capture_inventory_v1(
        pages,
        installation_generation=3,
        channel_ids=("C-TWO", "C-ONE"),
        range_start=START,
        range_end=END,
    )
    replay = build_slack_public_capture_inventory_v1(
        tuple(reversed(pages)),
        installation_generation=3,
        channel_ids=("C-ONE", "C-TWO"),
        range_start=START,
        range_end=END,
    )

    assert inventory == replay
    assert inventory.complete is True
    assert inventory.channel_ids == ("C-ONE", "C-TWO")
    assert inventory.message_item_keys == (
        "C-ONE:1790869900.000000",
        "C-ONE:1790869910.000000",
        "C-ONE:1790869950.000000",
    )
    assert inventory.file_item_keys == (
        "C-ONE:1790869900.000000:file:F-ROOT",
        "C-ONE:1790869910.000000:file:F-REPLY",
    )
    assert len(inventory.resource_page_digests) == 6
    assert len(inventory.inventory_digest) == 64
    with pytest.raises(ValueError, match="digest does not match"):
        SlackPublicCaptureInventoryV1.model_validate(
            {**inventory.model_dump(mode="python"), "inventory_digest": "0" * 64},
            strict=True,
        )


@pytest.mark.parametrize(
    ("pages", "message"),
    (
        (_complete_pages()[:1], "terminal page chain"),
        ((*_complete_pages()[:2], *_complete_pages()[3:]), "terminal page chain"),
        (_complete_pages()[:-1], "discovered file is not captured"),
        (
            (*_complete_pages(), _file_page("C-ONE", "1790869999.000000", "F-EXTRA", b"extra")),
            "file was not discovered",
        ),
    ),
)
def test_partial_or_unrelated_pages_cannot_form_complete_inventory(
    pages: tuple[SlackResourcePageV1, ...], message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        build_slack_public_capture_inventory_v1(
            pages,
            installation_generation=3,
            channel_ids=("C-ONE", "C-TWO"),
            range_start=START,
            range_end=END,
        )


def test_inventory_rejects_generation_and_digest_drift() -> None:
    pages = _complete_pages()
    with pytest.raises(ValueError, match="generation drift"):
        build_slack_public_capture_inventory_v1(
            (pages[0].model_copy(update={"installation_generation": 4}), *pages[1:]),
            installation_generation=3,
            channel_ids=("C-ONE", "C-TWO"),
            range_start=START,
            range_end=END,
        )
    with pytest.raises(ValueError, match="digest verification"):
        build_slack_public_capture_inventory_v1(
            (pages[0].model_copy(update={"raw_digest": "0" * 64}), *pages[1:]),
            installation_generation=3,
            channel_ids=("C-ONE", "C-TWO"),
            range_start=START,
            range_end=END,
        )
