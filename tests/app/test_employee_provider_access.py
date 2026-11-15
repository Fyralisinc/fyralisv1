"""Finite provider HTTP proofs; no provider requests or employee-serving composition."""

import json
from dataclasses import replace
from urllib.parse import parse_qs, urlsplit

import pytest
from pydantic import SecretStr

from fyralis.app.employee_evidence_access import EmployeeEvidenceItemV1, EmployeeSourceBindingV1
from fyralis.app.employee_provider_access import EmployeeProviderAccessVerifierV1
from fyralis.connectors.http import SourceRuntimeCredentialV1
from fyralis.foundation import EvidenceId, PrincipalId, SourceInstanceId, TenantId
from tests.connectors.test_source_http import mock_source


def _json(value, status=200):
    return status, {}, json.dumps(value).encode()


def _context(source="jira", *, comment=False):
    binding = EmployeeSourceBindingV1(
        tenant_id=TenantId("tenant-employee"),
        principal_id=PrincipalId("employee-a"),
        source_instance_id=SourceInstanceId(f"{source}:employee"),
        source_type=source,
        connector_installation_id=f"{source}-installation",
        installation_generation=2,
        provider_tenant_id="cloud-a" if source == "jira" else "T-A",
        provider_user_id="account-a" if source == "jira" else "U-EMPLOYEE",
    )
    if source == "jira":
        source_key = "comment:30001" if comment else "10001"
        locator = "jira:issue:10001" + (":comment:30001" if comment else "")
        attributes = (("jira_issue_id", "10001"),) if comment else ()
    else:
        source_key = "C-ONE:1790869600.000001"
        locator = "slack://T-A/C-ONE/1790869600.000001"
        attributes = (
            ("slack_channel_id", "C-ONE"),
            ("slack_thread_timestamp", "1790869600.000001"),
        )
    item = EmployeeEvidenceItemV1(
        tenant_id=binding.tenant_id,
        evidence_id=EvidenceId("ev_" + "1" * 32),
        source_instance_id=binding.source_instance_id,
        source_type=source,
        source_item_key=source_key,
        source_locator=locator,
        revision_key="revision-a",
        stable_payload_digest="a" * 64,
        attributes=attributes,
        connector_installation_id=binding.connector_installation_id,
        installation_generation=binding.installation_generation,
        provider_tenant_id=binding.provider_tenant_id,
        primary_reference_namespace="jira.project.id" if source == "jira" else "slack.channel.id",
        primary_reference_value="20001" if source == "jira" else "C-ONE",
        evidence_kind="message" if source == "slack" or comment else "ticket",
    )
    return binding, item


def _jira(*, comment=False):
    responses = [
        _json({"accountId": "account-a", "active": True}),
        _json({"id": "10001", "fields": {"project": {"id": "20001"}}}),
    ]
    return [*responses, _json({"id": "30001"})] if comment else responses


def _slack():
    return [
        _json({"ok": True, "team_id": "T-A", "user_id": "U-EMPLOYEE"}),
        _json(
            {
                "ok": True,
                "user": {
                    "id": "U-EMPLOYEE",
                    "team_id": "T-A",
                    "deleted": False,
                    "is_bot": False,
                    "is_app_user": False,
                },
            }
        ),
        _json(
            {
                "ok": True,
                "channel": {
                    "id": "C-ONE",
                    "is_channel": True,
                    "is_private": False,
                    "is_im": False,
                    "is_mpim": False,
                },
            }
        ),
        _json({"ok": True, "messages": [{"type": "message", "ts": "1790869600.000001"}]}),
    ]


def _verifier(origin, source, resolutions):
    def resolve(binding):
        resolutions.append(binding)
        return SourceRuntimeCredentialV1(
            secret=SecretStr("employee-token-" + binding.provider_user_id)
        )

    return EmployeeProviderAccessVerifierV1(resolve, provider_free_base_urls={source: origin})


@pytest.mark.parametrize("comment", [False, True])
def test_jira_employee_exact_issue_and_comment_use_own_identity_and_project(comment):
    binding, item = _context(comment=comment)
    resolved = []
    with mock_source(_jira(comment=comment)) as (origin, requests):
        assert _verifier(origin, "jira", resolved).verify(binding, item)
    assert resolved == [binding]
    assert all(auth == "Bearer employee-token-account-a" for _, auth in requests)
    assert [urlsplit(path).path for path, _ in requests] == [
        "/ex/jira/cloud-a/rest/api/3/myself",
        "/ex/jira/cloud-a/rest/api/3/issue/10001",
        *(["/ex/jira/cloud-a/rest/api/3/issue/10001/comment/30001"] if comment else []),
    ]
    assert parse_qs(urlsplit(requests[1][0]).query) == {"fields": ["project"]}


@pytest.mark.parametrize("failure", ["issue_visibility", "comment_visibility", "token_revoked"])
def test_jira_current_visibility_and_revocation_have_no_positive_cache_and_regrant_completes(
    failure,
):
    comment = failure == "comment_visibility"
    binding, item = _context(comment=comment)
    if failure == "token_revoked":
        denied = [_json({"errorMessages": ["private provider detail"]}, 401)]
    elif comment:
        denied = [*_jira(), _json({}, 404)]
    else:
        denied = [_jira()[0], _json({}, 404)]
    resolutions = []
    with mock_source([*_jira(comment=comment), *denied, *_jira(comment=comment)]) as (
        origin,
        requests,
    ):
        verifier = _verifier(origin, "jira", resolutions)
        assert verifier.verify(binding, item)
        assert not verifier.verify(binding, item)
        assert verifier.verify(binding, item)
    assert resolutions == [binding] * 3
    assert len(requests) == 2 * len(_jira(comment=comment)) + len(denied)


@pytest.mark.parametrize(
    "response",
    [
        {"accountId": "wrong-account", "active": True},
        {"accountId": "account-a", "active": False},
        {"accountId": "account-a", "active": 1},
        {"accountId": "account-a"},
    ],
)
def test_jira_mismatched_or_inactive_identity_denies_before_object_read(response):
    binding, item = _context()
    with mock_source([_json(response)]) as (origin, requests):
        assert not _verifier(origin, "jira", []).verify(binding, item)
    assert len(requests) == 1


@pytest.mark.parametrize(
    "response",
    [
        {"id": "10002", "fields": {"project": {"id": "20001"}}},
        {"id": "10001", "fields": {"project": {"id": "another-project"}}},
        {"id": "10001", "fields": []},
    ],
)
def test_jira_exact_issue_project_must_match_metadata(response):
    binding, item = _context()
    with mock_source([_jira()[0], _json(response)]) as (origin, _requests):
        assert not _verifier(origin, "jira", []).verify(binding, item)


def test_slack_employee_public_message_uses_exact_timestamp_even_without_membership():
    binding, item = _context("slack")
    responses = _slack()
    channel = json.loads(responses[2][2])
    channel["channel"]["is_member"] = False
    responses[2] = _json(channel)
    resolutions = []
    with mock_source(responses) as (origin, requests):
        assert _verifier(origin, "slack", resolutions).verify(binding, item)
    assert len(requests) == 4 and resolutions == [binding]
    assert all(auth == "Bearer employee-token-U-EMPLOYEE" for _, auth in requests)
    assert parse_qs(urlsplit(requests[3][0]).query) == {
        "channel": ["C-ONE"],
        "oldest": ["1790869600.000001"],
        "latest": ["1790869600.000001"],
        "inclusive": ["true"],
        "limit": ["1"],
    }


@pytest.mark.parametrize(
    "failure", ["token_revoked", "deactivated", "private_without_access", "message_missing"]
)
def test_slack_actual_user_context_denial_then_regrant_uses_same_bounded_http_path(failure):
    binding, item = _context("slack")
    denied = _slack()
    if failure == "token_revoked":
        denied = [_json({"ok": False, "error": "token_revoked"})]
    elif failure == "deactivated":
        user = json.loads(denied[1][2])
        user["user"]["deleted"] = True
        denied = [denied[0], _json(user)]
    elif failure == "private_without_access":
        conversation = json.loads(denied[2][2])
        conversation["channel"]["is_private"] = True
        denied = [*denied[:2], _json(conversation)]
    else:
        denied[3] = _json({"ok": True, "messages": []})
    resolutions = []
    with mock_source([*_slack(), *denied, *_slack()]) as (origin, requests):
        verifier = _verifier(origin, "slack", resolutions)
        assert verifier.verify(binding, item)
        assert not verifier.verify(binding, item)
        assert verifier.verify(binding, item)
    assert len(requests) == 8 + len(denied)
    assert resolutions == [binding] * 3


@pytest.mark.parametrize(
    "failure",
    ["scope_missing", "bot", "app_user", "missing_deleted", "missing_bot", "missing_app_user"],
)
def test_slack_scope_bot_app_and_missing_account_flags_deny_before_history(failure):
    binding, item = _context("slack")
    responses = _slack()
    user = json.loads(responses[1][2])
    if failure == "scope_missing":
        user = {"ok": False, "error": "missing_scope", "needed": "users:read"}
    elif failure == "bot":
        user["user"]["is_bot"] = True
    elif failure == "app_user":
        user["user"]["is_app_user"] = True
    else:
        user["user"].pop(
            {
                "missing_deleted": "deleted",
                "missing_bot": "is_bot",
                "missing_app_user": "is_app_user",
            }[failure]
        )
    with mock_source([responses[0], _json(user)]) as (origin, requests):
        assert not _verifier(origin, "slack", []).verify(binding, item)
    assert len(requests) == 2


@pytest.mark.parametrize(
    "changes", [{"bot_id": "B-BOT"}, {"team_id": "T-OTHER"}, {"user_id": "U-OTHER"}, {"ok": "true"}]
)
def test_slack_authentication_must_be_exact_human_employee_context(changes):
    binding, item = _context("slack")
    identity = json.loads(_slack()[0][2])
    identity.update(changes)
    with mock_source([_json(identity)]) as (origin, requests):
        assert not _verifier(origin, "slack", []).verify(binding, item)
    assert len(requests) == 1


@pytest.mark.parametrize(
    "source,changes",
    [
        ("jira", {"evidence_kind": "document"}),
        ("jira", {"source_locator": "jira:issue:10001:comment:30001"}),
        ("slack", {"evidence_kind": "document"}),
        ("slack", {"source_item_key": "C-ONE:1790869600.000001:file:F1"}),
        (
            "slack",
            {
                "attributes": (
                    ("slack_channel_id", "C-ONE"),
                    ("slack_thread_timestamp", "1790869500.000001"),
                )
            },
        ),
        (
            "slack",
            {
                "attributes": (
                    ("slack_channel_id", "C-ONE"),
                    ("slack_thread_timestamp", "1790869600.000001"),
                    ("slack_conversation_kind", "im"),
                )
            },
        ),
    ],
)
def test_unsupported_objects_cannot_resolve_credentials_or_make_provider_requests(source, changes):
    binding, item = _context(source)
    resolutions = []
    with mock_source([]) as (origin, requests):
        assert not _verifier(origin, source, resolutions).verify(binding, replace(item, **changes))
    assert resolutions == [] and requests == []


@pytest.mark.parametrize("source", ["jira", "slack"])
@pytest.mark.parametrize(
    "changes",
    [
        {"provider_tenant_id": "another-realm"},
        {"installation_generation": 3},
        {"source_instance_id": SourceInstanceId("other:source")},
        {"connector_installation_id": "other-installation"},
        {"tenant_id": TenantId("other-tenant")},
    ],
)
def test_binding_metadata_identity_must_match_before_credential_lookup(source, changes):
    binding, item = _context(source)
    resolutions = []
    with mock_source([]) as (origin, requests):
        assert not _verifier(origin, source, resolutions).verify(replace(binding, **changes), item)
    assert resolutions == [] and requests == []


@pytest.mark.parametrize(
    "response",
    [
        (401, {}, b"{}"),
        (403, {}, b"{}"),
        (404, {}, b"{}"),
        (503, {}, b"{}"),
        (200, {}, b"[]"),
        (200, {}, b"not-json"),
        (302, {"Location": "https://unapproved.invalid/private"}, b""),
        (429, {}, b"{}"),
    ],
)
def test_transport_and_malformed_responses_fail_closed_without_redirect_or_retry(response):
    binding, item = _context()
    with mock_source([response]) as (origin, requests):
        assert not _verifier(origin, "jira", []).verify(binding, item)
    assert len(requests) == 1


@pytest.mark.parametrize(
    "origin",
    [
        "https://unapproved.invalid",
        "http://localhost:9000",
        "http://127.0.0.1:9000/path",
        "http://u:p@127.0.0.1:9000",
        "http://127.0.0.1:9000?x=1",
    ],
)
def test_provider_free_override_is_literal_loopback_only(origin):
    with pytest.raises(ValueError):
        EmployeeProviderAccessVerifierV1(
            lambda binding: None, provider_free_base_urls={"jira": origin}
        )


@pytest.mark.parametrize("field", ["deleted", "is_bot", "is_app_user"])
def test_slack_false_account_flags_are_booleans_not_false_like_values(field):
    binding, item = _context("slack")
    responses = _slack()
    user = json.loads(responses[1][2])
    user["user"][field] = 0
    with mock_source([responses[0], _json(user)]) as (origin, requests):
        assert not _verifier(origin, "slack", []).verify(binding, item)
    assert len(requests) == 2
