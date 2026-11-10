from __future__ import annotations

import hashlib
import json
from typing import Literal, cast
from uuid import UUID

from .errors import SignalNativeMalformedEvent
from .types import (
    SignalAttachmentMetadataV1,
    SignalNativeAuthorityV1,
    SignalNativeEventKindV1,
    SignalNativeObservationV1,
    SignalQuoteV1,
    SignalReactionV1,
    SignalReceiptV1,
)

_ENVELOPE_FIELDS = frozenset(
    {
        "source",
        "sourceNumber",
        "sourceUuid",
        "sourceName",
        "sourceDevice",
        "timestamp",
        "serverReceivedTimestamp",
        "serverDeliveredTimestamp",
        "dataMessage",
        "editMessage",
        "storyMessage",
        "syncMessage",
        "callMessage",
        "receiptMessage",
        "typingMessage",
    }
)
_DATA_FIELDS = frozenset(
    {
        "timestamp",
        "message",
        "expiresInSeconds",
        "isExpirationUpdate",
        "viewOnce",
        "groupCallUpdate",
        "isEndSession",
        "isProfileKeyUpdate",
        "hasProfileKey",
        "reaction",
        "quote",
        "payment",
        "mentions",
        "previews",
        "attachments",
        "sticker",
        "remoteDelete",
        "contacts",
        "pollCreate",
        "pollVote",
        "pollTerminate",
        "textStyles",
        "groupInfo",
        "storyContext",
        "pinMessage",
        "unpinMessage",
        "adminDelete",
    }
)
_SYNC_FIELDS = frozenset(
    {
        "sentMessage",
        "sentStoryMessage",
        "blockedNumbers",
        "blockedGroupIds",
        "readMessages",
        "type",
    }
)
_SYNC_SENT_FIELDS = _DATA_FIELDS | frozenset(
    {"destination", "destinationNumber", "destinationUuid", "editMessage"}
)


def parse_signal_cli_event_v1(
    authority: SignalNativeAuthorityV1, raw_event: bytes
) -> SignalNativeObservationV1:
    """Replay one already-custodied signal-cli 0.14 receive notification."""

    if len(raw_event) > authority.maximum_event_bytes:
        raise SignalNativeMalformedEvent("Signal bridge event exceeded configured limit")
    root = _object(_json(raw_event), label="JSON-RPC notification")
    _fields(root, frozenset({"jsonrpc", "method", "params"}), label="JSON-RPC notification")
    if root["jsonrpc"] != "2.0" or root["method"] != "receive":
        raise SignalNativeMalformedEvent("Signal bridge emitted a non-receive notification")
    params = _object(root["params"], label="receive parameters")
    _fields(params, frozenset({"subscription", "result"}), label="receive parameters")
    _integer(params["subscription"], label="subscription", minimum=0)
    result = _object(params["result"], label="receive result")
    _fields(result, frozenset({"account", "envelope"}), label="receive result")
    account = _aci(result["account"], label="event account")
    if account != authority.account_aci:
        raise SignalNativeMalformedEvent("Signal bridge event is outside account authority")
    envelope = _object(result["envelope"], label="message envelope")
    _allowed_fields(envelope, _ENVELOPE_FIELDS, label="message envelope")
    envelope_timestamp = _timestamp(envelope.get("timestamp"), label="envelope timestamp")
    source_aci = _optional_aci(envelope.get("sourceUuid"), label="source ACI")
    source_number = _optional_text(envelope.get("sourceNumber"), label="source number", maximum=64)
    source_name = _optional_text(envelope.get("sourceName"), label="source name", maximum=4096)
    source_device = _optional_integer(envelope.get("sourceDevice"), label="source device")

    present = [
        name
        for name in (
            "dataMessage",
            "editMessage",
            "storyMessage",
            "syncMessage",
            "callMessage",
            "receiptMessage",
            "typingMessage",
        )
        if envelope.get(name) is not None
    ]
    if len(present) != 1:
        raise SignalNativeMalformedEvent("Signal envelope must contain exactly one event payload")

    event_kind: SignalNativeEventKindV1
    data: dict[str, object] | None = None
    target_timestamp: int | None = None
    destination_aci: str | None = None
    receipt: SignalReceiptV1 | None = None
    typing_action: Literal["STARTED", "STOPPED"] | None = None
    group_id: str | None = None
    group_name: str | None = None
    group_revision: int | None = None

    payload_name = present[0]
    if payload_name == "dataMessage":
        data = _data(envelope[payload_name], fields=_DATA_FIELDS)
        event_kind, target_timestamp = _data_kind(data, sent=False)
    elif payload_name == "editMessage":
        edit = _object(envelope[payload_name], label="edit message")
        _fields(edit, frozenset({"targetSentTimestamp", "dataMessage"}), label="edit message")
        target_timestamp = _timestamp(edit["targetSentTimestamp"], label="edit target")
        data = _data(edit["dataMessage"], fields=_DATA_FIELDS)
        event_kind = SignalNativeEventKindV1.EDIT
    elif payload_name == "syncMessage":
        sync = _object(envelope[payload_name], label="sync message")
        _allowed_fields(sync, _SYNC_FIELDS, label="sync message")
        if sync.get("sentMessage") is not None:
            data = _data(sync["sentMessage"], fields=_SYNC_SENT_FIELDS)
            destination_aci = _optional_aci(data.get("destinationUuid"), label="destination ACI")
            if data.get("editMessage") is not None:
                edit = _object(data["editMessage"], label="sent edit message")
                _fields(
                    edit,
                    frozenset({"targetSentTimestamp", "dataMessage"}),
                    label="sent edit message",
                )
                target_timestamp = _timestamp(edit["targetSentTimestamp"], label="sent edit target")
                data = _data(edit["dataMessage"], fields=_DATA_FIELDS)
                event_kind = SignalNativeEventKindV1.SENT_EDIT
            else:
                event_kind, target_timestamp = _data_kind(data, sent=True)
        elif sync.get("sentStoryMessage") is not None:
            event_kind = SignalNativeEventKindV1.STORY
        elif sync.get("type") == "CONTACTS_SYNC":
            event_kind = SignalNativeEventKindV1.CONTACTS_SYNC
        elif sync.get("type") == "GROUPS_SYNC":
            event_kind = SignalNativeEventKindV1.GROUPS_SYNC
        else:
            raise SignalNativeMalformedEvent("Signal sync event kind is unsupported")
    elif payload_name == "receiptMessage":
        receipt = _receipt(envelope[payload_name])
        event_kind = SignalNativeEventKindV1.RECEIPT
    elif payload_name == "typingMessage":
        typing = _object(envelope[payload_name], label="typing message")
        _allowed_fields(typing, frozenset({"action", "timestamp", "groupId"}), label="typing")
        action = typing.get("action")
        if action not in {"STARTED", "STOPPED"}:
            raise SignalNativeMalformedEvent("Signal typing action is unsupported")
        typing_action = cast(Literal["STARTED", "STOPPED"], action)
        group_id = _optional_text(typing.get("groupId"), label="typing group", maximum=4096)
        event_kind = SignalNativeEventKindV1.TYPING
    elif payload_name == "storyMessage":
        event_kind = SignalNativeEventKindV1.STORY
    else:
        event_kind = SignalNativeEventKindV1.CALL

    attachments: tuple[SignalAttachmentMetadataV1, ...] = ()
    reaction: SignalReactionV1 | None = None
    quote: SignalQuoteV1 | None = None
    text: str | None = None
    message_timestamp: int | None = None
    expires_in_seconds: int | None = None
    view_once = False
    if data is not None:
        group_info = data.get("groupInfo")
        if group_info is not None:
            group = _object(group_info, label="group info")
            _fields(
                group,
                frozenset({"groupId", "groupName", "revision", "type"}),
                label="group info",
            )
            group_id = _text(group["groupId"], label="group ID", maximum=4096)
            group_name = _text(group["groupName"], label="group name", maximum=4096)
            group_revision = _integer(group["revision"], label="group revision", minimum=0)
        message_timestamp = _timestamp(data.get("timestamp"), label="message timestamp")
        expires_in_seconds = _optional_integer(
            data.get("expiresInSeconds"), label="expiration seconds", minimum=0
        )
        view_once = _optional_boolean(data.get("viewOnce"), label="view-once state", default=False)
        if not view_once:
            text = _optional_text(data.get("message"), label="message", maximum=1_048_576)
        attachments = _attachments(data.get("attachments"))
        if data.get("reaction") is not None:
            reaction = _reaction(data["reaction"])
        if data.get("quote") is not None:
            quote = _quote(data["quote"])

    conversation_id = _conversation_id(group_id, source_aci, destination_aci, account)
    return SignalNativeObservationV1(
        account_aci=account,
        event_kind=event_kind,
        envelope_timestamp=envelope_timestamp,
        source_aci=source_aci,
        source_number=source_number,
        source_name=source_name,
        source_device=source_device,
        conversation_id=conversation_id,
        group_id=group_id,
        group_name=group_name,
        group_revision=group_revision,
        message_timestamp=message_timestamp,
        target_message_timestamp=target_timestamp,
        text=text,
        expires_in_seconds=expires_in_seconds,
        view_once=view_once,
        reaction=reaction,
        quote=quote,
        receipt=receipt,
        typing_action=typing_action,
        attachments=attachments,
        bridge_event_digest=hashlib.sha256(raw_event).hexdigest(),
    )


def _data(value: object, *, fields: frozenset[str]) -> dict[str, object]:
    data = _object(value, label="data message")
    _allowed_fields(data, fields, label="data message")
    return data


def _data_kind(
    data: dict[str, object], *, sent: bool
) -> tuple[SignalNativeEventKindV1, int | None]:
    if data.get("remoteDelete") is not None:
        item = _object(data["remoteDelete"], label="remote delete")
        _allowed_fields(item, frozenset({"targetTimestamp", "timestamp"}), label="remote delete")
        value = item.get("targetTimestamp", item.get("timestamp"))
        return SignalNativeEventKindV1.REMOTE_DELETE, _timestamp(value, label="delete target")
    if data.get("adminDelete") is not None:
        item = _object(data["adminDelete"], label="admin delete")
        _allowed_fields(
            item,
            frozenset(
                {
                    "targetAuthor",
                    "targetAuthorNumber",
                    "targetAuthorUuid",
                    "targetTimestamp",
                    "targetSentTimestamp",
                }
            ),
            label="admin delete",
        )
        return SignalNativeEventKindV1.ADMIN_DELETE, _timestamp(
            item.get("targetTimestamp"), label="admin delete target"
        )
    if data.get("reaction") is not None:
        reaction = _object(data["reaction"], label="reaction")
        return SignalNativeEventKindV1.REACTION, _timestamp(
            reaction.get("targetSentTimestamp"), label="reaction target"
        )
    group_info = data.get("groupInfo")
    if type(group_info) is dict and group_info.get("type") == "UPDATE":
        return SignalNativeEventKindV1.GROUP_CHANGE, None
    return (
        SignalNativeEventKindV1.SENT_MESSAGE if sent else SignalNativeEventKindV1.MESSAGE,
        None,
    )


def _reaction(value: object) -> SignalReactionV1:
    item = _object(value, label="reaction")
    _allowed_fields(
        item,
        frozenset(
            {
                "emoji",
                "targetAuthor",
                "targetAuthorNumber",
                "targetAuthorUuid",
                "targetSentTimestamp",
                "isRemove",
            }
        ),
        label="reaction",
    )
    return SignalReactionV1(
        emoji=_text(item.get("emoji"), label="reaction emoji", maximum=64),
        target_author_aci=_aci(item.get("targetAuthorUuid"), label="reaction target author"),
        target_sent_timestamp=_timestamp(
            item.get("targetSentTimestamp"), label="reaction target timestamp"
        ),
        removed=_boolean(item.get("isRemove"), label="reaction removal"),
    )


def _receipt(value: object) -> SignalReceiptV1:
    item = _object(value, label="receipt")
    _fields(
        item,
        frozenset({"when", "isDelivery", "isRead", "isViewed", "timestamps"}),
        label="receipt",
    )
    kinds = [
        kind
        for field, kind in (
            ("isDelivery", "delivery"),
            ("isRead", "read"),
            ("isViewed", "viewed"),
        )
        if _boolean(item[field], label=field)
    ]
    if len(kinds) != 1:
        raise SignalNativeMalformedEvent("Signal receipt must have exactly one kind")
    timestamps = _array(item["timestamps"], label="receipt timestamps", maximum=10_000)
    return SignalReceiptV1(
        receipt_kind=cast(Literal["delivery", "read", "viewed"], kinds[0]),
        message_timestamps=tuple(
            _timestamp(timestamp, label="receipt message timestamp") for timestamp in timestamps
        ),
    )


def _quote(value: object) -> SignalQuoteV1:
    item = _object(value, label="quote")
    _allowed_fields(
        item,
        frozenset(
            {
                "id",
                "author",
                "authorNumber",
                "authorUuid",
                "text",
                "mentions",
                "attachments",
                "textStyles",
            }
        ),
        label="quote",
    )
    attachments = item.get("attachments", [])
    attachment_items = _array(attachments, label="quoted attachments", maximum=1_000)
    return SignalQuoteV1(
        target_sent_timestamp=_timestamp(item.get("id"), label="quote target"),
        author_aci=_aci(item.get("authorUuid"), label="quote author"),
        text=_optional_text(item.get("text"), label="quote text", maximum=1_048_576),
        attachment_count=len(attachment_items),
    )


def _attachments(value: object) -> tuple[SignalAttachmentMetadataV1, ...]:
    if value is None:
        return ()
    items = _array(value, label="attachments", maximum=1_000)
    result: list[SignalAttachmentMetadataV1] = []
    for value_item in items:
        item = _object(value_item, label="attachment")
        _fields(
            item,
            frozenset(
                {
                    "contentType",
                    "filename",
                    "id",
                    "size",
                    "width",
                    "height",
                    "caption",
                    "uploadTimestamp",
                    "isVoiceNote",
                }
            ),
            label="attachment",
        )
        result.append(
            SignalAttachmentMetadataV1(
                attachment_locator_digest=(
                    None
                    if item["id"] is None
                    else hashlib.sha256(
                        _text(item["id"], label="attachment ID", maximum=4096).encode()
                    ).hexdigest()
                ),
                content_type=_text(item["contentType"], label="content type", maximum=1024),
                filename=_optional_text(item["filename"], label="filename", maximum=4096),
                size_bytes=_optional_integer(item["size"], label="attachment size", minimum=0),
                width=_optional_integer(item["width"], label="attachment width"),
                height=_optional_integer(item["height"], label="attachment height"),
                caption=_optional_text(item["caption"], label="attachment caption", maximum=65_536),
                upload_timestamp=(
                    None
                    if item["uploadTimestamp"] is None
                    else _timestamp(item["uploadTimestamp"], label="attachment upload timestamp")
                ),
                is_voice_note=_boolean(item["isVoiceNote"], label="voice-note state"),
            )
        )
    return tuple(result)


def _conversation_id(
    group_id: str | None,
    source_aci: str | None,
    destination_aci: str | None,
    account_aci: str,
) -> str:
    if group_id is not None:
        return f"group:{group_id}"
    peer = destination_aci or source_aci
    if peer is not None:
        return f"recipient:{peer}"
    return f"account:{account_aci}"


def _json(raw: bytes) -> object:
    def reject_duplicates(pairs: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate field")
            result[key] = value
        return result

    try:
        return json.loads(raw, object_pairs_hook=reject_duplicates)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as error:
        raise SignalNativeMalformedEvent("Signal bridge event is malformed JSON") from error


def _object(value: object, *, label: str) -> dict[str, object]:
    if type(value) is not dict:
        raise SignalNativeMalformedEvent(f"Signal {label} must be an object")
    return cast(dict[str, object], value)


def _fields(value: dict[str, object], expected: frozenset[str], *, label: str) -> None:
    if frozenset(value) != expected:
        raise SignalNativeMalformedEvent(f"Signal {label} fields changed")


def _allowed_fields(value: dict[str, object], allowed: frozenset[str], *, label: str) -> None:
    if not value or not frozenset(value).issubset(allowed):
        raise SignalNativeMalformedEvent(f"Signal {label} fields changed")


def _array(value: object, *, label: str, maximum: int) -> list[object]:
    if type(value) is not list or len(value) > maximum:
        raise SignalNativeMalformedEvent(f"Signal {label} is invalid or exceeded its bound")
    return value


def _text(value: object, *, label: str, maximum: int) -> str:
    if type(value) is not str or not value.strip() or len(value) > maximum:
        raise SignalNativeMalformedEvent(f"Signal {label} is invalid")
    return value


def _optional_text(value: object, *, label: str, maximum: int) -> str | None:
    return None if value is None else _text(value, label=label, maximum=maximum)


def _integer(value: object, *, label: str, minimum: int = 1) -> int:
    if type(value) is not int or value < minimum or value > 9_007_199_254_740_991:
        raise SignalNativeMalformedEvent(f"Signal {label} is invalid")
    return value


def _optional_integer(value: object, *, label: str, minimum: int = 1) -> int | None:
    return None if value is None else _integer(value, label=label, minimum=minimum)


def _timestamp(value: object, *, label: str) -> int:
    return _integer(value, label=label)


def _boolean(value: object, *, label: str) -> bool:
    if type(value) is not bool:
        raise SignalNativeMalformedEvent(f"Signal {label} is invalid")
    return value


def _optional_boolean(value: object, *, label: str, default: bool) -> bool:
    return default if value is None else _boolean(value, label=label)


def _aci(value: object, *, label: str) -> str:
    text = _text(value, label=label, maximum=64)
    try:
        canonical = str(UUID(text))
    except ValueError as error:
        raise SignalNativeMalformedEvent(f"Signal {label} is invalid") from error
    if canonical != text:
        raise SignalNativeMalformedEvent(f"Signal {label} is not canonical")
    return text


def _optional_aci(value: object, *, label: str) -> str | None:
    return None if value is None else _aci(value, label=label)
