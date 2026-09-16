import json

import pytest
from pydantic import SecretStr

from fyralis.connectors.http import SourceHttpLimitsV1, SourceRuntimeCredentialV1
from fyralis.connectors.slack import (
    SlackAcquisitionError,
    SlackDiscoveryClientV1,
    SlackDiscoveryConfigV1,
)
from tests.support.connectors_source_http import mock_source


def test_slack_discovers_user_visible_public_private_and_dm_resources() -> None:
    auth = json.dumps(
        {"ok": True, "team_id": "T-ACME", "team": "Acme", "user_id": "U-OWNER"}
    ).encode()
    first = json.dumps(
        {
            "ok": True,
            "channels": [
                {"id": "C-PUBLIC", "name": "general", "is_private": False},
                {
                    "id": "C-PRIVATE",
                    "name": "leadership",
                    "is_private": True,
                    "is_member": True,
                },
                {"id": "D-DIRECT", "is_im": True, "is_private": True, "user": "U-OTHER"},
            ],
            "response_metadata": {"next_cursor": "next"},
        }
    ).encode()
    second = json.dumps(
        {
            "ok": True,
            "channels": [
                {"id": "G-GROUP", "is_mpim": True, "is_private": True},
            ],
            "response_metadata": {"next_cursor": ""},
        }
    ).encode()
    with mock_source([(200, {}, auth), (200, {}, first), (200, {}, second)]) as (
        base_url,
        requests,
    ):
        result = SlackDiscoveryClientV1(
            SlackDiscoveryConfigV1(
                base_url=base_url,
                include_private_channels=True,
                include_direct_messages=True,
                http_limits=SourceHttpLimitsV1(),
                max_inventory_pages=3,
                page_size=100,
            ),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic-user-token")),
        ).discover()

    assert result.workspace_id == "T-ACME"
    assert result.authorizing_user_id == "U-OWNER"
    assert [(item.conversation_id, item.kind) for item in result.conversations] == [
        ("C-PRIVATE", "private_channel"),
        ("C-PUBLIC", "public_channel"),
        ("D-DIRECT", "direct_message"),
        ("G-GROUP", "group_direct_message"),
    ]
    assert requests[1][0].startswith("/api/conversations.list?")
    assert "types=public_channel%2Cprivate_channel%2Cim%2Cmpim" in requests[1][0]
    assert "cursor=next" in requests[2][0]
    assert "synthetic-user-token" not in result.model_dump_json()


def test_slack_discovery_rejects_private_results_when_not_requested() -> None:
    auth = b'{"ok":true,"team_id":"T-ACME","user_id":"U-OWNER"}'
    inventory = json.dumps(
        {
            "ok": True,
            "channels": [{"id": "D-1", "is_im": True, "is_private": True}],
            "response_metadata": {"next_cursor": ""},
        }
    ).encode()
    with (
        mock_source([(200, {}, auth), (200, {}, inventory)]) as (base_url, _),
        pytest.raises(SlackAcquisitionError, match="outside requested conversation types"),
    ):
        SlackDiscoveryClientV1(
            SlackDiscoveryConfigV1(
                base_url=base_url,
                include_private_channels=False,
                include_direct_messages=False,
                http_limits=SourceHttpLimitsV1(),
            ),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
        ).discover()


def test_slack_discovery_requires_a_user_token_for_private_conversation_trial() -> None:
    bot_auth = json.dumps(
        {
            "ok": True,
            "team_id": "T-ACME",
            "user_id": "U-BOT",
            "bot_id": "B-FYRALIS",
        }
    ).encode()
    with (
        mock_source([(200, {}, bot_auth)]) as (base_url, _),
        pytest.raises(SlackAcquisitionError, match="user OAuth token"),
    ):
        SlackDiscoveryClientV1(
            SlackDiscoveryConfigV1(
                base_url=base_url,
                include_private_channels=True,
                include_direct_messages=True,
                http_limits=SourceHttpLimitsV1(),
            ),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic-bot-token")),
        ).discover()
