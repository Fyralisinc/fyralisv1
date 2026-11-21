"""One executable GitHub App permission and webhook policy."""

from __future__ import annotations

from types import MappingProxyType

from .types import GitHubCapabilityV1

GITHUB_NATIVE_WEBHOOK_EVENTS_V1 = (
    "issue_comment",
    "issues",
    "pull_request",
    "pull_request_review",
    "pull_request_review_comment",
    "push",
    "repository",
)

_PERMISSION_BY_CAPABILITY = MappingProxyType(
    {
        GitHubCapabilityV1.ACTIONS: "actions",
        GitHubCapabilityV1.CHECKS: "checks",
        GitHubCapabilityV1.CONTENTS: "contents",
        GitHubCapabilityV1.DEPLOYMENTS: "deployments",
        GitHubCapabilityV1.ISSUES: "issues",
        GitHubCapabilityV1.MEMBERS: "members",
        GitHubCapabilityV1.METADATA: "metadata",
        GitHubCapabilityV1.PULL_REQUESTS: "pull_requests",
        GitHubCapabilityV1.STATUSES: "statuses",
    }
)


def github_permissions_for_capabilities_v1(
    capabilities: tuple[GitHubCapabilityV1, ...],
) -> dict[str, str]:
    return {
        _PERMISSION_BY_CAPABILITY[capability]: "read"
        for capability in sorted(capabilities, key=lambda item: item.value)
    }


__all__ = [
    "GITHUB_NATIVE_WEBHOOK_EVENTS_V1",
    "github_permissions_for_capabilities_v1",
]
