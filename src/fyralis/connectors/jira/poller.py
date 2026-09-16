from datetime import UTC, datetime

from fyralis.connectors.jira.client import JiraClientV1
from fyralis.connectors.jira.errors import JiraAcquisitionError, JiraMalformedResponse
from fyralis.connectors.jira.state import InMemoryJiraAcquisitionState
from fyralis.connectors.jira.types import (
    JiraInstallationConfigV1,
    JiraLeaseV1,
    JiraSearchPageV1,
)


def poll_jira_pages_v1(
    client: JiraClientV1,
    *,
    configuration: JiraInstallationConfigV1,
    updated_since: datetime | None = None,
    state: InMemoryJiraAcquisitionState | None = None,
    lease: JiraLeaseV1 | None = None,
    now: datetime | None = None,
) -> tuple[JiraSearchPageV1, ...]:
    """Fetch a bounded cycle, or one lease-fenced resumable page when state is supplied."""
    if not configuration.enabled:
        raise JiraAcquisitionError("Jira connector is disabled")
    client.assert_configuration(configuration)
    effective_now = now or datetime.now(UTC)
    if updated_since is not None:
        configuration.validate_backfill_start(updated_since, now=effective_now)
    if (state is None) != (lease is None):
        raise JiraAcquisitionError("state and lease must be supplied together")

    if state is not None and lease is not None:
        checkpoint = state.assert_lease(configuration, lease=lease, now=effective_now)
        return (
            client.fetch_page(
                next_page_token=checkpoint.next_page_token,
                updated_since=updated_since,
            ),
        )

    pages: list[JiraSearchPageV1] = []
    seen_tokens: set[str] = set()
    next_page_token: str | None = None
    issue_count = 0
    for _ in range(configuration.limits.max_pages):
        page = client.fetch_page(
            next_page_token=next_page_token,
            updated_since=updated_since,
        )
        pages.append(page)
        issue_count += len(page.issues)
        if issue_count > configuration.limits.max_issues:
            raise JiraAcquisitionError("Jira issue bound exceeded")
        if page.is_last:
            return tuple(pages)
        assert page.next_page_token is not None
        if page.next_page_token in seen_tokens:
            raise JiraMalformedResponse("Jira returned a repeated pagination token")
        seen_tokens.add(page.next_page_token)
        next_page_token = page.next_page_token
    raise JiraAcquisitionError("Jira page bound exceeded")
