"""Closed selected deletion slice provenance; original TDLib bytes stay untouched."""

from __future__ import annotations

import base64
import hashlib
import json
from typing import Any

from .errors import TelegramAcquisitionError
from .types import TelegramRawPageResponseV1

PREFIX = "telegram-delete-slice-v1:"
CURSOR_PREFIX = "telegram-delete-cont-v1:"


def deletion_event_v1(chat: int, message: int) -> dict[str, object]:
    return {
        "chat_id": chat,
        "dimension": "existence",
        "lifecycle_state": "deleted",
        "related_chat_id": None,
        "resource_id": message,
        "resource_kind": "message",
    }


def deletion_cursor_v1(digest: str, offset: int, total: int) -> str:
    return f"{CURSOR_PREFIX}{digest}:{offset}:{total}"


def deletion_sequence_v1(digest: str, start: int, stop: int, total: int) -> str:
    return PREFIX + json.dumps(
        {"raw_sha256": digest, "start": start, "stop": stop, "total": total},
        sort_keys=True,
        separators=(",", ":"),
    )


def validate_telegram_delete_slice_v1(
    provider: dict[str, Any], process: TelegramRawPageResponseV1, *, maximum_ids: int
) -> None:
    _validate_update_continuation_v1(provider, process)
    sequence = provider.get("transport_sequence")
    if not isinstance(sequence, str) or not sequence.startswith(PREFIX):
        if any(
            value and value.startswith(CURSOR_PREFIX)
            for value in (process.request_cursor, process.next_cursor)
        ):
            raise TelegramAcquisitionError("Telegram deletion continuation lacks slice provenance")
        return
    try:
        token = json.loads(sequence[len(PREFIX) :])
        if not isinstance(token, dict) or set(token) != {"raw_sha256", "start", "stop", "total"}:
            raise ValueError
        digest, start, stop, total = (token[k] for k in ("raw_sha256", "start", "stop", "total"))
        if any(type(n) is not int for n in (start, stop, total)) or not 0 <= start < stop <= total:
            raise ValueError
        if stop - start > maximum_ids or sequence != deletion_sequence_v1(
            digest, start, stop, total
        ):
            raise ValueError
        native = provider["native_responses"]
        if (
            provider["messages"]
            or len(native) != 1
            or native[0]["operation"] != "updateDeleteMessages"
        ):
            raise ValueError
        raw = base64.b64decode(native[0]["raw_base64"], validate=True)
        if hashlib.sha256(raw).hexdigest() != digest or native[0]["raw_sha256"] != digest:
            raise ValueError

        def closed(pairs: list[tuple[str, object]]) -> dict[str, object]:
            obj: dict[str, object] = {}
            for key, item in pairs:
                if key in obj:
                    raise ValueError
                obj[key] = item
            return obj

        value = json.loads(raw, object_pairs_hook=closed)
        if not isinstance(value, dict):
            raise ValueError
        ids = value["message_ids"]
        chat = value["chat_id"]
        if (
            value.get("@type") != "updateDeleteMessages"
            or value.get("is_permanent") is not True
            or type(chat) is not int
            or not isinstance(ids, list)
            or len(ids) != total
            or any(type(n) is not int or n <= 0 for n in ids)
        ):
            raise ValueError
        expected = [deletion_event_v1(chat, n) for n in dict.fromkeys(ids[start:stop])]
        if provider["events"] != expected or process.chat_ids != (chat,):
            raise ValueError
        if start and process.request_cursor not in {
            deletion_cursor_v1(digest, start, total),
            update_cursor_v1(digest, start),
        }:
            raise ValueError
        if (
            not start
            and process.request_cursor
            and process.request_cursor.startswith(CURSOR_PREFIX)
        ):
            raise ValueError
        after = deletion_cursor_v1(digest, stop, total) if stop < total else None
        if process.next_cursor != after or process.complete != (after is None):
            raise ValueError
    except (ValueError, TypeError, KeyError, IndexError) as error:
        raise TelegramAcquisitionError(
            "Telegram deletion slice differs from original native bytes or cursor"
        ) from error


UPDATE_CURSOR_PREFIX = "telegram-update-cont-v1:"
UPDATE_YIELD_PREFIX = "telegram-update-yield-v1:"


def update_cursor_v1(digest: str, offset: int = 0) -> str:
    return f"{UPDATE_CURSOR_PREFIX}{digest}:{offset}"


def update_yield_sequence_v1(digest: str, offset: int, reason: str) -> str:
    if reason not in {"TIMEOUT", "DEADLINE"}:
        raise ValueError("Telegram update yield reason is invalid")
    return UPDATE_YIELD_PREFIX + json.dumps(
        {"pending_sha256": digest, "pending_offset": offset, "reason": reason},
        sort_keys=True,
        separators=(",", ":"),
    )


def _validate_update_continuation_v1(
    provider: dict[str, Any], process: TelegramRawPageResponseV1
) -> None:
    sequence = provider.get("transport_sequence")
    pending = None
    if isinstance(sequence, str) and sequence.startswith(UPDATE_YIELD_PREFIX):
        try:
            token = json.loads(sequence[len(UPDATE_YIELD_PREFIX) :])
            if not isinstance(token, dict) or set(token) != {
                "pending_sha256",
                "pending_offset",
                "reason",
            }:
                raise ValueError
            digest, offset, reason = (
                token[k] for k in ("pending_sha256", "pending_offset", "reason")
            )
            if (
                not isinstance(digest, str)
                or len(digest) != 64
                or any(c not in "0123456789abcdef" for c in digest)
                or type(offset) is not int
                or offset < 0
            ):
                raise ValueError
            if sequence != update_yield_sequence_v1(digest, offset, reason):
                raise ValueError
            pending = update_cursor_v1(digest, offset)
            if process.next_cursor != pending or process.complete:
                raise ValueError
        except (ValueError, TypeError, KeyError) as error:
            raise TelegramAcquisitionError("Telegram update yield cursor is malformed") from error
    elif process.next_cursor and process.next_cursor.startswith(UPDATE_CURSOR_PREFIX):
        raise TelegramAcquisitionError("Telegram update continuation lacks yield provenance")
    before = process.request_cursor
    if before and before.startswith(UPDATE_CURSOR_PREFIX):
        if before == pending:
            # The original selected unit remains unreturned. Yield metadata grants nothing.
            return
        matching = False
        for native in provider.get("native_responses", []):
            digest = native.get("raw_sha256")
            if before == update_cursor_v1(str(digest), 0) and str(
                native.get("operation")
            ).startswith("update"):
                matching = True
        if not matching and not (isinstance(sequence, str) and sequence.startswith(PREFIX)):
            raise TelegramAcquisitionError(
                "Telegram update retry lacks original selected native frame"
            )
