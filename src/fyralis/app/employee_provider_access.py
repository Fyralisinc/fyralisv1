"""Unwired, employee-token provider checks for explicit Jira objects and Slack messages.

These checks establish current provider object visibility, not content freshness or an employee
login/grant issuer. The caller must supply a verified server-owned subject-to-credential resolver.
There is no service-ingestion token fallback, positive cache, provider write or discovery walk.
"""

from __future__ import annotations

import ipaddress
import re
from collections.abc import Callable, Mapping
from urllib.parse import urlsplit

from fyralis.app.employee_evidence_access import EmployeeEvidenceItemV1, EmployeeSourceBindingV1
from fyralis.connectors.http import (
    SourceHttpClient,
    SourceHttpError,
    SourceHttpLimitsV1,
    SourceRuntimeCredentialV1,
)

EmployeeCredentialResolver = Callable[[EmployeeSourceBindingV1], SourceRuntimeCredentialV1]
_ORIGINS = {"jira": "https://api.atlassian.com", "slack": "https://slack.com"}
_IDENTIFIER = re.compile(r"^[A-Za-z0-9_-]{1,256}$")
_NUMBER = re.compile(r"^[1-9][0-9]*$")
_TIMESTAMP = re.compile(r"^[0-9]{1,20}\.[0-9]{1,10}$")
_JIRA_LOCATOR = re.compile(r"^jira:issue:([1-9][0-9]*)(?::comment:([1-9][0-9]*))?$")
_LIMITS = SourceHttpLimitsV1(
    request_timeout_seconds=10,
    max_attempts=1,
    max_response_bytes=1_048_576,
    max_retry_after_seconds=0,
)


def _test_origin(value: str) -> str:
    parsed = urlsplit(value)
    try:
        loopback = ipaddress.ip_address(parsed.hostname or "").is_loopback
        port = parsed.port
    except ValueError as error:
        raise ValueError("provider-free origin must use a literal loopback address") from error
    if (
        parsed.scheme != "http"
        or not loopback
        or port is None
        or parsed.username is not None
        or parsed.password is not None
        or parsed.path not in {"", "/"}
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError("provider-free origin must be an HTTP loopback origin")
    return value.rstrip("/")


class EmployeeProviderAccessVerifierV1:
    """At most four bounded GETs per verification; every invocation resolves employee custody."""

    def __init__(
        self,
        resolve_credential: EmployeeCredentialResolver,
        *,
        provider_free_base_urls: Mapping[str, str] | None = None,
    ) -> None:
        self._resolve = resolve_credential
        self._origins = dict(_ORIGINS)
        for source, origin in (provider_free_base_urls or {}).items():
            if source not in _ORIGINS:
                raise ValueError("unsupported employee provider")
            self._origins[source] = _test_origin(origin)

    def verify(self, binding: EmployeeSourceBindingV1, item: EmployeeEvidenceItemV1) -> bool:
        if not (
            binding.source_type == item.source_type
            and binding.source_type in _ORIGINS
            and binding.tenant_id == item.tenant_id
            and binding.source_instance_id == item.source_instance_id
            and binding.connector_installation_id == item.connector_installation_id
            and type(binding.installation_generation) is int
            and type(item.installation_generation) is int
            and binding.installation_generation == item.installation_generation > 0
            and type(binding.provider_tenant_id) is str
            and type(item.provider_tenant_id) is str
            and binding.provider_tenant_id == item.provider_tenant_id
            and _IDENTIFIER.fullmatch(item.provider_tenant_id)
            and type(binding.provider_user_id) is str
            and binding.provider_user_id.strip()
        ):
            return False
        try:
            target = (
                self._jira_target(item) if item.source_type == "jira" else self._slack_target(item)
            )
        except (ValueError, TypeError, KeyError):
            return False
        if target is None:
            return False
        try:
            credential = self._resolve(binding)
        except Exception:
            return False
        if not isinstance(credential, SourceRuntimeCredentialV1):
            return False
        client = SourceHttpClient(
            base_url=self._origins[item.source_type],
            credential=credential,
            limits=_LIMITS,
            request_budget=4,
        )
        try:
            if item.source_type == "jira":
                return self._jira(client, binding, item, *target)
            return self._slack(client, binding, *target)
        except (SourceHttpError, ValueError, TypeError, KeyError):
            return False

    @staticmethod
    def _jira_target(item: EmployeeEvidenceItemV1) -> tuple[str, str] | None:
        if (
            item.primary_reference_namespace != "jira.project.id"
            or _NUMBER.fullmatch(item.primary_reference_value) is None
        ):
            return None
        match = _JIRA_LOCATOR.fullmatch(item.source_locator)
        if match is None:
            return None
        issue, comment = match[1], match[2]
        if not isinstance(issue, str):
            return None
        if comment is None:
            return (
                (issue, "")
                if item.evidence_kind == "ticket" and item.source_item_key == issue
                else None
            )
        attributes = dict(item.attributes)
        if (
            item.evidence_kind != "message"
            or item.source_item_key != f"comment:{comment}"
            or attributes.get("jira_issue_id") != issue
        ):
            return None
        return issue, comment

    @staticmethod
    def _slack_target(item: EmployeeEvidenceItemV1) -> tuple[str, str] | None:
        # This first core qualifies the currently offered public-channel top-level message path.
        # Files, replies and restricted conversations need their own named qualification gate.
        if (
            item.evidence_kind != "message"
            or item.primary_reference_namespace != "slack.channel.id"
        ):
            return None
        channel, separator, timestamp = item.source_item_key.partition(":")
        attributes = dict(item.attributes)
        # Public-channel producers deliberately omit the kind attribute. The reader must
        # first admit only typed public_channels; explicit unsupported kinds remain denied here.
        if (
            not separator
            or _IDENTIFIER.fullmatch(channel) is None
            or _TIMESTAMP.fullmatch(timestamp) is None
            or channel != item.primary_reference_value
            or item.source_locator != f"slack://{item.provider_tenant_id}/{channel}/{timestamp}"
            or attributes.get("slack_channel_id") != channel
            or attributes.get("slack_thread_timestamp") != timestamp
            or attributes.get("slack_conversation_kind", "public_channel") != "public_channel"
        ):
            return None
        return channel, timestamp

    @staticmethod
    def _jira(
        client: SourceHttpClient,
        binding: EmployeeSourceBindingV1,
        item: EmployeeEvidenceItemV1,
        issue_id: str,
        comment_id: str,
    ) -> bool:
        prefix = f"/ex/jira/{item.provider_tenant_id}/rest/api/3"
        identity = client.get(f"{prefix}/myself").payload
        if (
            identity.get("accountId") != binding.provider_user_id
            or identity.get("active") is not True
        ):
            return False
        issue = client.get(f"{prefix}/issue/{issue_id}", query={"fields": "project"}).payload
        fields = issue.get("fields")
        project = fields.get("project") if isinstance(fields, dict) else None
        if (
            issue.get("id") != issue_id
            or not isinstance(project, dict)
            or project.get("id") != item.primary_reference_value
        ):
            return False
        if comment_id:
            comment = client.get(f"{prefix}/issue/{issue_id}/comment/{comment_id}").payload
            return comment.get("id") == comment_id
        return True

    @staticmethod
    def _slack(
        client: SourceHttpClient, binding: EmployeeSourceBindingV1, channel_id: str, timestamp: str
    ) -> bool:
        identity = client.get("/api/auth.test").payload
        if (
            identity.get("ok") is not True
            or identity.get("team_id") != binding.provider_tenant_id
            or identity.get("user_id") != binding.provider_user_id
            or "bot_id" in identity
        ):
            return False
        result = client.get("/api/users.info", query={"user": binding.provider_user_id}).payload
        user = result.get("user")
        if (
            result.get("ok") is not True
            or not isinstance(user, dict)
            or user.get("id") != binding.provider_user_id
            or user.get("team_id") != binding.provider_tenant_id
            or user.get("deleted") is not False
            or user.get("is_bot") is not False
            or user.get("is_app_user") is not False
        ):
            return False
        result = client.get("/api/conversations.info", query={"channel": channel_id}).payload
        channel = result.get("channel")
        if (
            result.get("ok") is not True
            or not isinstance(channel, dict)
            or channel.get("id") != channel_id
            or channel.get("is_channel") is not True
            or channel.get("is_private") is not False
            or channel.get("is_im") is not False
            or channel.get("is_mpim") is not False
        ):
            return False
        result = client.get(
            "/api/conversations.history",
            query={
                "channel": channel_id,
                "oldest": timestamp,
                "latest": timestamp,
                "inclusive": "true",
                "limit": 1,
            },
        ).payload
        messages = result.get("messages")
        if result.get("ok") is not True or not isinstance(messages, list) or len(messages) != 1:
            return False
        message = messages[0]
        return bool(
            isinstance(message, dict)
            and message.get("type") == "message"
            and message.get("ts") == timestamp
            and message.get("thread_ts", timestamp) == timestamp
            and message.get("hidden", False) is False
            and message.get("subtype") not in {"message_deleted", "tombstone"}
        )


__all__ = ["EmployeeCredentialResolver", "EmployeeProviderAccessVerifierV1"]
