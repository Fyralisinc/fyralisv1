from __future__ import annotations

import base64
import hashlib
import json
from pathlib import Path

import pytest

from fyralis.connectors.http import EnvironmentSecretReferenceV1
from fyralis.connectors.telegram import (
    TelegramChatKindV1,
    TelegramInstallationConfigV1,
    TelegramNormalizationError,
    TelegramNormalizationLimitsV1,
    TelegramSelectedDialogV1,
    normalize_telegram_raw_page_v1,
    telegram_authority_digest_v1,
)

FIXTURE = (
    Path(__file__).parent / "fixtures" / "telegram" / "normalization_v1" / "rich_messages.json"
)


def _canonical(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def _configuration(
    *,
    generation: int = 7,
    account_user_id: int = 900000001,
    source_instance_id: str = "telegram:synthetic",
    connector_installation_id: str = "telegram-installation-synthetic",
    dialog_audiences=(),  # type: ignore[no-untyped-def]
    dialog_kind: TelegramChatKindV1 = TelegramChatKindV1.SUPERGROUP,
    direct_message_consent: bool = False,
) -> TelegramInstallationConfigV1:
    secret = EnvironmentSecretReferenceV1
    return TelegramInstallationConfigV1(
        tenant_id="tenant-synthetic",
        source_instance_id=source_instance_id,
        connector_installation_id=connector_installation_id,
        installation_generation=generation,
        enabled=True,
        api_id_reference=secret(variable_name="FYRALIS_TELEGRAM_API_ID"),
        api_hash_reference=secret(variable_name="FYRALIS_TELEGRAM_API_HASH"),
        session_encryption_key_reference=secret(variable_name="FYRALIS_TELEGRAM_SESSION_KEY"),
        expected_account_user_id=account_user_id,
        account_owner_principal_id="principal:telegram-operator",
        direct_message_consent=direct_message_consent,
        selected_dialogs=(TelegramSelectedDialogV1(chat_id=-100103, kind=dialog_kind),),
        dialog_audiences=dialog_audiences,
    )


def _provider() -> dict[str, object]:
    return json.loads(FIXTURE.read_bytes())


def _bundle(
    provider: dict[str, object] | None = None,
    *,
    configuration: TelegramInstallationConfigV1 | None = None,
    method: str = "history_page",
) -> bytes:
    configuration = configuration or _configuration()
    provider = provider if provider is not None else _provider()
    payload = _canonical(provider)
    process = {
        "account_user_id": configuration.expected_account_user_id,
        "chat_id": -100103 if method == "history_page" else None,
        "chat_ids": [] if method == "history_page" else [-100103],
        "complete": True,
        "item_count": len(provider["messages"]),
        "method": method,
        "next_cursor": None,
        "protocol_version": 1,
        "provider_payload_base64": base64.b64encode(payload).decode(),
        "provider_payload_sha256": hashlib.sha256(payload).hexdigest(),
        "request_cursor": None,
    }
    process_raw = _canonical(process)
    return _canonical(
        {
            "account_user_id": configuration.expected_account_user_id,
            "authority_digest": telegram_authority_digest_v1(configuration),
            "chat_id": -100103 if method == "history_page" else None,
            "complete": True,
            "custody_kind": "history" if method == "history_page" else "updates",
            "installation_generation": configuration.installation_generation,
            "next_cursor": None,
            "process_response_base64": base64.b64encode(process_raw).decode(),
            "process_response_sha256": hashlib.sha256(process_raw).hexdigest(),
            "request_cursor": None,
            "schema_version": "telegram-raw-page-v1",
        }
    )


def test_rich_messages_preserve_typed_semantics_and_split_revisions() -> None:
    dossier = normalize_telegram_raw_page_v1(_bundle(), _configuration())

    assert [item.message_id for item in dossier.messages] == [7001, 7002, 7003]
    message = dossier.messages[1]
    assert message.sender.display_name == "Zoë 🚀"
    assert message.sent_at == "2026-10-29T04:20:30.000000Z"
    assert message.edited_at == "2026-10-29T04:35:30.000000Z"
    assert message.text == "Café launch links runbook"
    assert message.entities[1].offset_utf16 == 18
    assert message.reply is not None and message.reply.target_message_id == 7001
    assert message.topic_root_message_id == 6900
    assert message.forward is not None and message.forward.source_id == -100999
    assert message.sender.provider_id == 501  # a forward never replaces current authorship
    assert message.media[0].provider_file_id == "file-77"
    assert message.reactions[0].total_count == 3
    assert message.reactions[0].actor_senders[0].provider_id == 501
    assert dossier.messages[0].poll is not None
    assert dossier.messages[2].service is not None
    assert dossier.messages[2].service.kind == "member_added"
    assert (
        len(
            {
                message.raw_revision_sha256,
                message.content_revision_sha256,
                message.relationship_revision_sha256,
                message.interaction_revision_sha256,
                message.semantic_revision_sha256,
            }
        )
        == 5
    )


def test_native_tdlib_response_custody_does_not_change_message_semantics() -> None:
    original = normalize_telegram_raw_page_v1(_bundle(), _configuration())
    provider = _provider()
    native = b'{"@client_id":17,"@extra":"fyralis:17:4","@type":"messages"}'
    provider.update(
        {
            "events": [],
            "native_responses": [
                {
                    "operation": "getChatHistory",
                    "raw_base64": base64.b64encode(native).decode(),
                    "raw_sha256": hashlib.sha256(native).hexdigest(),
                }
            ],
            "schema_version": "telegram-selected-native-page-v2",
        }
    )

    native_dossier = normalize_telegram_raw_page_v1(_bundle(provider), _configuration())

    assert [item.semantic_revision_sha256 for item in native_dossier.messages] == [
        item.semantic_revision_sha256 for item in original.messages
    ]
    assert native_dossier.provider_payload_sha256 != original.provider_payload_sha256

    native_responses = provider["native_responses"]
    assert isinstance(native_responses, list)
    native_responses[0]["raw_sha256"] = "0" * 64
    with pytest.raises(TelegramNormalizationError, match="native response digest"):
        normalize_telegram_raw_page_v1(_bundle(provider), _configuration())


def test_native_update_batch_coalesces_paired_tdlib_edit_snapshots_for_replay() -> None:
    provider = _provider()
    messages = provider["messages"]
    assert isinstance(messages, list)
    provider.update(
        {
            "events": [],
            "messages": [messages[0], messages[0]],
            "native_responses": [],
            "schema_version": "telegram-selected-native-page-v2",
        }
    )

    dossier = normalize_telegram_raw_page_v1(
        _bundle(provider, method="update_batch"), _configuration()
    )

    assert [(item.message_id, item.text) for item in dossier.messages] == [
        (7002, "Café launch links runbook")
    ]


def test_history_and_live_overlap_have_equal_semantics_despite_raw_volatility() -> None:
    first = normalize_telegram_raw_page_v1(_bundle(), _configuration())
    changed = _provider()
    changed["transport_sequence"] = "updates:synthetic:99"
    messages = changed["messages"]
    assert isinstance(messages, list)
    messages[0]["sent_at"] = "2026-10-29T10:05:30+05:45"
    messages[0]["edited_at"] = "2026-10-29T04:35:30Z"
    second = normalize_telegram_raw_page_v1(
        _bundle(changed, method="update_batch"), _configuration()
    )

    assert first.raw_bundle_sha256 != second.raw_bundle_sha256
    assert first.messages[1].raw_revision_sha256 != second.messages[1].raw_revision_sha256
    assert first.messages[1].semantic_revision_sha256 == second.messages[1].semantic_revision_sha256


def test_edits_relationships_and_reactions_change_only_their_revision_domain() -> None:
    baseline = normalize_telegram_raw_page_v1(_bundle(), _configuration()).messages[1]
    changed = _provider()
    messages = changed["messages"]
    assert isinstance(messages, list)
    target = messages[0]

    target["text"] = "Café launch links revised runbook"
    edited = normalize_telegram_raw_page_v1(_bundle(changed), _configuration()).messages[1]
    assert edited.content_revision_sha256 != baseline.content_revision_sha256
    assert edited.relationship_revision_sha256 == baseline.relationship_revision_sha256
    assert edited.interaction_revision_sha256 == baseline.interaction_revision_sha256

    target["text"] = "Café launch links runbook"
    target["reply"]["target_message_id"] = 6999
    related = normalize_telegram_raw_page_v1(_bundle(changed), _configuration()).messages[1]
    assert related.content_revision_sha256 == baseline.content_revision_sha256
    assert related.relationship_revision_sha256 != baseline.relationship_revision_sha256
    assert related.interaction_revision_sha256 == baseline.interaction_revision_sha256

    target["reply"]["target_message_id"] = 7001
    target["reactions"][0]["total_count"] = 4
    reacted = normalize_telegram_raw_page_v1(_bundle(changed), _configuration()).messages[1]
    assert reacted.content_revision_sha256 == baseline.content_revision_sha256
    assert reacted.relationship_revision_sha256 == baseline.relationship_revision_sha256
    assert reacted.interaction_revision_sha256 != baseline.interaction_revision_sha256


def test_normalization_rejects_untrusted_authority_unknown_fields_and_bounds() -> None:
    with pytest.raises(TelegramNormalizationError, match="authority"):
        normalize_telegram_raw_page_v1(_bundle(), _configuration(generation=8))

    changed = _provider()
    changed["unexpected"] = True
    with pytest.raises(TelegramNormalizationError, match="fields"):
        normalize_telegram_raw_page_v1(_bundle(changed), _configuration())

    with pytest.raises(TelegramNormalizationError, match="message bound"):
        normalize_telegram_raw_page_v1(
            _bundle(),
            _configuration(),
            limits=TelegramNormalizationLimitsV1(max_messages_per_page=2),
        )


def test_malformed_entity_offsets_and_duplicate_message_identity_fail_closed() -> None:
    changed = _provider()
    messages = changed["messages"]
    assert isinstance(messages, list)
    messages[0]["entities"][0]["length_utf16"] = 500
    with pytest.raises(TelegramNormalizationError, match="entity range"):
        normalize_telegram_raw_page_v1(_bundle(changed), _configuration())

    changed = _provider()
    messages = changed["messages"]
    assert isinstance(messages, list)
    messages.append(messages[0])
    with pytest.raises(TelegramNormalizationError, match="duplicate message"):
        normalize_telegram_raw_page_v1(_bundle(changed), _configuration())
