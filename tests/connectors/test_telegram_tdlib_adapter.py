from __future__ import annotations

import base64
import hashlib
import json
from collections.abc import Mapping

import pytest
from pydantic import SecretStr

from fyralis.connectors.telegram.client import TelegramAcquisitionClientV1
from fyralis.connectors.telegram.custody import telegram_raw_page_bundle_v1
from fyralis.connectors.telegram.lifecycle import normalize_telegram_lifecycle_updates_v1
from fyralis.connectors.telegram.normalization import normalize_telegram_raw_page_v1
from fyralis.connectors.telegram.tdlib import TDLibExactResponseV1
from fyralis.connectors.telegram.tdlib_adapter import (
    TelegramTDLibAdapterError,
    TelegramTDLibProcessAdapterV1,
)
from fyralis.connectors.telegram.types import (
    TelegramAccountResponseV1,
    TelegramAuthorizationResponseV1,
    TelegramDialogPageResponseV1,
    TelegramProcessCommandV1,
    TelegramProcessMethodV1,
    TelegramRawPageResponseV1,
    telegram_process_command_bytes_v1,
)
from tests.connectors.test_telegram_contracts import _authority
from tests.connectors.test_telegram_normalization import (
    _bundle,
    _configuration,
)


def _exact(value: dict[str, object]) -> TDLibExactResponseV1:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    return TDLibExactResponseV1(value=value, raw=raw)


class ScriptedTDLib:
    def __init__(
        self,
        *responses: TDLibExactResponseV1,
        updates: list[TDLibExactResponseV1 | None] | None = None,
    ) -> None:
        self.responses = list(responses)
        self.updates = list(updates or [])
        self.requests: list[dict[str, object]] = []

    def request_exact(
        self, payload: Mapping[str, object], *, timeout_seconds: float
    ) -> TDLibExactResponseV1:
        assert timeout_seconds == 10
        self.requests.append(dict(payload))
        return self.responses.pop(0)

    def poll_update_exact(self, *, timeout_seconds: float) -> TDLibExactResponseV1 | None:
        assert timeout_seconds == 0
        return self.updates.pop(0) if self.updates else None


def _user() -> dict[str, object]:
    return {
        "@type": "user",
        "first_name": "Zoë",
        "id": 501,
        "last_name": "Rivera",
        "type": {"@type": "userTypeRegular"},
        "usernames": {"@type": "usernames", "active_usernames": ["zoe"]},
    }


def test_tdlib_adapter_translates_authorization_and_account_without_exposing_secrets() -> None:
    client = ScriptedTDLib(
        _exact(
            {
                "@type": "authorizationStateWaitOtherDeviceConfirmation",
                "link": "tg://login?token=synthetic-secret",
            }
        ),
        _exact(
            {
                "@type": "user",
                "first_name": "Synthetic",
                "id": 900000001,
                "last_name": "Operator",
                "type": {"@type": "userTypeRegular"},
                "usernames": {
                    "@type": "usernames",
                    "active_usernames": ["operator", "atlas_operator"],
                },
            }
        ),
    )
    adapter = TelegramTDLibProcessAdapterV1(client, _configuration())

    authorization = TelegramAuthorizationResponseV1.model_validate_json(
        adapter.exchange(
            telegram_process_command_bytes_v1(
                TelegramProcessCommandV1(method=TelegramProcessMethodV1.AUTHORIZATION_STATE)
            )
        ),
        strict=True,
    )
    account = TelegramAccountResponseV1.model_validate_json(
        adapter.exchange(
            telegram_process_command_bytes_v1(
                TelegramProcessCommandV1(method=TelegramProcessMethodV1.ACCOUNT_IDENTITY)
            )
        ),
        strict=True,
    )

    assert authorization.authorization.qr_link is not None
    assert authorization.authorization.qr_link.get_secret_value().endswith("synthetic-secret")
    assert account.account.display_name == "Synthetic Operator"
    assert account.account.usernames == ("atlas_operator", "operator")
    assert "synthetic-secret" not in repr(adapter)


def test_tdlib_adapter_rejects_duplicate_process_command_fields() -> None:
    adapter = TelegramTDLibProcessAdapterV1(ScriptedTDLib(), _configuration())

    with pytest.raises(TelegramTDLibAdapterError, match="malformed"):
        adapter.exchange(
            b'{"method":"authorization_state","method":"update_batch","protocol_version":1}'
        )


def test_tdlib_adapter_enforces_process_response_ceiling() -> None:
    configuration = _configuration().model_copy(
        update={
            "limits": _configuration().limits.model_copy(
                update={"max_process_response_bytes": 1024}
            )
        }
    )
    adapter = TelegramTDLibProcessAdapterV1(
        ScriptedTDLib(
            _exact(
                {
                    "@type": "authorizationStateWaitOtherDeviceConfirmation",
                    "link": "tg://login?token=" + "x" * 2_000,
                }
            )
        ),
        configuration,
    )

    with pytest.raises(TelegramTDLibAdapterError, match="response exceeded"):
        adapter.exchange(
            telegram_process_command_bytes_v1(
                TelegramProcessCommandV1(method=TelegramProcessMethodV1.AUTHORIZATION_STATE)
            )
        )


def test_tdlib_adapter_drives_qr_code_and_password_authorization_actions() -> None:
    client = ScriptedTDLib(
        _exact({"@type": "ok"}),
        _exact(
            {
                "@type": "authorizationStateWaitOtherDeviceConfirmation",
                "link": "tg://login?token=synthetic",
            }
        ),
        _exact({"@type": "ok"}),
        _exact(
            {
                "@type": "authorizationStateReady",
            }
        ),
    )
    adapter = TelegramTDLibProcessAdapterV1(client, _configuration())

    qr = TelegramAuthorizationResponseV1.model_validate_json(
        adapter.exchange(
            telegram_process_command_bytes_v1(
                TelegramProcessCommandV1(method=TelegramProcessMethodV1.REQUEST_QR_AUTHORIZATION)
            )
        ),
        strict=True,
    )
    ready = TelegramAuthorizationResponseV1.model_validate_json(
        adapter.exchange(
            telegram_process_command_bytes_v1(
                TelegramProcessCommandV1(
                    method=TelegramProcessMethodV1.SUBMIT_AUTHENTICATION_PASSWORD,
                    authentication_password=SecretStr("synthetic-password"),
                )
            )
        ),
        strict=True,
    )

    assert qr.authorization.state == "wait_other_device_confirmation"
    assert ready.authorization.state == "ready"
    assert client.requests == [
        {"@type": "requestQrCodeAuthentication", "other_user_ids": []},
        {"@type": "getAuthorizationState"},
        {"@type": "checkAuthenticationPassword", "password": "synthetic-password"},
        {"@type": "getAuthorizationState"},
    ]


def test_tdlib_adapter_allows_pre_installation_identity_but_not_acquisition() -> None:
    client = ScriptedTDLib(_exact(_user()))
    adapter = TelegramTDLibProcessAdapterV1(client, _authority())

    account = TelegramAccountResponseV1.model_validate_json(
        adapter.exchange(
            telegram_process_command_bytes_v1(
                TelegramProcessCommandV1(method=TelegramProcessMethodV1.ACCOUNT_IDENTITY)
            )
        ),
        strict=True,
    )

    assert account.account.user_id == 501
    with pytest.raises(TelegramTDLibAdapterError, match="finalized installation"):
        adapter.exchange(
            telegram_process_command_bytes_v1(
                TelegramProcessCommandV1(
                    method=TelegramProcessMethodV1.HISTORY_PAGE,
                    chat_id=-100103,
                )
            )
        )


def test_tdlib_adapter_preserves_exact_dialog_and_history_responses() -> None:
    client = ScriptedTDLib(
        _exact({"@type": "ok"}),
        _exact({"@type": "chats", "chat_ids": [-100103], "total_count": 1}),
        _exact(
            {
                "@type": "chat",
                "chat_lists": [{"@type": "chatListMain"}],
                "has_protected_content": False,
                "id": -100103,
                "title": "Atlas Partnerships",
                "type": {
                    "@type": "chatTypeSupergroup",
                    "is_channel": False,
                    "supergroup_id": 103,
                },
            }
        ),
        _exact(
            {
                "@type": "supergroup",
                "id": 103,
                "is_forum": True,
                "usernames": {
                    "@type": "usernames",
                    "active_usernames": ["atlas_partnerships"],
                },
            }
        ),
        _exact(
            {
                "@type": "messages",
                "messages": [
                    {
                        "@type": "message",
                        "auto_delete_in": 0,
                        "chat_id": -100103,
                        "content": {
                            "@type": "messageText",
                            "text": {
                                "@type": "formattedText",
                                "entities": [],
                                "text": "Launch approved",
                            },
                        },
                        "date": 1793265600,
                        "edit_date": 0,
                        "forward_info": None,
                        "id": 7002,
                        "interaction_info": None,
                        "media_album_id": 0,
                        "reply_markup": None,
                        "reply_to": None,
                        "sender_id": {"@type": "messageSenderUser", "user_id": 501},
                        "self_destruct_type": None,
                        "topic_id": None,
                    }
                ],
                "total_count": 1,
            }
        ),
        _exact(_user()),
    )
    configuration = _configuration()
    adapter = TelegramTDLibProcessAdapterV1(client, configuration)

    dialogs_raw = adapter.exchange(
        telegram_process_command_bytes_v1(
            TelegramProcessCommandV1(method=TelegramProcessMethodV1.DIALOG_PAGE)
        )
    )
    dialogs = TelegramDialogPageResponseV1.model_validate_json(dialogs_raw, strict=True)
    history_raw = adapter.exchange(
        telegram_process_command_bytes_v1(
            TelegramProcessCommandV1(
                method=TelegramProcessMethodV1.HISTORY_PAGE,
                chat_id=-100103,
            )
        )
    )
    history = TelegramRawPageResponseV1.model_validate_json(history_raw, strict=True)
    provider_raw = base64.b64decode(history.provider_payload_base64, validate=True)
    provider = json.loads(provider_raw)

    assert dialogs.dialogs[0].is_forum is True
    assert dialogs.dialogs[0].username == "atlas_partnerships"
    assert len(dialogs.native_responses) == 4
    assert provider["schema_version"] == "telegram-selected-native-page-v2"
    assert [item["operation"] for item in provider["native_responses"]] == [
        "getChatHistory",
        "getUser",
    ]
    assert hashlib.sha256(provider_raw).hexdigest() == history.provider_payload_sha256
    dossier = normalize_telegram_raw_page_v1(_bundle(provider), configuration)
    assert dossier.messages[0].text == "Launch approved"
    assert dossier.messages[0].sender.display_name == "Zoë Rivera"
    assert dossier.messages[0].message_id == 7002
    assert history.next_cursor == "before:7002"

    assert [request["@type"] for request in client.requests] == [
        "loadChats",
        "getChats",
        "getChat",
        "getSupergroup",
        "getChatHistory",
        "getUser",
    ]


def test_tdlib_adapter_filters_unselected_updates_and_preserves_selected_lifecycle() -> None:
    unselected = _exact(
        {
            "@type": "updateNewMessage",
            "message": {"@type": "message", "chat_id": -100999, "id": 1},
        }
    )
    deleted = _exact(
        {
            "@type": "updateDeleteMessages",
            "chat_id": -100103,
            "from_cache": False,
            "is_permanent": True,
            "message_ids": [7001],
        }
    )
    selected = _exact(
        {
            "@type": "updateNewMessage",
            "message": {
                "@type": "message",
                "auto_delete_in": 0,
                "chat_id": -100103,
                "content": {
                    "@type": "messageText",
                    "text": {"@type": "formattedText", "entities": [], "text": "Ready"},
                },
                "date": 1793265600,
                "edit_date": 0,
                "forward_info": None,
                "id": 7003,
                "interaction_info": None,
                "media_album_id": 0,
                "reply_markup": None,
                "reply_to": None,
                "sender_id": {"@type": "messageSenderUser", "user_id": 501},
                "self_destruct_type": None,
                "topic_id": None,
            },
        }
    )
    client = ScriptedTDLib(
        _exact(
            {
                "@type": "chat",
                "chat_lists": [{"@type": "chatListMain"}],
                "has_protected_content": False,
                "id": -100103,
                "title": "Atlas Partnerships",
                "type": {
                    "@type": "chatTypeSupergroup",
                    "is_channel": False,
                    "supergroup_id": 103,
                },
            }
        ),
        _exact(_user()),
        updates=[unselected, deleted, selected, None],
    )
    configuration = _configuration()
    adapter = TelegramTDLibProcessAdapterV1(client, configuration)
    acquisition = TelegramAcquisitionClientV1(
        configuration,
        adapter,
        current_configuration=lambda: configuration,
    )

    page = acquisition.fetch_update_batch()
    bundle = telegram_raw_page_bundle_v1(configuration, page)
    dossier = normalize_telegram_raw_page_v1(bundle, configuration)
    lifecycle = normalize_telegram_lifecycle_updates_v1(
        bundle, configuration, collection_version=44
    )
    provider = json.loads(
        base64.b64decode(
            TelegramRawPageResponseV1.model_validate_json(page.raw_response).provider_payload_base64
        )
    )

    assert page.item_count == 2
    assert page.chat_ids == (-100103,)
    assert [message.message_id for message in dossier.messages] == [7003]
    assert [(item.resource_id, item.lifecycle_state) for item in lifecycle] == [(7001, "deleted")]
    assert all(
        b"100999" not in base64.b64decode(item["raw_base64"])
        for item in provider["native_responses"]
    )


@pytest.mark.parametrize("kind", ["updateMessageContent", "updateMessageEdited"])
def test_native_edit_rehydrates_and_custodies_exact_current_message(kind: str) -> None:
    update = _exact({"@type": kind, "chat_id": -100103, "message_id": 7002})
    current = _exact(
        {
            "@type": "message",
            "chat_id": -100103,
            "id": 7002,
            "date": 1793265600,
            "edit_date": 1793265660,
            "content": {
                "@type": "messageText",
                "text": {"@type": "formattedText", "entities": [], "text": "Revised launch"},
            },
            "sender_id": {"@type": "messageSenderUser", "user_id": 501},
        }
    )
    client = ScriptedTDLib(
        _exact(
            {
                "@type": "chat",
                "id": -100103,
                "title": "Atlas Partnerships",
                "type": {
                    "@type": "chatTypeSupergroup",
                    "is_channel": False,
                    "supergroup_id": 103,
                },
            }
        ),
        current,
        _exact(_user()),
        updates=[update, None],
    )
    configuration = _configuration()
    acquisition = TelegramAcquisitionClientV1(
        configuration,
        TelegramTDLibProcessAdapterV1(client, configuration),
        current_configuration=lambda: configuration,
    )
    page = acquisition.fetch_update_batch()
    bundle = telegram_raw_page_bundle_v1(configuration, page)
    dossier = normalize_telegram_raw_page_v1(bundle, configuration)
    provider = json.loads(
        base64.b64decode(
            TelegramRawPageResponseV1.model_validate_json(page.raw_response).provider_payload_base64
        )
    )
    exact_by_operation = {
        item["operation"]: base64.b64decode(item["raw_base64"], validate=True)
        for item in provider["native_responses"]
    }
    assert exact_by_operation[kind] == update.raw
    assert exact_by_operation["getMessage"] == current.raw
    assert dossier.messages[0].message_id == 7002
    assert dossier.messages[0].text == "Revised launch"
    assert dossier.messages[0].edited_at is not None
    assert {"@type": "getMessage", "chat_id": -100103, "message_id": 7002} in client.requests


def test_native_edit_coalesces_paired_tdlib_updates_into_one_semantic_snapshot() -> None:
    content_update = _exact(
        {"@type": "updateMessageContent", "chat_id": -100103, "message_id": 7002}
    )
    edited_update = _exact(
        {"@type": "updateMessageEdited", "chat_id": -100103, "message_id": 7002}
    )
    current = _exact(
        {
            "@type": "message",
            "chat_id": -100103,
            "id": 7002,
            "date": 1793265600,
            "edit_date": 1793265660,
            "content": {
                "@type": "messageText",
                "text": {"@type": "formattedText", "entities": [], "text": "Revised launch"},
            },
            "sender_id": {"@type": "messageSenderUser", "user_id": 501},
        }
    )
    client = ScriptedTDLib(
        _exact(
            {
                "@type": "chat",
                "id": -100103,
                "title": "Atlas Partnerships",
                "type": {
                    "@type": "chatTypeSupergroup",
                    "is_channel": False,
                    "supergroup_id": 103,
                },
            }
        ),
        current,
        _exact(_user()),
        current,
        updates=[content_update, edited_update, None],
    )
    configuration = _configuration()
    acquisition = TelegramAcquisitionClientV1(
        configuration,
        TelegramTDLibProcessAdapterV1(client, configuration),
        current_configuration=lambda: configuration,
    )

    page = acquisition.fetch_update_batch()
    bundle = telegram_raw_page_bundle_v1(configuration, page)
    dossier = normalize_telegram_raw_page_v1(bundle, configuration)
    provider = json.loads(
        base64.b64decode(
            TelegramRawPageResponseV1.model_validate_json(page.raw_response).provider_payload_base64
        )
    )

    assert page.item_count == 1
    assert [(message.message_id, message.text) for message in dossier.messages] == [
        (7002, "Revised launch")
    ]
    assert [item["operation"] for item in provider["native_responses"]].count(
        "updateMessageContent"
    ) == 1
    assert [item["operation"] for item in provider["native_responses"]].count(
        "updateMessageEdited"
    ) == 1


def test_tdlib_adapter_preserves_rich_message_semantics() -> None:
    chat = _exact(
        {
            "@type": "chat",
            "chat_lists": [{"@type": "chatListMain"}],
            "has_protected_content": False,
            "id": -100103,
            "title": "Atlas Partnerships",
            "type": {
                "@type": "chatTypeSupergroup",
                "is_channel": False,
                "supergroup_id": 103,
            },
        }
    )
    history = _exact(
        {
            "@type": "messages",
            "messages": [
                {
                    "@type": "message",
                    "auto_delete_in": 0,
                    "chat_id": -100103,
                    "content": {
                        "@type": "messagePoll",
                        "poll": {
                            "id": "9223372036854775000",
                            "is_anonymous": False,
                            "is_closed": False,
                            "options": [
                                {
                                    "id": "approve",
                                    "is_chosen": True,
                                    "text": {
                                        "@type": "formattedText",
                                        "entities": [],
                                        "text": "Approve",
                                    },
                                    "voter_count": 1,
                                }
                            ],
                            "question": {
                                "@type": "formattedText",
                                "entities": [],
                                "text": "Launch?",
                            },
                            "total_voter_count": 1,
                        },
                    },
                    "date": 1793265680,
                    "edit_date": 0,
                    "forward_info": None,
                    "id": 7003,
                    "interaction_info": None,
                    "media_album_id": "0",
                    "reply_markup": None,
                    "reply_to": None,
                    "sender_id": {"@type": "messageSenderUser", "user_id": 501},
                    "self_destruct_type": None,
                    "topic_id": None,
                },
                {
                    "@type": "message",
                    "auto_delete_in": 3600.0,
                    "chat_id": -100103,
                    "content": {
                        "@type": "messageDocument",
                        "caption": {
                            "@type": "formattedText",
                            "entities": [
                                {
                                    "@type": "textEntity",
                                    "length": 6,
                                    "offset": 0,
                                    "type": {"@type": "textEntityTypeBold"},
                                }
                            ],
                            "text": "Launch runbook",
                        },
                        "document": {
                            "@type": "document",
                            "document": {
                                "@type": "file",
                                "id": 77,
                                "remote": {"@type": "remoteFile", "id": "remote-file-77"},
                                "size": 4096,
                            },
                            "file_name": "release.pdf",
                            "mime_type": "application/pdf",
                        },
                    },
                    "date": 1793265600,
                    "edit_date": 1793265660,
                    "forward_info": {
                        "@type": "messageForwardInfo",
                        "date": 1793179200,
                        "origin": {
                            "@type": "messageOriginChannel",
                            "author_signature": "Release Desk",
                            "chat_id": -100999,
                            "message_id": 42,
                        },
                    },
                    "id": 7002,
                    "interaction_info": {
                        "@type": "messageInteractionInfo",
                        "reactions": {
                            "@type": "messageReactions",
                            "reactions": [
                                {
                                    "@type": "messageReaction",
                                    "recent_sender_ids": [
                                        {"@type": "messageSenderUser", "user_id": 501}
                                    ],
                                    "total_count": 3,
                                    "type": {"@type": "reactionTypeEmoji", "emoji": "👍"},
                                }
                            ],
                        },
                    },
                    # TDLib's JSON interface serializes int64 identifiers as decimal strings.
                    "media_album_id": "44",
                    "reply_markup": {"@type": "replyMarkupInlineKeyboard"},
                    "reply_to": {
                        "@type": "messageReplyToMessage",
                        "message_id": 7001,
                        "quote": {
                            "@type": "textQuote",
                            "text": {
                                "@type": "formattedText",
                                "entities": [],
                                "text": "Previous checkpoint",
                            },
                        },
                    },
                    "sender_id": {"@type": "messageSenderUser", "user_id": 501},
                    "self_destruct_type": None,
                    "topic_id": {"@type": "messageTopicForum", "forum_topic_id": 6900},
                },
                {
                    "@type": "message",
                    "auto_delete_in": 0,
                    "chat_id": -100103,
                    "content": {"@type": "messageUnsupportedProviderContent"},
                    "date": 1793265700,
                    "edit_date": 0,
                    "forward_info": None,
                    "id": 7004,
                    "interaction_info": None,
                    "media_album_id": 0,
                    "reply_markup": None,
                    "reply_to": None,
                    "sender_id": {"@type": "messageSenderUser", "user_id": 501},
                    "self_destruct_type": None,
                    "topic_id": None,
                },
            ],
            "total_count": 3,
        }
    )
    client = ScriptedTDLib(chat, history, _exact(_user()))
    configuration = _configuration()
    adapter = TelegramTDLibProcessAdapterV1(client, configuration)
    acquisition = TelegramAcquisitionClientV1(
        configuration,
        adapter,
        current_configuration=lambda: configuration,
    )

    page = acquisition.fetch_history_page(-100103)
    dossier = normalize_telegram_raw_page_v1(
        telegram_raw_page_bundle_v1(configuration, page), configuration
    )
    message = dossier.messages[0]

    assert message.text == "Launch runbook"
    assert message.entities[0].kind == "bold"
    assert message.media[0].provider_file_id == "remote-file-77"
    assert message.reply is not None and message.reply.target_message_id == 7001
    assert message.forward is not None and message.forward.source_message_id == 42
    assert message.reactions[0].total_count == 3
    assert message.topic_root_message_id == 6900
    assert message.album_id == "44"
    assert message.ttl_seconds == 3600
    assert message.reply_markup_present is True
    assert dossier.messages[1].poll is not None
    assert dossier.messages[1].poll.poll_id == "9223372036854775000"
    assert dossier.messages[2].service is not None
    assert dossier.messages[2].service.kind == "other"
    assert dossier.messages[2].service.title == "messageUnsupportedProviderContent"
