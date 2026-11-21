"""Every shared-HTTP Jira/Slack wrapper preserves outage type without broadening retry policy."""

import json
from dataclasses import replace

import pytest
from pydantic import SecretStr

from fyralis.app.source_transport_recovery import retryable_source_transport_failure
from fyralis.connectors.http import SourceHttpLimitsV1, SourceRuntimeCredentialV1
from fyralis.connectors.jira.discovery import JiraCloudDiscoveryClientV1
from fyralis.connectors.jira.errors import JiraAcquisitionError, JiraAcquisitionUnavailable
from fyralis.connectors.jira.governed import (
    JiraResourceClientV1,
    jira_acquisition_installation_v1,
    jira_project_resource_v1,
)
from fyralis.connectors.jira.trial_capture import JiraCloudCaptureClientV1
from fyralis.connectors.jira.types import JiraCloudDiscoveryConfigV1
from fyralis.connectors.runtime import TrialFileCustody
from fyralis.connectors.slack.client import (
    SlackAcquisitionError,
    SlackAcquisitionUnavailable,
    SlackClientV1,
)
from fyralis.connectors.slack.discovery import SlackDiscoveryClientV1
from fyralis.connectors.slack.governed import SlackResourceClientV1
from fyralis.connectors.slack.types import SlackDiscoveryConfigV1, SlackTrustedChannelV1
from fyralis.foundation import AccessLabel
from tests.connectors.test_jira_acquisition_runtime import (
    config as jira_config,
)
from tests.connectors.test_jira_acquisition_runtime import (
    credential as jira_credential,
)
from tests.connectors.test_jira_trial_capture_normalize import _config as jira_trial_config
from tests.connectors.test_slack_governed_acquisition import (
    _config as slack_config,
)
from tests.connectors.test_slack_governed_acquisition import (
    _credential as slack_credential,
)
from tests.connectors.test_slack_native_restoration import _resource
from tests.connectors.test_slack_trial_acquisition import config as slack_trial_config
from tests.connectors.test_source_http import mock_source

LIMITS = SourceHttpLimitsV1(max_attempts=1)
TOKEN = SourceRuntimeCredentialV1(secret=SecretStr("fixture-private-credential"))
AUTH = {"ok": True, "team_id": "T-SYNTHETIC", "user_id": "U-ADMIN"}


def response(value):
    return 200, {}, json.dumps(value).encode()


def governed_jira(origin):
    cfg = jira_config(origin)
    cfg = cfg.model_copy(update={"limits": cfg.limits.model_copy(update={"max_attempts": 1})})
    client = JiraResourceClientV1(cfg, jira_credential())
    resource = jira_project_resource_v1(
        jira_acquisition_installation_v1(cfg, authority_digest="a" * 64), project_id="10001"
    )
    return client, resource


def governed_slack(origin, *, restricted=False):
    cfg = replace(slack_config(origin), http_limits=LIMITS)
    if restricted:
        cfg = replace(
            cfg,
            authority=cfg.authority.model_copy(
                update={
                    "authorized_user_id": "U-ADMIN",
                    "restricted_conversations": (
                        SlackTrustedChannelV1(
                            channel_id="C-PRIVATE",
                            display_name="private",
                            conversation_kind="private_channel",
                            access=AccessLabel(
                                tenant_id=cfg.authority.tenant_id,
                                required_compartments=frozenset({"team:reviewed"}),
                            ),
                        ),
                    ),
                }
            ),
        )
    return SlackResourceClientV1(
        cfg, slack_credential(), current_authority=lambda: cfg.authority
    ), _resource(cfg)


@pytest.mark.parametrize(
    "producer",
    [
        "jira-governed",
        "jira-discovery",
        "jira-trial-get",
        "jira-trial-post",
        "slack-auth",
        "slack-history",
        "slack-replies",
        "slack-restricted",
        "slack-file-info",
        "slack-file-download",
        "slack-discovery",
        "slack-client-get",
        "slack-client-capture",
    ],
)
def test_every_sdk_wrapper_preserves_actual_bounded_http_outage(producer, tmp_path):
    queue = []
    with mock_source(queue) as (origin, requests):
        if producer in {"slack-history", "slack-replies", "slack-restricted"}:
            queue.append(response(AUTH))
        if producer == "slack-file-download":
            queue.append(
                response(
                    {
                        "ok": True,
                        "file": {
                            "id": "F123",
                            "size": 0,
                            "url_private_download": origin + "/download",
                        },
                    }
                )
            )
        queue.append((503, {}, b'{"private":"DO-NOT-RENDER-PROVIDER"}'))
        if producer == "jira-governed":
            client, resource = governed_jira(origin)

            def call():
                return client.fetch(resource, cursor=None)
        elif producer == "jira-discovery":
            client = JiraCloudDiscoveryClientV1(
                JiraCloudDiscoveryConfigV1(
                    base_url=origin,
                    site_url="https://synthetic.atlassian.net",
                    account_email="owner@example.invalid",
                    http_limits=LIMITS,
                ),
                TOKEN,
            )
            call = client.discover
        elif producer.startswith("jira-trial-"):
            client = JiraCloudCaptureClientV1(
                jira_trial_config(http_limits=LIMITS), TOKEN, provider_free_base_url=origin
            )
            call = (
                (lambda: client._get("/rest/api/3/myself"))
                if producer.endswith("get")
                else (lambda: client._post("/rest/api/3/search/jql", {}))
            )
        elif producer == "slack-discovery":
            client = SlackDiscoveryClientV1(
                SlackDiscoveryConfigV1(base_url=origin, http_limits=LIMITS), TOKEN
            )
            call = client.discover
        elif producer.startswith("slack-client-"):
            client = SlackClientV1(slack_trial_config(origin, http_limits=LIMITS), TOKEN)
            call = (
                (lambda: client._get("/api/auth.test"))
                if producer.endswith("get")
                else (lambda: client.capture(TrialFileCustody(tmp_path / "capture")))
            )
        else:
            client, resource = governed_slack(origin, restricted=producer == "slack-restricted")
            if producer == "slack-replies":
                resource = resource.model_copy(
                    update={"resource_id": "channel/C-ALLOWED/thread/1704067201.000000"}
                )
            elif producer == "slack-restricted":
                resource = resource.model_copy(update={"resource_id": "channel/C-PRIVATE/history"})
            call = (
                (lambda: client._fetch_file(resource, file_id="F123"))
                if producer.startswith("slack-file-")
                else (lambda: client.fetch(resource, cursor=None))
            )
        expected = (
            JiraAcquisitionUnavailable
            if producer.startswith("jira")
            else SlackAcquisitionUnavailable
        )
        with pytest.raises(expected) as failure:
            call()
        assert failure.value.retry_after_seconds == 1.0
        assert retryable_source_transport_failure(failure.value)
        assert "DO-NOT-RENDER" not in str(failure.value)
        assert "fixture-private-credential" not in str(failure.value)
        assert not queue and len(requests) in {1, 2}


@pytest.mark.parametrize("source", ["jira", "slack"])
@pytest.mark.parametrize(
    "failure", ["authentication", "malformed", "budget", "invalid-retry-after"]
)
def test_auth_malformed_budget_and_unbounded_delay_remain_terminal(source, failure):
    status, headers, body = {
        "authentication": (401, {}, b'{"private":"DO-NOT-RENDER"}'),
        "malformed": (200, {}, b"not-json"),
        "invalid-retry-after": (429, {"Retry-After": "999"}, b"private"),
        "budget": (200, {}, b"{}"),
    }[failure]
    with mock_source([] if failure == "budget" else [(status, headers, body)]) as (
        origin,
        requests,
    ):
        if source == "jira":
            client, resource = governed_jira(origin)
        else:
            client, resource = governed_slack(origin)
        if failure == "budget":
            client._http._request_budget = 1
            client._http._requests = 1
        base = JiraAcquisitionError if source == "jira" else SlackAcquisitionError
        unavailable = (
            JiraAcquisitionUnavailable if source == "jira" else SlackAcquisitionUnavailable
        )
        with pytest.raises(base) as caught:
            client.fetch(resource, cursor=None)
        assert not isinstance(caught.value, unavailable)
        assert not retryable_source_transport_failure(caught.value)
        assert "DO-NOT-RENDER" not in str(caught.value)
        assert len(requests) == (0 if failure == "budget" else 1)
        # A causal outage never grants retry authority to an outer terminal source error.
        caught.value.__cause__ = unavailable("nested outage")
        assert not retryable_source_transport_failure(caught.value)


@pytest.mark.parametrize("kind", [JiraAcquisitionUnavailable, SlackAcquisitionUnavailable])
@pytest.mark.parametrize("delay", [True, "1", -1, float("nan"), float("inf")])
def test_domain_delay_requires_finite_nonnegative_numeric_value(kind, delay):
    with pytest.raises(ValueError):
        kind("unavailable", retry_after_seconds=delay)
