"""Bounded native changelog custody; history has no canonical Evidence mapping."""

from typing import Literal

from pydantic import Field

from fyralis.connectors.runtime import TrialFileCustody
from fyralis.foundation import Contract

from .errors import JiraAcquisitionError
from .trial_capture import JiraCloudCaptureClientV1, _identifier, _json, _list, _object, _string


class JiraHistoryCustodySummaryV1(Contract):
    issue_count: int = Field(ge=0)
    page_count: int = Field(ge=0)
    history_count: int = Field(ge=0)
    disposition: Literal["raw_only_no_canonical_mapping"] = "raw_only_no_canonical_mapping"


def _history_page(raw: bytes, offset: int) -> tuple[list[object], str | None]:
    page = _json(raw, "changelog page")
    values = _list(page.get("values"), "changelog values")
    start, maximum, total = (page.get(key) for key in ("startAt", "maxResults", "total"))
    if not all(type(item) is int and item >= 0 for item in (start, maximum, total)):
        raise JiraAcquisitionError("Jira returned malformed changelog pagination")
    assert isinstance(start, int) and isinstance(maximum, int) and isinstance(total, int)
    after = start + len(values)
    if start != offset or maximum < 1 or len(values) > maximum or after > total:
        raise JiraAcquisitionError("Jira returned inconsistent changelog pagination")
    complete = after == total
    if type(page.get("isLast")) is not bool or page["isLast"] != complete:
        raise JiraAcquisitionError("Jira returned inconsistent changelog completion")
    if not complete and after <= offset:
        raise JiraAcquisitionError("Jira changelog pagination made no progress")
    for value in values:
        history = _object(value, "changelog")
        _identifier(history.get("id"), "changelog ID")
        _string(history.get("created"), "changelog timestamp")
        _list(history.get("items"), "changelog items")
    return values, None if complete else str(after)


def capture_jira_history_v1(
    client: JiraCloudCaptureClientV1,
    *,
    issues: TrialFileCustody,
    history: TrialFileCustody,
) -> JiraHistoryCustodySummaryV1:
    """Capture only issues in verified native custody under the same authority.

    Uses the client's existing request/response/retry and page/item budgets. A separate
    `jira_history` manifest makes these raw pages ineligible for the issue normalizer.
    Sealed replay verifies all bytes without credentials or provider access.
    """
    authority = client._authority()
    manifest = issues.verify_sealed()
    if manifest.source_type != "jira" or manifest.authority != authority:
        raise JiraAcquisitionError("Jira history issue authority does not match")
    if not client._configuration.enabled:
        raise JiraAcquisitionError("Jira connector is disabled")
    issue_ids: set[str] = set()
    for project_id in sorted(client._configuration.allowed_project_ids):
        resource = f"issues:{project_id}"
        if resource not in manifest.resource_ids:
            raise JiraAcquisitionError("Jira history Project is outside sealed custody")
        for _, raw in issues.iter_resource_pages("jira", resource):
            for value in _list(_json(raw, "issue page").get("issues"), "issues"):
                issue = _object(value, "issue")
                fields = _object(issue.get("fields"), "issue fields")
                if _object(fields.get("project"), "issue Project").get("id") != project_id:
                    raise JiraAcquisitionError("Jira history issue escaped Project authority")
                issue_ids.add(_identifier(issue.get("id"), "issue ID"))
    if not issue_ids or len(issue_ids) > client._limits.max_issues:
        raise JiraAcquisitionError("Jira history requires a bounded nonempty issue inventory")
    history.bind_authority(authority)
    resources = tuple(f"changelog:{item}" for item in sorted(issue_ids, key=int))
    sealed = history.is_sealed()
    if sealed:
        stored = history.verify_sealed()
        if stored.source_type != "jira_history" or set(stored.resource_ids) != set(resources):
            raise JiraAcquisitionError("Jira history inventory does not match")
    else:
        identity = client._get("/rest/api/3/myself")
        if identity.payload.get("accountId") != client._configuration.expected_account_id:
            raise JiraAcquisitionError("Jira account identity does not match configuration")
    page_count = 0
    histories: dict[tuple[str, str], object] = {}
    for resource in resources:
        issue_id = resource.split(":", 1)[1]
        checkpoint = history.checkpoint("jira_history", resource)
        # Replay committed pages first, including incomplete captures after a crash.
        for receipt, raw in history.iter_resource_pages("jira_history", resource):
            values, _ = _history_page(raw, int(receipt.cursor_before or "0"))
            _retain_histories(histories, issue_id, values, client._limits.max_comments)
            page_count += 1
        while not checkpoint.complete:
            if checkpoint.sequence >= client._limits.max_comment_pages_per_issue:
                raise JiraAcquisitionError("Jira changelog page bound exceeded")
            offset = int(checkpoint.cursor or "0")
            response = client._get(
                f"/rest/api/3/issue/{issue_id}/changelog",
                {"startAt": offset, "maxResults": client._limits.page_size},
            )
            values, after = _history_page(response.raw, offset)
            _retain_histories(histories, issue_id, values, client._limits.max_comments)
            history.commit_page(
                source_type="jira_history",
                resource_id=resource,
                cursor_before=checkpoint.cursor,
                cursor_after=after,
                complete=after is None,
                raw_response=response.raw,
            )
            page_count += 1
            checkpoint = history.checkpoint("jira_history", resource)
    history.seal("jira_history", resources)
    return JiraHistoryCustodySummaryV1(
        issue_count=len(issue_ids), page_count=page_count, history_count=len(histories)
    )


def _retain_histories(
    histories: dict[tuple[str, str], object], issue_id: str, values: list[object], maximum: int
) -> None:
    for value in values:
        entry = _object(value, "changelog")
        key = (issue_id, _identifier(entry.get("id"), "changelog ID"))
        if key in histories and histories[key] != value:
            raise JiraAcquisitionError("Jira repeated a changelog with different content")
        histories[key] = value
        if len(histories) > maximum:
            raise JiraAcquisitionError("Jira changelog item bound exceeded")
