"""Managed latest-N traversal policy; no credentials, provider I/O or mutable state."""

from __future__ import annotations

import base64
import json
from dataclasses import dataclass

TELEGRAM_MANAGED_HISTORY_ITEMS_PER_CHAT_V1 = 1000
_PREFIX = "telegram-history-v1:"


def validate_history_cap_v1(cap: int) -> int:
    if type(cap) is not int or not 1 <= cap <= TELEGRAM_MANAGED_HISTORY_ITEMS_PER_CHAT_V1:
        raise ValueError("Telegram managed history cap is invalid")
    return cap


@dataclass(frozen=True)
class TelegramHistoryPositionV1:
    chat_id: int
    cap: int
    count: int = 0
    last_message_id: int = 0

    @classmethod
    def restore(cls, cursor: str | None, *, chat_id: int, cap: int) -> TelegramHistoryPositionV1:
        validate_history_cap_v1(cap)
        if cursor is None:
            return cls(chat_id, cap)
        try:
            if len(cursor) > 1024 or not cursor.startswith(_PREFIX):
                raise ValueError
            raw = base64.b64decode(cursor[len(_PREFIX) :], altchars=b"-_", validate=True)
            value = json.loads(raw)
            if not isinstance(value, dict) or set(value) != {
                "chat_id",
                "cap",
                "count",
                "last_message_id",
            }:
                raise ValueError
            if any(type(item) is not int for item in value.values()):
                raise ValueError
            position = cls(**value)
            if (
                position.chat_id != chat_id
                or position.cap != cap
                or not 0 < position.count < cap
                or position.last_message_id <= 0
                or position.cursor() != cursor
            ):
                raise ValueError
            return position
        except (ValueError, TypeError, KeyError) as error:
            raise ValueError(
                "Telegram managed history cursor is invalid; review history setup"
            ) from error

    @property
    def from_message_id(self) -> int:
        # Keep TDLib's opaque encoded ID intact; the adapter drops an inclusive anchor.
        return self.last_message_id

    def cursor(self) -> str:
        raw = json.dumps(self.__dict__, sort_keys=True, separators=(",", ":")).encode()
        return _PREFIX + base64.urlsafe_b64encode(raw).decode()

    def coverage(self, completion: str, *, native_extra_items: int = 0) -> str:
        return json.dumps(
            {
                "schema_version": "telegram-history-coverage-v1",
                "chat_id": self.chat_id,
                "cap": self.cap,
                "count": self.count,
                "completion": completion,
                "native_extra_items": native_extra_items,
            },
            sort_keys=True,
            separators=(",", ":"),
        )
