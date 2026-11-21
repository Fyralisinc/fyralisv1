import base64
import hashlib
import json

import pytest
from pydantic import SecretStr, ValidationError

from fyralis.connectors import (
    EnvironmentSecretReferenceV1,
    JiraAuthModeV1,
    JiraCloudDiscoveryClientV1,
    JiraCloudDiscoveryConfigV1,
    JiraCloudTrialInstallationConfigV1,
    SourceHttpLimitsV1,
    SourceRuntimeCredentialV1,
)
from fyralis.connectors.jira import JiraAcquisitionError
from fyralis.connectors.jira.types import jira_cloud_http_route
from tests.connectors.test_source_http import mock_source


def test_jira_cloud_discovery_verifies_user_and_paginates_visible_projects() -> None:
    identity = json.dumps(
        {"accountId": "account-owner", "displayName": "Maya Example", "extra": "ignored"}
    ).encode()
    first = json.dumps(
        {
            "isLast": False,
            "maxResults": 2,
            "startAt": 0,
            "total": 3,
            "values": [
                {
                    "id": "10002",
                    "key": "OPS",
                    "name": "Operations",
                    "projectTypeKey": "service_desk",
                },
                {
                    "id": "10001",
                    "key": "SAFE",
                    "name": "Safety Platform",
                    "projectTypeKey": "software",
                },
            ],
        }
    ).encode()
    second = json.dumps(
        {
            "isLast": True,
            "maxResults": 2,
            "startAt": 2,
            "total": 3,
            "values": [
                {"id": "10003", "key": "PEOPLE", "name": "People", "projectTypeKey": "business"}
            ],
        }
    ).encode()
    token = "synthetic-jira-token"
    with mock_source([(200, {}, identity), (200, {}, first), (200, {}, second)]) as (
        base_url,
        requests,
    ):
        result = JiraCloudDiscoveryClientV1(
            JiraCloudDiscoveryConfigV1(
                base_url=base_url,
                site_url="https://synthetic.atlassian.net",
                account_email="owner@example.invalid",
                http_limits=SourceHttpLimitsV1(),
                max_project_pages=3,
                page_size=2,
            ),
            SourceRuntimeCredentialV1(secret=SecretStr(token)),
        ).discover()

    encoded = base64.b64encode(f"owner@example.invalid:{token}".encode()).decode()
    assert requests == [
        ("/rest/api/3/myself", f"Basic {encoded}"),
        ("/rest/api/3/project/search?startAt=0&maxResults=2", f"Basic {encoded}"),
        ("/rest/api/3/project/search?startAt=2&maxResults=2", f"Basic {encoded}"),
    ]
    assert result.account_id == "account-owner"
    assert result.account_display_name == "Maya Example"
    assert result.account_email_digest == hashlib.sha256(b"owner@example.invalid").hexdigest()
    assert result.site_url == "https://synthetic.atlassian.net"
    assert [item.project_id for item in result.projects] == ["10001", "10002", "10003"]
    assert token not in result.model_dump_json()
    assert "owner@example.invalid" not in result.model_dump_json()


def test_jira_oauth_gateway_is_split_into_strict_origin_and_cloud_path() -> None:
    assert jira_cloud_http_route(
        "https://api.atlassian.com/ex/jira/cloud-123",
        site_url="https://synthetic.atlassian.net",
        cloud_id="cloud-123",
    ) == ("https://api.atlassian.com", "/ex/jira/cloud-123")


def test_jira_oauth_discovery_refreshes_once_after_authentication_failure() -> None:
    identity = b'{"accountId":"account-owner","displayName":"Maya Example"}'
    projects = b'{"isLast":true,"maxResults":50,"startAt":0,"total":0,"values":[]}'
    refreshes: list[str] = []
    with mock_source([(401, {}, b""), (200, {}, identity), (200, {}, projects)]) as (
        base_url,
        requests,
    ):
        result = JiraCloudDiscoveryClientV1(
            JiraCloudDiscoveryConfigV1(
                base_url=base_url,
                site_url="https://synthetic.atlassian.net",
                cloud_id="cloud-123",
                auth_mode=JiraAuthModeV1.OAUTH_BEARER,
                http_limits=SourceHttpLimitsV1(),
                max_project_pages=2,
            ),
            SourceRuntimeCredentialV1(secret=SecretStr("prior-access")),
            credential_refresh=lambda: (
                refreshes.append("refresh")
                or SourceRuntimeCredentialV1(secret=SecretStr("successor-access"))
            ),
        ).discover()

    assert result.account_id == "account-owner"
    assert refreshes == ["refresh"]
    assert requests == [
        ("/rest/api/3/myself", "Bearer prior-access"),
        ("/rest/api/3/myself", "Bearer successor-access"),
        (
            "/rest/api/3/project/search?startAt=0&maxResults=50",
            "Bearer successor-access",
        ),
    ]


@pytest.mark.parametrize(
    "site_url",
    [
        "http://company.atlassian.net",
        "https://atlassian.net",
        "https://company.atlassian.net.evil.invalid",
        "https://user:secret@company.atlassian.net",
        "https://company.atlassian.net/jira",
        "https://company.atlassian.net?token=value",
        "https://company.atlassian.net:8443",
        "http://127.0.0.1:8080",
    ],
)
def test_live_jira_installation_rejects_non_cloud_or_ambiguous_site(site_url: str) -> None:
    with pytest.raises(ValidationError, match="Jira Cloud site URL"):
        JiraCloudTrialInstallationConfigV1(
            tenant_id="tenant-synthetic",
            source_instance_id="jira:synthetic",
            connector_installation_id="jira-installation-synthetic",
            installation_generation=1,
            site_url=site_url,
            account_email="owner@example.invalid",
            expected_account_id="account-owner",
            credential_reference=EnvironmentSecretReferenceV1(
                variable_name="FYRALIS_COMPANY_JIRA_API_TOKEN"
            ),
            allowed_project_ids=frozenset({"10001"}),
            http_limits=SourceHttpLimitsV1(),
        )


def test_jira_discovery_rejects_duplicate_projects_and_inconsistent_pagination() -> None:
    identity = b'{"accountId":"account-owner","displayName":"Owner"}'
    repeated = (
        b'{"isLast":true,"maxResults":2,"startAt":0,"total":2,"values":['
        b'{"id":"10001","key":"ONE","name":"One","projectTypeKey":"software"},'
        b'{"id":"10001","key":"TWO","name":"Two","projectTypeKey":"business"}]}'
    )
    with (
        mock_source([(200, {}, identity), (200, {}, repeated)]) as (base_url, _),
        pytest.raises(JiraAcquisitionError, match="repeated a Project"),
    ):
        JiraCloudDiscoveryClientV1(
            JiraCloudDiscoveryConfigV1(
                base_url=base_url,
                site_url="https://synthetic.atlassian.net",
                account_email="owner@example.invalid",
                http_limits=SourceHttpLimitsV1(),
            ),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
        ).discover()
