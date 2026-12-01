"""Restrictive current-account facts from the pinned TDLib group objects.

Group.status is the logged-in user's status, unlike bot-only updateChatMember.
Only banned is an unambiguous loss of message read access. No positive status
creates or restores a grant. Chat identities come exclusively from getChat.type.
"""

from __future__ import annotations

from collections.abc import Mapping


def telegram_own_access_group_v1(update: Mapping[str, object]) -> tuple[str, int] | None:
    kind = update.get("@type")
    field, group_type = {
        "updateSupergroup": ("supergroup", "supergroup"),
        "updateBasicGroup": ("basic_group", "basicGroup"),
    }.get(str(kind), ("", ""))
    if not field:
        return None
    group = update.get(field)
    if not isinstance(group, dict) or group.get("@type") != group_type:
        raise ValueError("TDLib own-account group object is malformed")
    group_id = group.get("id")
    status = group.get("status")
    if type(group_id) is not int or group_id <= 0 or not isinstance(status, dict):
        raise ValueError("TDLib own-account group identity or status is malformed")
    status_type = status.get("@type")
    if not isinstance(status_type, str) or not status_type.startswith("chatMemberStatus"):
        raise ValueError("TDLib own-account group status is malformed")
    if status_type != "chatMemberStatusBanned":
        return None
    banned_until = status.get("banned_until_date")
    if type(banned_until) is not int or banned_until < 0:
        raise ValueError("TDLib own-account ban duration is malformed")
    return field, group_id


def telegram_selected_access_events_v1(
    group: tuple[str, int], chats: Mapping[int, Mapping[str, object]]
) -> tuple[dict[str, object], ...]:
    field, group_id = group
    expected_type = "chatTypeSupergroup" if field == "supergroup" else "chatTypeBasicGroup"
    events = []
    for chat_id, chat in chats.items():
        chat_type = chat.get("type")
        if (
            chat.get("@type") == "chat"
            and type(chat.get("id")) is int
            and chat.get("id") == chat_id
            and isinstance(chat_type, dict)
            and chat_type.get("@type") == expected_type
            and type(chat_type.get(field + "_id")) is int
            and chat_type.get(field + "_id") == group_id
        ):
            events.append(
                {
                    "chat_id": chat_id,
                    "dimension": "access",
                    "lifecycle_state": "revoked",
                    "related_chat_id": None,
                    "resource_id": chat_id,
                    "resource_kind": "dialog",
                }
            )
    return tuple(events)
