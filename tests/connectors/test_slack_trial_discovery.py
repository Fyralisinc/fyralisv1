import json

import pytest
from pydantic import SecretStr

from fyralis.connectors.http import SourceHttpLimitsV1, SourceRuntimeCredentialV1
from fyralis.connectors.slack import (
    SlackAcquisitionError,
    SlackDiscoveryClientV1,
    SlackDiscoveryConfigV1,
)
from tests.connectors.test_source_http import mock_source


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


@pytest.mark.parametrize(
    "code", ["invalid_auth", "token_revoked", "token_expired", "account_inactive"]
)
def test_auth_test_credential_denial_is_typed_and_redacted(code):
    from fyralis.connectors.slack.discovery import SlackDiscoveryAuthenticationError

    body = json.dumps({"ok": False, "error": code, "detail": "private-provider-detail"}).encode()
    with mock_source([(200, {}, body)]) as (origin, requests):
        with pytest.raises(SlackDiscoveryAuthenticationError) as error:
            SlackDiscoveryClientV1(
                SlackDiscoveryConfigV1(base_url=origin, http_limits=SourceHttpLimitsV1()),
                SourceRuntimeCredentialV1(secret=SecretStr("secret-token")),
            ).discover()
        assert error.value.code == code
        assert "private-provider-detail" not in str(error.value)
        assert "secret-token" not in str(error.value)
        assert len(requests) == 1


@pytest.mark.parametrize(
    "body",
    [
        {"ok": False, "error": "service_unavailable"},
        {"ok": False, "error": "private-unknown-error"},
        {"ok": False, "error": ["invalid_auth"]},
        {"ok": "false", "error": "invalid_auth"},
    ],
)
def test_unknown_or_malformed_auth_denial_does_not_become_credential_failure(body):
    from fyralis.connectors.slack.discovery import SlackDiscoveryAuthenticationError

    with mock_source([(200, {}, json.dumps(body).encode())]) as (origin, _):
        with pytest.raises(SlackAcquisitionError) as error:
            SlackDiscoveryClientV1(
                SlackDiscoveryConfigV1(base_url=origin, http_limits=SourceHttpLimitsV1()),
                SourceRuntimeCredentialV1(secret=SecretStr("secret-token")),
            ).discover()
        assert not isinstance(error.value, SlackDiscoveryAuthenticationError)
        assert "private-unknown-error" not in str(error.value)


def test_auth_test_transport_failure_remains_retryable_not_credential_denial():
    from fyralis.connectors.slack.discovery import SlackDiscoveryAuthenticationError

    with mock_source([(503, {}, b'{"ok":false,"error":"invalid_auth"}')]) as (origin, requests):
        with pytest.raises(SlackAcquisitionError) as error:
            SlackDiscoveryClientV1(
                SlackDiscoveryConfigV1(
                    base_url=origin, http_limits=SourceHttpLimitsV1(max_attempts=1)
                ),
                SourceRuntimeCredentialV1(secret=SecretStr("secret-token")),
            ).discover()
        assert not isinstance(error.value, SlackDiscoveryAuthenticationError)
        assert len(requests) == 1
