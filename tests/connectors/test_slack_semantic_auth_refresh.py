"""Finite Slack credential correction through real HTTP without relaxing transport budgets."""

import json

import pytest
from pydantic import SecretStr

from fyralis.app.source_onboarding_slack_canary import capture_slack_onboarding_canary_v1
from fyralis.connectors.http import (
    SourceAuthenticationError,
    SourceHttpClient,
    SourceHttpError,
    SourceHttpLimitsV1,
    SourceMalformedResponse,
    SourceRuntimeCredentialV1,
)
from fyralis.connectors.runtime import TrialFileCustody
from fyralis.connectors.slack import (
    SlackDiscoveryClientV1,
    SlackDiscoveryConfigV1,
    SlackResourceClientV1,
    slack_acquisition_installation_v1,
    slack_initial_public_resources_v1,
    slack_restricted_resources_v1,
)
from fyralis.connectors.slack.http import get_with_slack_auth_refresh_v1
from tests.app.test_source_onboarding_slack_notion_native import _slack
from tests.connectors.test_slack_governed_acquisition import NOW, _config
from tests.connectors.test_slack_governed_restricted import _authority as restricted_authority
from tests.connectors.test_source_http import mock_source


def encoded(value):
    return json.dumps(value).encode()


def credential(value="prior"):
    return SourceRuntimeCredentialV1(secret=SecretStr(value))


@pytest.mark.parametrize("code", ["token_expired", "invalid_auth", "token_revoked"])
def test_finite_json_auth_error_refreshes_once_and_returns_only_success_bytes(code):
    success = b'{"ok":true,"value":"corrected"}'
    with mock_source([(200, {}, encoded({"ok": False, "error": code})), (200, {}, success)]) as (
        origin,
        requests,
    ):
        calls = []
        client = SourceHttpClient(
            base_url=origin,
            credential=credential(),
            limits=SourceHttpLimitsV1(max_attempts=1),
            request_budget=2,
            credential_refresh=lambda: calls.append(True) or credential("corrected"),
        )
        result = get_with_slack_auth_refresh_v1(client, "/api/auth.test")
    assert result.raw == success and calls == [True]
    assert [header for _, header in requests] == ["Bearer prior", "Bearer corrected"]


@pytest.mark.parametrize(("first", "second"), [(401, 200), (200, 401), (200, 200)])
def test_mixed_transport_and_semantic_denials_cannot_refresh_twice(first, second):
    with mock_source(
        [
            (first, {}, b'{"ok":false,"error":"token_expired"}'),
            (second, {}, b'{"ok":false,"error":"token_revoked"}'),
        ]
    ) as (origin, requests):
        calls = []
        client = SourceHttpClient(
            base_url=origin,
            credential=credential(),
            limits=SourceHttpLimitsV1(max_attempts=1),
            credential_refresh=lambda: calls.append(True) or credential("corrected"),
        )
        if second == 401:
            with pytest.raises(SourceAuthenticationError):
                get_with_slack_auth_refresh_v1(client, "/api/auth.test")
        else:
            assert get_with_slack_auth_refresh_v1(client, "/api/auth.test").payload["ok"] is False
    assert calls == [True] and len(requests) == 2


@pytest.mark.parametrize(
    "payload",
    [
        {"ok": False, "error": "account_inactive"},
        {"ok": False, "error": "missing_scope"},
        {"ok": False, "error": "unrecognized_failure"},
        {"ok": "false", "error": "token_expired"},
        {"ok": False, "error": ["token_expired"]},
    ],
)
def test_unknown_permission_inactive_or_malformed_fields_do_not_refresh(payload):
    with mock_source([(200, {}, encoded(payload))]) as (origin, requests):
        client = SourceHttpClient(
            base_url=origin,
            credential=credential(),
            limits=SourceHttpLimitsV1(max_attempts=1),
            credential_refresh=lambda: pytest.fail("must not refresh"),
        )
        assert get_with_slack_auth_refresh_v1(client, "/api/auth.test").payload == payload
    assert len(requests) == 1


def test_malformed_json_and_budget_rejection_never_create_a_hidden_retry():
    with mock_source([(200, {}, b"not-json")]) as (origin, requests):
        client = SourceHttpClient(
            base_url=origin,
            credential=credential(),
            limits=SourceHttpLimitsV1(max_attempts=1),
            credential_refresh=lambda: pytest.fail("must not refresh"),
        )
        with pytest.raises(SourceMalformedResponse):
            get_with_slack_auth_refresh_v1(client, "/api/auth.test")
    assert len(requests) == 1
    with mock_source([(200, {}, b'{"ok":false,"error":"token_expired"}')]) as (origin, requests):
        calls = []
        client = SourceHttpClient(
            base_url=origin,
            credential=credential(),
            limits=SourceHttpLimitsV1(max_attempts=1),
            request_budget=1,
            credential_refresh=lambda: calls.append(True) or credential("corrected"),
        )
        with pytest.raises(SourceHttpError, match="budget exhausted"):
            get_with_slack_auth_refresh_v1(client, "/api/auth.test")
    assert calls == [True] and len(requests) == 1


def test_stale_generation_refresh_guard_rejects_before_retry_http():
    with mock_source([(200, {}, b'{"ok":false,"error":"token_expired"}')]) as (origin, requests):

        def stale():
            raise PermissionError("predecessor generation retired")

        client = SourceHttpClient(
            base_url=origin,
            credential=credential(),
            limits=SourceHttpLimitsV1(),
            credential_refresh=stale,
        )
        with pytest.raises(PermissionError, match="predecessor"):
            get_with_slack_auth_refresh_v1(client, "/api/auth.test")
    assert len(requests) == 1


def test_discovery_retries_conversations_list_with_same_http_budget():
    responses = [
        (200, {}, b'{"ok":true,"team_id":"T-A","user_id":"U-A"}'),
        (200, {}, b'{"ok":false,"error":"token_expired"}'),
        (200, {}, b'{"ok":true,"channels":[],"response_metadata":{"next_cursor":""}}'),
    ]
    with mock_source(responses) as (origin, requests):
        result = SlackDiscoveryClientV1(
            SlackDiscoveryConfigV1(
                base_url=origin,
                http_limits=SourceHttpLimitsV1(max_attempts=1),
                max_inventory_pages=2,
            ),
            credential(),
            credential_refresh=lambda: credential("corrected"),
        ).discover()
    assert result.workspace_id == "T-A" and result.conversations == ()
    assert len(requests) == 3 and requests[-1][1] == "Bearer corrected"


def test_canary_legacy_client_custodies_only_corrected_history(tmp_path):
    success = (
        b'{"ok":true,"messages":[{"ts":"1704067300.0","user":"U-1",'
        b'"text":"Corrected work"}],"has_more":false}'
    )
    responses = [
        (200, {}, b'{"ok":true,"team_id":"T-SYNTHETIC","user_id":"U-1"}'),
        (200, {}, b'{"ok":true,"channel":{"id":"C-ALLOWED"}}'),
        (200, {}, b'{"ok":false,"error":"token_expired"}'),
        (200, {}, success),
    ]
    with mock_source(responses) as (origin, requests):
        config = _slack(origin)
        assert (
            capture_slack_onboarding_canary_v1(
                configuration=config,
                credential=credential(),
                root=tmp_path,
                current_configuration=lambda: config,
                item_limit=1,
                credential_refresh=lambda: credential("corrected"),
            )
            == 1
        )
    custody = TrialFileCustody(tmp_path)
    assert custody.verify_sealed().source_type == "slack"
    assert custody.read_resource_pages("slack", "history:C-ALLOWED")[0][1] == success
    assert len(requests) == 4 and requests[-1][1] == "Bearer corrected"


@pytest.mark.parametrize("endpoint", ["auth", "history", "replies", "restricted-info", "file-info"])
def test_governed_endpoint_retries_once_without_custodying_failed_auth_body(endpoint):
    good = b'{"ok":true,"messages":[],"has_more":false}'
    auth = encoded(
        {
            "ok": True,
            "team_id": "T-SYNTHETIC",
            "user_id": "U-CONSENTING" if endpoint == "restricted-info" else "U-OWNER",
        }
    )
    failure = b'{"ok":false,"error":"token_expired"}'
    if endpoint == "auth":
        responses = [(200, {}, failure), (200, {}, auth), (200, {}, good)]
    else:
        responses = [(200, {}, auth), (200, {}, failure)]
    if endpoint in {"history", "replies"}:
        responses.append((200, {}, good))
    elif endpoint == "restricted-info":
        responses.extend(
            [
                (
                    200,
                    {},
                    b'{"ok":true,"channel":{"id":"D-DIRECT","is_im":true,"is_private":true}}',
                ),
                (200, {}, good),
            ]
        )
    with mock_source(responses) as (origin, requests):
        config = _config(origin)
        if endpoint == "restricted-info":
            config = type(config)(**{**config.__dict__, "authority": restricted_authority()})
        authority = config.authority
        installation = slack_acquisition_installation_v1(
            authority, authority_digest="1" * 64, credential_reference="secret://test/slack"
        )
        if endpoint == "restricted-info":
            resource = slack_restricted_resources_v1(
                installation,
                authority=authority,
                range_start=authority.approved_history_start,
                range_end=NOW,
            )[0]
        else:
            resource = slack_initial_public_resources_v1(
                installation, authority=authority, as_of=NOW
            )[0]
        if endpoint == "replies":
            resource = resource.model_copy(
                update={"resource_id": "channel/C-ALLOWED/thread/1704067201.000000"}
            )
        elif endpoint == "file-info":
            resource = resource.model_copy(
                update={"resource_id": "file/C-ALLOWED/1704067201.000000/F-ONE"}
            )
            file = b"bounded-file-body"
            responses.extend(
                [
                    (
                        200,
                        {},
                        encoded(
                            {
                                "ok": True,
                                "file": {
                                    "id": "F-ONE",
                                    "size": len(file),
                                    "url_private_download": origin + "/file-body",
                                },
                            }
                        ),
                    ),
                    (200, {}, file),
                ]
            )
        client = SlackResourceClientV1(
            config,
            credential(),
            current_authority=lambda: authority,
            credential_refresh=lambda: credential("corrected"),
        )
        page = client.fetch(resource, cursor=None)
    assert page.raw_response == (file if endpoint == "file-info" else good)
    assert len(requests) == (3 if endpoint in {"auth", "history", "replies"} else 4)
    assert requests[-1][1] == "Bearer corrected"
