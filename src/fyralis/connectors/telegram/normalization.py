from __future__ import annotations

import base64
import binascii
import hashlib
import json
import unicodedata
from datetime import UTC, datetime
from typing import Literal, cast

from pydantic import ValidationError

from .errors import TelegramNormalizationError
from .types import (
    TelegramForwardV1,
    TelegramInstallationConfigV1,
    TelegramMediaDescriptorV1,
    TelegramMessagePageDossierV1,
    TelegramNormalizationLimitsV1,
    TelegramNormalizedMessageV1,
    TelegramPollOptionV1,
    TelegramPollV1,
    TelegramRawPageResponseV1,
    TelegramReactionV1,
    TelegramReplyV1,
    TelegramSenderReferenceV1,
    TelegramSenderV1,
    TelegramServiceEventV1,
    TelegramTextEntityV1,
    telegram_authority_digest_v1,
)

_BUNDLE_FIELDS = frozenset(
    {
        "account_user_id",
        "authority_digest",
        "chat_id",
        "complete",
        "custody_kind",
        "installation_generation",
        "next_cursor",
        "process_response_base64",
        "process_response_sha256",
        "request_cursor",
        "schema_version",
    }
)
_PROVIDER_FIELDS = frozenset({"messages", "schema_version", "transport_sequence"})
_NATIVE_PROVIDER_FIELDS = frozenset(
    {"events", "messages", "native_responses", "schema_version", "transport_sequence"}
)
_NATIVE_RESPONSE_FIELDS = frozenset({"operation", "raw_base64", "raw_sha256"})
_MESSAGE_FIELDS = frozenset(
    {
        "album_id",
        "chat_id",
        "edited_at",
        "entities",
        "forward",
        "has_protected_content",
        "id",
        "media",
        "poll",
        "reactions",
        "reply",
        "reply_markup_present",
        "sender",
        "sent_at",
        "service",
        "text",
        "topic_root_message_id",
        "ttl_seconds",
    }
)


def _canonical_bytes(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def _digest(value: object) -> str:
    return hashlib.sha256(_canonical_bytes(value)).hexdigest()


def _closed_json(raw: bytes, *, label: str) -> dict[str, object]:
    def reject_duplicates(pairs: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate field")
            result[key] = value
        return result

    try:
        value = json.loads(raw, object_pairs_hook=reject_duplicates)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as error:
        raise TelegramNormalizationError(f"invalid {label} JSON") from error
    if type(value) is not dict:
        raise TelegramNormalizationError(f"invalid {label} object")
    return value


def _exact(value: object, fields: frozenset[str], *, label: str) -> dict[str, object]:
    if type(value) is not dict or frozenset(value) != fields:
        raise TelegramNormalizationError(f"invalid {label} fields")
    return cast(dict[str, object], value)


def _array(value: object, *, label: str, maximum: int) -> list[object]:
    if type(value) is not list or len(value) > maximum:
        raise TelegramNormalizationError(f"{label} bound exceeded")
    return value


def _integer(value: object, *, label: str, minimum: int = 1) -> int:
    if type(value) is not int or value < minimum:
        raise TelegramNormalizationError(f"invalid {label}")
    return value


def _chat_id(value: object, *, label: str) -> int:
    if type(value) is not int or value == 0 or abs(value) > 9_007_199_254_740_991:
        raise TelegramNormalizationError(f"invalid {label}")
    return value


def _boolean(value: object, *, label: str) -> bool:
    if type(value) is not bool:
        raise TelegramNormalizationError(f"invalid {label}")
    return value


def _text(
    value: object,
    *,
    label: str,
    maximum: int,
    blank: bool = False,
) -> str:
    if type(value) is not str or len(value) > maximum or (not blank and not value.strip()):
        raise TelegramNormalizationError(f"invalid {label}")
    normalized = unicodedata.normalize("NFC", value).replace("\r\n", "\n").replace("\r", "\n")
    if any(ord(character) < 32 and character not in {"\n", "\t"} for character in normalized):
        raise TelegramNormalizationError(f"invalid {label}")
    return normalized


def _optional_text(value: object, *, label: str, maximum: int) -> str | None:
    return None if value is None else _text(value, label=label, maximum=maximum, blank=True)


def _instant(value: object, *, label: str) -> str:
    raw = _text(value, label=label, maximum=64)
    try:
        parsed = datetime.fromisoformat(raw[:-1] + "+00:00" if raw.endswith("Z") else raw)
    except ValueError as error:
        raise TelegramNormalizationError(f"invalid {label}") from error
    if parsed.tzinfo is None:
        raise TelegramNormalizationError(f"invalid {label} without time zone")
    return parsed.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _optional_instant(value: object, *, label: str) -> str | None:
    return None if value is None else _instant(value, label=label)


def _decode(value: object, *, label: str, maximum: int) -> bytes:
    encoded = _text(value, label=label, maximum=maximum * 2 + 16)
    try:
        decoded = base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error) as error:
        raise TelegramNormalizationError(f"invalid {label}") from error
    if len(decoded) > maximum:
        raise TelegramNormalizationError(f"{label} bound exceeded")
    return decoded


def _sender(value: object) -> TelegramSenderV1:
    item = _exact(
        value,
        frozenset({"display_name", "id", "is_bot", "kind", "username"}),
        label="sender",
    )
    kind = _text(item["kind"], label="sender kind", maximum=16)
    if kind not in {"user", "chat"}:
        raise TelegramNormalizationError("invalid sender kind")
    provider_id = _chat_id(item["id"], label="sender ID")
    if kind == "user" and provider_id < 0:
        raise TelegramNormalizationError("invalid user sender ID")
    return TelegramSenderV1(
        kind=cast(Literal["user", "chat"], kind),
        provider_id=provider_id,
        is_bot=_boolean(item["is_bot"], label="sender bot state"),
        display_name=_text(item["display_name"], label="sender display name", maximum=4096),
        username=_optional_text(item["username"], label="sender username", maximum=4096),
    )


def _entities(
    value: object, text: str, limits: TelegramNormalizationLimitsV1
) -> tuple[TelegramTextEntityV1, ...]:
    raw = _array(value, label="entity", maximum=limits.max_entities_per_message)
    text_length = len(text.encode("utf-16-le")) // 2
    result: list[TelegramTextEntityV1] = []
    for value_item in raw:
        item = _exact(
            value_item,
            frozenset({"kind", "length_utf16", "offset_utf16", "url", "user_id"}),
            label="entity",
        )
        offset = _integer(item["offset_utf16"], label="entity offset", minimum=0)
        length = _integer(item["length_utf16"], label="entity length")
        if offset + length > text_length:
            raise TelegramNormalizationError("entity range exceeds formatted text")
        kind = _text(item["kind"], label="entity kind", maximum=64)
        url = _optional_text(item["url"], label="entity URL", maximum=8192)
        user_id = (
            None if item["user_id"] is None else _integer(item["user_id"], label="entity user ID")
        )
        if (kind == "text_link") != (url is not None) or (kind == "text_mention") != (
            user_id is not None
        ):
            raise TelegramNormalizationError("entity target does not match kind")
        try:
            result.append(
                TelegramTextEntityV1(
                    kind=cast(
                        Literal[
                            "mention",
                            "text_link",
                            "text_mention",
                            "url",
                            "email",
                            "hashtag",
                            "bot_command",
                            "code",
                            "pre",
                            "bold",
                            "italic",
                            "underline",
                            "strikethrough",
                            "spoiler",
                            "custom_emoji",
                        ],
                        kind,
                    ),
                    offset_utf16=offset,
                    length_utf16=length,
                    url=url,
                    user_id=user_id,
                )
            )
        except ValidationError as error:
            raise TelegramNormalizationError("unsupported entity kind") from error
    return tuple(sorted(result, key=lambda item: (item.offset_utf16, item.length_utf16, item.kind)))


def _reply(value: object, limits: TelegramNormalizationLimitsV1) -> TelegramReplyV1 | None:
    if value is None:
        return None
    item = _exact(value, frozenset({"quoted_text", "target_message_id"}), label="reply")
    return TelegramReplyV1(
        target_message_id=_integer(item["target_message_id"], label="reply target"),
        quoted_text=_optional_text(
            item["quoted_text"], label="quoted text", maximum=limits.max_text_characters
        ),
    )


def _forward(value: object) -> TelegramForwardV1 | None:
    if value is None:
        return None
    item = _exact(
        value,
        frozenset(
            {"author_signature", "kind", "sent_at", "source_id", "source_message_id", "source_name"}
        ),
        label="forward",
    )
    kind = _text(item["kind"], label="forward kind", maximum=16)
    source_id = (
        None
        if item["source_id"] is None
        else _chat_id(item["source_id"], label="forward source ID")
    )
    if kind in {"user", "chat"} and source_id is None:
        raise TelegramNormalizationError("forward origin identity is missing")
    try:
        return TelegramForwardV1(
            kind=cast(Literal["user", "chat", "hidden", "imported"], kind),
            source_id=source_id,
            source_name=_optional_text(
                item["source_name"], label="forward source name", maximum=4096
            ),
            source_message_id=(
                None
                if item["source_message_id"] is None
                else _integer(item["source_message_id"], label="forward message ID")
            ),
            sent_at=_optional_instant(item["sent_at"], label="forward sent time"),
            author_signature=_optional_text(
                item["author_signature"], label="forward author signature", maximum=4096
            ),
        )
    except ValidationError as error:
        raise TelegramNormalizationError("invalid forward origin") from error


def _media(
    value: object, limits: TelegramNormalizationLimitsV1
) -> tuple[TelegramMediaDescriptorV1, ...]:
    raw = _array(value, label="media", maximum=limits.max_media_per_message)
    result: list[TelegramMediaDescriptorV1] = []
    for value_item in raw:
        item = _exact(
            value_item,
            frozenset(
                {"file_name", "kind", "mime_type", "ordinal", "provider_file_id", "size_bytes"}
            ),
            label="media",
        )
        try:
            result.append(
                TelegramMediaDescriptorV1(
                    ordinal=_integer(item["ordinal"], label="media ordinal", minimum=0),
                    provider_file_id=_text(
                        item["provider_file_id"], label="provider file ID", maximum=4096
                    ),
                    kind=cast(
                        Literal[
                            "photo",
                            "video",
                            "document",
                            "audio",
                            "voice",
                            "animation",
                            "sticker",
                        ],
                        _text(item["kind"], label="media kind", maximum=64),
                    ),
                    file_name=_optional_text(
                        item["file_name"], label="media file name", maximum=4096
                    ),
                    mime_type=_optional_text(
                        item["mime_type"], label="media MIME type", maximum=512
                    ),
                    size_bytes=None
                    if item["size_bytes"] is None
                    else _integer(item["size_bytes"], label="media size", minimum=0),
                )
            )
        except ValidationError as error:
            raise TelegramNormalizationError("invalid media descriptor") from error
    if tuple(item.ordinal for item in result) != tuple(range(len(result))):
        raise TelegramNormalizationError("media ordinals are not contiguous")
    return tuple(result)


def _reactions(
    value: object, limits: TelegramNormalizationLimitsV1
) -> tuple[TelegramReactionV1, ...]:
    raw = _array(value, label="reaction", maximum=limits.max_reactions_per_message)
    result: list[TelegramReactionV1] = []
    for value_item in raw:
        item = _exact(
            value_item,
            frozenset({"actor_senders", "actors_complete", "key", "total_count"}),
            label="reaction",
        )
        actor_values = _array(item["actor_senders"], label="reaction actor", maximum=100_000)
        actors: list[TelegramSenderReferenceV1] = []
        for actor_value in actor_values:
            actor = _exact(actor_value, frozenset({"id", "kind"}), label="reaction actor")
            actor_kind = _text(actor["kind"], label="reaction actor kind", maximum=16)
            if actor_kind not in {"user", "chat"}:
                raise TelegramNormalizationError("invalid reaction actor kind")
            actor_id = _chat_id(actor["id"], label="reaction actor ID")
            if actor_kind == "user" and actor_id < 0:
                raise TelegramNormalizationError("invalid reaction user actor ID")
            actors.append(
                TelegramSenderReferenceV1(
                    kind=cast(Literal["user", "chat"], actor_kind),
                    provider_id=actor_id,
                )
            )
        actor_senders = tuple(sorted(actors, key=lambda actor: (actor.kind, actor.provider_id)))
        try:
            result.append(
                TelegramReactionV1(
                    key=_text(item["key"], label="reaction key", maximum=4096),
                    total_count=_integer(item["total_count"], label="reaction total", minimum=0),
                    actor_senders=actor_senders,
                    actors_complete=_boolean(
                        item["actors_complete"], label="reaction attribution state"
                    ),
                )
            )
        except ValidationError as error:
            raise TelegramNormalizationError("invalid reaction attribution") from error
    if len({item.key for item in result}) != len(result):
        raise TelegramNormalizationError("duplicate reaction key")
    return tuple(sorted(result, key=lambda item: item.key))


def _poll(value: object, limits: TelegramNormalizationLimitsV1) -> TelegramPollV1 | None:
    if value is None:
        return None
    item = _exact(
        value,
        frozenset(
            {"is_anonymous", "is_closed", "options", "poll_id", "question", "total_voter_count"}
        ),
        label="poll",
    )
    raw_options = _array(item["options"], label="poll option", maximum=limits.max_poll_options)
    options: list[TelegramPollOptionV1] = []
    for value_option in raw_options:
        option = _exact(
            value_option,
            frozenset({"is_chosen", "option_id", "text", "voter_count"}),
            label="poll option",
        )
        options.append(
            TelegramPollOptionV1(
                option_id=_text(option["option_id"], label="poll option ID", maximum=4096),
                text=_text(
                    option["text"],
                    label="poll option text",
                    maximum=limits.max_text_characters,
                    blank=True,
                ),
                voter_count=_integer(option["voter_count"], label="poll option votes", minimum=0),
                is_chosen=_boolean(option["is_chosen"], label="chosen poll option"),
            )
        )
    if not options or len({option.option_id for option in options}) != len(options):
        raise TelegramNormalizationError("invalid poll options")
    return TelegramPollV1(
        poll_id=_text(item["poll_id"], label="poll ID", maximum=4096),
        question=_text(item["question"], label="poll question", maximum=limits.max_text_characters),
        total_voter_count=_integer(item["total_voter_count"], label="poll total votes", minimum=0),
        is_anonymous=_boolean(item["is_anonymous"], label="poll anonymity"),
        is_closed=_boolean(item["is_closed"], label="poll closed state"),
        options=tuple(options),
    )


def _service(value: object) -> TelegramServiceEventV1 | None:
    if value is None:
        return None
    item = _exact(
        value,
        frozenset({"kind", "subject_user_ids", "target_message_id", "title"}),
        label="service event",
    )
    subjects = _array(item["subject_user_ids"], label="service subject", maximum=100_000)
    try:
        return TelegramServiceEventV1(
            kind=cast(
                Literal[
                    "member_added",
                    "member_removed",
                    "title_changed",
                    "photo_changed",
                    "message_pinned",
                    "topic_created",
                    "topic_edited",
                    "topic_closed",
                    "topic_reopened",
                    "other",
                ],
                _text(item["kind"], label="service event kind", maximum=64),
            ),
            subject_user_ids=tuple(
                sorted(_integer(subject, label="service subject ID") for subject in subjects)
            ),
            target_message_id=None
            if item["target_message_id"] is None
            else _integer(item["target_message_id"], label="service target message"),
            title=_optional_text(item["title"], label="service title", maximum=4096),
        )
    except ValidationError as error:
        raise TelegramNormalizationError("invalid service event") from error


def _message(
    value: object,
    *,
    generation: int,
    account_user_id: int,
    limits: TelegramNormalizationLimitsV1,
) -> TelegramNormalizedMessageV1:
    item = _exact(value, _MESSAGE_FIELDS, label="message")
    chat_id = _chat_id(item["chat_id"], label="message chat ID")
    message_id = _integer(item["id"], label="message ID")
    text = _text(item["text"], label="message text", maximum=limits.max_text_characters, blank=True)
    sender = _sender(item["sender"])
    sent_at = _instant(item["sent_at"], label="message sent time")
    edited_at = _optional_instant(item["edited_at"], label="message edited time")
    entities = _entities(item["entities"], text, limits)
    reply = _reply(item["reply"], limits)
    topic_root = (
        None
        if item["topic_root_message_id"] is None
        else _integer(item["topic_root_message_id"], label="topic root message ID")
    )
    forward = _forward(item["forward"])
    media = _media(item["media"], limits)
    album_id = _optional_text(item["album_id"], label="album ID", maximum=4096)
    reactions = _reactions(item["reactions"], limits)
    poll = _poll(item["poll"], limits)
    service = _service(item["service"])
    protected = _boolean(item["has_protected_content"], label="protected content state")
    ttl = (
        None if item["ttl_seconds"] is None else _integer(item["ttl_seconds"], label="TTL seconds")
    )
    reply_markup = _boolean(item["reply_markup_present"], label="reply markup state")
    if service is not None and (text or poll is not None or media):
        raise TelegramNormalizationError("service event cannot masquerade as message content")
    identity = {
        "account_user_id": account_user_id,
        "chat_id": chat_id,
        "installation_generation": generation,
        "message_id": message_id,
    }
    content = {
        **identity,
        "edited_at": edited_at,
        "entities": [entity.model_dump(mode="json") for entity in entities],
        "has_protected_content": protected,
        "media": [entry.model_dump(mode="json") for entry in media],
        "reply_markup_present": reply_markup,
        "sender": sender.model_dump(mode="json"),
        "sent_at": sent_at,
        "service": None if service is None else service.model_dump(mode="json"),
        "text": text,
        "ttl_seconds": ttl,
    }
    relationships = {
        **identity,
        "album_id": album_id,
        "forward": None if forward is None else forward.model_dump(mode="json"),
        "reply": None if reply is None else reply.model_dump(mode="json"),
        "topic_root_message_id": topic_root,
    }
    interactions = {
        **identity,
        "poll": None if poll is None else poll.model_dump(mode="json"),
        "reactions": [reaction.model_dump(mode="json") for reaction in reactions],
    }
    content_digest = _digest(content)
    relationship_digest = _digest(relationships)
    interaction_digest = _digest(interactions)
    try:
        return TelegramNormalizedMessageV1(
            installation_generation=generation,
            account_user_id=account_user_id,
            chat_id=chat_id,
            message_id=message_id,
            sender=sender,
            sent_at=sent_at,
            edited_at=edited_at,
            text=text,
            entities=entities,
            reply=reply,
            topic_root_message_id=topic_root,
            forward=forward,
            media=media,
            album_id=album_id,
            reactions=reactions,
            poll=poll,
            service=service,
            has_protected_content=protected,
            ttl_seconds=ttl,
            reply_markup_present=reply_markup,
            raw_revision_sha256=_digest(item),
            content_revision_sha256=content_digest,
            relationship_revision_sha256=relationship_digest,
            interaction_revision_sha256=interaction_digest,
            semantic_revision_sha256=_digest(
                {
                    **identity,
                    "content_revision_sha256": content_digest,
                    "interaction_revision_sha256": interaction_digest,
                    "relationship_revision_sha256": relationship_digest,
                }
            ),
        )
    except ValidationError as error:
        raise TelegramNormalizationError("normalized message contract is invalid") from error


def _replay_telegram_raw_bundle_v1(
    raw_bundle: bytes,
    configuration: TelegramInstallationConfigV1,
    *,
    limits: TelegramNormalizationLimitsV1 | None = None,
) -> tuple[
    TelegramNormalizationLimitsV1,
    TelegramRawPageResponseV1,
    bytes,
    int,
    int,
    Literal["history", "updates"],
    str,
]:
    selected_limits = limits or TelegramNormalizationLimitsV1()
    if len(raw_bundle) > selected_limits.max_raw_bundle_bytes:
        raise TelegramNormalizationError("raw bundle bound exceeded")
    bundle = _exact(
        _closed_json(raw_bundle, label="raw bundle"), _BUNDLE_FIELDS, label="raw bundle"
    )
    if bundle["schema_version"] != "telegram-raw-page-v1":
        raise TelegramNormalizationError("unsupported raw bundle version")
    authority_digest = telegram_authority_digest_v1(configuration)
    if bundle["authority_digest"] != authority_digest:
        raise TelegramNormalizationError("raw bundle authority mismatch")
    generation = _integer(bundle["installation_generation"], label="installation generation")
    account_user_id = _integer(bundle["account_user_id"], label="account user ID")
    if (
        generation != configuration.installation_generation
        or account_user_id != configuration.expected_account_user_id
    ):
        raise TelegramNormalizationError("raw bundle authority coordinates mismatch")
    custody_kind = bundle["custody_kind"]
    if custody_kind not in {"history", "updates"}:
        raise TelegramNormalizationError("unsupported custody kind")
    bundle_complete = _boolean(bundle["complete"], label="custody completion state")
    bundle_chat_id = (
        None if bundle["chat_id"] is None else _chat_id(bundle["chat_id"], label="custody chat ID")
    )
    process_raw = _decode(
        bundle["process_response_base64"],
        label="process response base64",
        maximum=selected_limits.max_process_response_bytes,
    )
    if hashlib.sha256(process_raw).hexdigest() != bundle["process_response_sha256"]:
        raise TelegramNormalizationError("process response digest mismatch")
    try:
        process = TelegramRawPageResponseV1.model_validate_json(process_raw)
    except ValidationError as error:
        raise TelegramNormalizationError("invalid process response contract") from error
    expected_method = "history_page" if custody_kind == "history" else "update_batch"
    if process.method != expected_method:
        raise TelegramNormalizationError("custody kind and process method disagree")
    if (
        process.account_user_id != account_user_id
        or process.chat_id != bundle_chat_id
        or process.request_cursor != bundle["request_cursor"]
        or process.next_cursor != bundle["next_cursor"]
        or process.complete != bundle_complete
    ):
        raise TelegramNormalizationError("process response does not match custody coordinates")
    provider_raw = _decode(
        process.provider_payload_base64,
        label="provider payload base64",
        maximum=selected_limits.max_provider_payload_bytes,
    )
    if hashlib.sha256(provider_raw).hexdigest() != process.provider_payload_sha256:
        raise TelegramNormalizationError("provider payload digest mismatch")
    return (
        selected_limits,
        process,
        provider_raw,
        generation,
        account_user_id,
        cast(Literal["history", "updates"], custody_kind),
        authority_digest,
    )


def normalize_telegram_raw_page_v1(
    raw_bundle: bytes,
    configuration: TelegramInstallationConfigV1,
    *,
    limits: TelegramNormalizationLimitsV1 | None = None,
) -> TelegramMessagePageDossierV1:
    (
        selected_limits,
        process,
        provider_raw,
        generation,
        account_user_id,
        custody_kind,
        authority_digest,
    ) = _replay_telegram_raw_bundle_v1(raw_bundle, configuration, limits=limits)
    provider_value = _closed_json(provider_raw, label="provider payload")
    schema_version = provider_value.get("schema_version")
    native = schema_version == "telegram-selected-native-page-v2"
    provider = _exact(
        provider_value,
        _NATIVE_PROVIDER_FIELDS if native else _PROVIDER_FIELDS,
        label="provider payload",
    )
    if schema_version not in {
        "telegram-selected-message-page-v1",
        "telegram-selected-native-page-v2",
    }:
        raise TelegramNormalizationError("unsupported provider payload version")
    _text(provider["transport_sequence"], label="transport sequence", maximum=4096)
    raw_events: list[object] = []
    if native:
        raw_events = _array(
            provider["events"],
            label="lifecycle event",
            maximum=selected_limits.max_messages_per_page,
        )
        native_responses = _array(
            provider["native_responses"], label="native response", maximum=100_000
        )
        for raw_response in native_responses:
            response = _exact(
                raw_response,
                _NATIVE_RESPONSE_FIELDS,
                label="native response",
            )
            _text(response["operation"], label="native operation", maximum=128)
            exact_raw = _decode(
                response["raw_base64"],
                label="native response base64",
                maximum=selected_limits.max_provider_payload_bytes,
            )
            if hashlib.sha256(exact_raw).hexdigest() != response["raw_sha256"]:
                raise TelegramNormalizationError("native response digest mismatch")
    raw_messages = _array(
        provider["messages"], label="message", maximum=selected_limits.max_messages_per_page
    )
    if len(raw_messages) + len(raw_events) != process.item_count:
        raise TelegramNormalizationError("provider item count does not match process response")
    if custody_kind == "history" and raw_events:
        raise TelegramNormalizationError("history page contains lifecycle controls")
    normalized_messages = tuple(
        _message(
            raw,
            generation=generation,
            account_user_id=account_user_id,
            limits=selected_limits,
        )
        for raw in raw_messages
    )
    messages_by_identity = {(item.chat_id, item.message_id): item for item in normalized_messages}
    if len(messages_by_identity) != len(normalized_messages) and not (
        native and custody_kind == "updates"
    ):
        raise TelegramNormalizationError("duplicate message identity")
    messages = tuple(
        sorted(messages_by_identity.values(), key=lambda item: (item.chat_id, item.message_id))
    )
    selected_chats = {item.chat_id for item in configuration.selected_dialogs}
    if not {item.chat_id for item in messages} <= selected_chats:
        raise TelegramNormalizationError("message belongs to an unselected dialog")
    if custody_kind == "history" and any(item.chat_id != process.chat_id for item in messages):
        raise TelegramNormalizationError("history message belongs to another dialog")
    if custody_kind == "updates" and not {item.chat_id for item in messages} <= set(
        process.chat_ids
    ):
        raise TelegramNormalizationError("update dialog coordinates do not match messages")
    revisions = [
        {
            "chat_id": item.chat_id,
            "message_id": item.message_id,
            "semantic_revision_sha256": item.semantic_revision_sha256,
        }
        for item in messages
    ]
    try:
        return TelegramMessagePageDossierV1(
            installation_generation=generation,
            authority_digest=authority_digest,
            account_user_id=account_user_id,
            custody_kind=custody_kind,
            request_cursor=process.request_cursor,
            next_cursor=process.next_cursor,
            complete=process.complete,
            messages=messages,
            provider_payload_sha256=process.provider_payload_sha256,
            semantic_revision_sha256=_digest(
                {
                    "account_user_id": account_user_id,
                    "installation_generation": generation,
                    "messages": revisions,
                }
            ),
            raw_bundle_sha256=hashlib.sha256(raw_bundle).hexdigest(),
        )
    except ValidationError as error:
        raise TelegramNormalizationError("normalized page dossier is invalid") from error
