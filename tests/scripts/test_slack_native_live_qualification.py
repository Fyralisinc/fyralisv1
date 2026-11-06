from datetime import UTC, datetime

import pytest

from fyralis.connectors.http import SourceHttpLimitsV1
from fyralis.connectors.slack import (
    SlackDiscoveredConversationV1,
    SlackDiscoveryResultV1,
    SlackProviderFreeAcquisitionConfigV1,
)
from scripts.run_slack_native_live_qualification import authority_from_discovery


def _discovery() -> SlackDiscoveryResultV1:
    return SlackDiscoveryResultV1(
        workspace_id="T-SYNTHETIC",
        workspace_name="Synthetic",
        authorizing_user_id="U-CONSENTING",
        conversations=(
            SlackDiscoveredConversationV1(
                conversation_id="C-PUBLIC",
                display_name="#public",
                kind="public_channel",
                is_member=True,
            ),
            SlackDiscoveredConversationV1(
                conversation_id="C-NOT-JOINED",
                display_name="#not-joined",
                kind="public_channel",
                is_member=False,
            ),
            SlackDiscoveredConversationV1(
                conversation_id="G-PRIVATE",
                display_name="#private",
                kind="private_channel",
                is_member=True,
            ),
            SlackDiscoveredConversationV1(
                conversation_id="D-DIRECT",
                display_name="Direct message",
                kind="direct_message",
                is_member=True,
            ),
        ),
    )


def test_live_authority_auto_selects_every_accessible_conversation() -> None:
    authority = authority_from_discovery(
        _discovery(),
        tenant_id="tenant-live",
        history_start=datetime(1970, 1, 1, 0, 0, 1, tzinfo=UTC),
    )

    assert [item.channel_id for item in authority.public_channels] == ["C-PUBLIC"]
    assert [item.channel_id for item in authority.restricted_conversations] == [
        "D-DIRECT",
        "G-PRIVATE",
    ]
    assert authority.authorized_user_id == "U-CONSENTING"
    assert authority.restricted_conversations[0].access.required_compartments == frozenset(
        {"slack.conversation:D-DIRECT"}
    )


def test_governed_acquisition_accepts_only_loopback_or_official_slack_https() -> None:
    authority = authority_from_discovery(
        _discovery(),
        tenant_id="tenant-live",
        history_start=datetime(1970, 1, 1, 0, 0, 1, tzinfo=UTC),
    )

    live = SlackProviderFreeAcquisitionConfigV1(
        authority=authority,
        base_url="https://slack.com",
        http_limits=SourceHttpLimitsV1(),
    )
    assert live.base_url == "https://slack.com"

    for origin in ("https://example.com", "https://api.slack.com", "http://slack.com:80"):
        with pytest.raises(ValueError):
            SlackProviderFreeAcquisitionConfigV1(
                authority=authority,
                base_url=origin,
                http_limits=SourceHttpLimitsV1(),
            )


def test_live_authority_rejects_an_empty_accessible_inventory() -> None:
    empty = _discovery().model_copy(
        update={
            "conversations": tuple(
                item.model_copy(update={"is_member": False}) for item in _discovery().conversations
            )
        }
    )
    with pytest.raises(ValueError, match="no accessible conversations"):
        authority_from_discovery(
            empty,
            tenant_id="tenant-live",
            history_start=datetime(1970, 1, 1, 0, 0, 1, tzinfo=UTC),
        )
