"""Official TDLib own-account access updates, without provider/session calls."""

import base64
import json

import pytest

from fyralis.connectors.telegram.client import TelegramAcquisitionClientV1
from fyralis.connectors.telegram.custody import telegram_raw_page_bundle_v1
from fyralis.connectors.telegram.lifecycle import normalize_telegram_lifecycle_updates_v1
from fyralis.connectors.telegram.tdlib_adapter import TelegramTDLibProcessAdapterV1
from fyralis.connectors.telegram.types import TelegramChatKindV1, TelegramRawPageResponseV1
from tests.connectors.test_telegram_normalization import _configuration
from tests.connectors.test_telegram_tdlib_adapter import ScriptedTDLib, _exact


def sdk_access_page(
    configuration, *, group_kind="supergroup", status="chatMemberStatusBanned", group_id=103
):
    # The selected chat ID is opaque: only getChat.type establishes its group identity.
    chat_id = configuration.selected_dialogs[0].chat_id
    field = "supergroup" if group_kind == "supergroup" else "basic_group"
    suffix = "Supergroup" if group_kind == "supergroup" else "BasicGroup"
    native = _exact(
        {
            "@type": "update" + suffix,
            field: {
                "@type": group_kind if field == "supergroup" else "basicGroup",
                "id": group_id,
                "status": {
                    "@type": status,
                    **({"banned_until_date": 0} if status == "chatMemberStatusBanned" else {}),
                },
            },
        }
    )
    client = ScriptedTDLib(
        _exact(
            {
                "@type": "chat",
                "id": chat_id,
                "title": "selected",
                "type": {
                    "@type": "chatType" + suffix,
                    field + "_id": 103,
                    "is_channel": configuration.selected_dialogs[0].kind
                    == TelegramChatKindV1.CHANNEL,
                },
            }
        ),
        updates=[native, None],
    )
    adapter = TelegramTDLibProcessAdapterV1(client, configuration)
    acquisition = TelegramAcquisitionClientV1(
        configuration, adapter, current_configuration=lambda: configuration
    )
    page = acquisition.fetch_update_batch()
    process = TelegramRawPageResponseV1.model_validate_json(page.raw_response)
    provider = json.loads(base64.b64decode(process.provider_payload_base64))
    return page, provider, native, client


@pytest.mark.parametrize(
    "kind,group_kind",
    [
        (TelegramChatKindV1.SUPERGROUP, "supergroup"),
        (TelegramChatKindV1.CHANNEL, "supergroup"),
        (TelegramChatKindV1.BASIC_GROUP, "basic_group"),
    ],
)
def test_selected_own_banned_status_reaches_exact_restrictive_control(kind, group_kind):
    config = _configuration(dialog_kind=kind)
    page, provider, native, client = sdk_access_page(config, group_kind=group_kind)
    mutations = normalize_telegram_lifecycle_updates_v1(
        telegram_raw_page_bundle_v1(config, page), config, collection_version=71
    )
    assert [
        (m.resource_kind.value, m.resource_id, m.dimension.value, m.lifecycle_state)
        for m in mutations
    ] == [("dialog", -100103, "access", "revoked")]
    assert native.raw in [base64.b64decode(r["raw_base64"]) for r in provider["native_responses"]]
    assert client.requests == [{"@type": "getChat", "chat_id": -100103}]


@pytest.mark.parametrize(
    "status", ["chatMemberStatusMember", "chatMemberStatusLeft", "chatMemberStatusRestricted"]
)
def test_positive_or_ambiguous_status_never_creates_access_grant(status):
    page, provider, _, client = sdk_access_page(_configuration(), status=status)
    assert page.item_count == 0
    assert provider["events"] == provider["native_responses"] == []
    assert client.requests == []


def test_unselected_group_native_bytes_never_enter_selected_custody():
    page, provider, _, _ = sdk_access_page(_configuration(), group_id=999)
    assert page.item_count == 0
    assert provider["events"] == provider["native_responses"] == []


def test_other_user_membership_is_not_own_account_authority():
    config = _configuration()
    client = ScriptedTDLib(
        updates=[
            _exact(
                {
                    "@type": "updateChatMember",
                    "chat_id": -100103,
                    "new_chat_member": {
                        "member_id": {"@type": "messageSenderUser", "user_id": 42},
                        "status": {"@type": "chatMemberStatusBanned", "banned_until_date": 0},
                    },
                }
            ),
            None,
        ]
    )
    acquisition = TelegramAcquisitionClientV1(
        config, TelegramTDLibProcessAdapterV1(client, config), current_configuration=lambda: config
    )
    assert acquisition.fetch_update_batch().item_count == 0
    assert client.requests == []


@pytest.mark.parametrize(
    "value",
    [
        {},
        {"@type": "chatMemberStatusBanned"},
        {"@type": "chatMemberStatusBanned", "banned_until_date": True},
    ],
)
def test_malformed_own_status_rejects_without_positive_event(value):
    from fyralis.connectors.telegram.access_updates import telegram_own_access_group_v1

    with pytest.raises(ValueError):
        telegram_own_access_group_v1(
            {
                "@type": "updateSupergroup",
                "supergroup": {"@type": "supergroup", "id": 103, "status": value},
            }
        )


def test_malformed_update_has_actionable_error_then_corrected_original_path_completes():
    from fyralis.connectors.telegram.tdlib_adapter import TelegramTDLibAdapterError

    config = _configuration()
    malformed = _exact(
        {
            "@type": "updateSupergroup",
            "supergroup": {"@type": "supergroup", "id": 103, "status": {}},
        }
    )
    corrected = _exact(
        {
            "@type": "updateSupergroup",
            "supergroup": {
                "@type": "supergroup",
                "id": 103,
                "status": {"@type": "chatMemberStatusBanned", "banned_until_date": 0},
            },
        }
    )
    client = ScriptedTDLib(
        _exact(
            {
                "@type": "chat",
                "id": -100103,
                "type": {"@type": "chatTypeSupergroup", "supergroup_id": 103},
            }
        ),
        updates=[malformed, corrected, None],
    )
    acquisition = TelegramAcquisitionClientV1(
        config, TelegramTDLibProcessAdapterV1(client, config), current_configuration=lambda: config
    )
    with pytest.raises(TelegramTDLibAdapterError, match="status is malformed"):
        acquisition.fetch_update_batch()
    page = acquisition.fetch_update_batch()
    mutations = normalize_telegram_lifecycle_updates_v1(
        telegram_raw_page_bundle_v1(config, page), config, collection_version=72
    )
    assert [m.lifecycle_state for m in mutations] == ["revoked"]
