import base64
import hashlib
import json
from collections.abc import Callable, Iterator, Mapping
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Literal

from pydantic import SecretStr

from fyralis.connectors.http import (
    SourceHttpClient,
    SourceHttpError,
    SourceHttpUnavailable,
    SourceJsonResponseV1,
    SourceMalformedResponse,
    SourceRuntimeCredentialV1,
)
from fyralis.connectors.runtime import (
    TrialCaptureAuthorityV1,
    TrialCustodyConflict,
    TrialFileCustody,
)

from .errors import JiraAcquisitionError, JiraAcquisitionUnavailable
from .types import (
    JiraAuthModeV1,
    JiraCloudCaptureLimitsV1,
    JiraCloudCaptureSummaryV1,
    JiraCloudTrialInstallationConfigV1,
    jira_cloud_http_route,
)


def jira_trial_configuration_digest_v1(
    configuration: JiraCloudTrialInstallationConfigV1,
    limits: JiraCloudCaptureLimitsV1,
) -> str:
    basis = {
        "auth_mode": configuration.auth_mode,
        "allowed_project_ids": sorted(configuration.allowed_project_ids),
        "expected_account_id": configuration.expected_account_id,
        "http_limits": configuration.http_limits.model_dump(mode="json"),
        "limits": limits.model_dump(mode="json"),
        "site_url": configuration.site_url,
    }
    return hashlib.sha256(
        json.dumps(basis, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def _json(raw: bytes, label: str) -> dict[str, object]:
    def reject_duplicates(pairs: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate field")
            result[key] = value
        return result

    try:
        value = json.loads(raw, object_pairs_hook=reject_duplicates)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as error:
        raise JiraAcquisitionError(f"captured Jira {label} is malformed") from error
    if type(value) is not dict:
        raise JiraAcquisitionError(f"captured Jira {label} is malformed")
    return value


def _list(value: object, label: str) -> list[object]:
    if type(value) is not list:
        raise JiraAcquisitionError(f"Jira returned malformed {label}")
    return value


def _object(value: object, label: str) -> dict[str, object]:
    if type(value) is not dict:
        raise JiraAcquisitionError(f"Jira returned malformed {label}")
    return value


def _string(value: object, label: str) -> str:
    if type(value) is not str or not value or len(value) > 100_000:
        raise JiraAcquisitionError(f"Jira returned malformed {label}")
    return value


def _identifier(value: object, label: str) -> str:
    parsed = _string(value, label)
    if not parsed.isascii() or not parsed.isdigit() or parsed.startswith("0"):
        raise JiraAcquisitionError(f"Jira returned malformed {label}")
    return parsed


class JiraCloudCaptureClientV1:
    """Bounded Jira Cloud issue/comment acquisition into sealed local custody."""

    def __init__(
        self,
        configuration: JiraCloudTrialInstallationConfigV1,
        credential: SourceRuntimeCredentialV1,
        *,
        limits: JiraCloudCaptureLimitsV1 | None = None,
        provider_free_base_url: str | None = None,
        sleep: Callable[[float], None] | None = None,
        credential_refresh: Callable[[], SourceRuntimeCredentialV1] | None = None,
    ) -> None:
        self._configuration = configuration
        self._limits = limits or JiraCloudCaptureLimitsV1()
        base_url = provider_free_base_url or (
            f"https://api.atlassian.com/ex/jira/{configuration.cloud_id}"
            if configuration.auth_mode is JiraAuthModeV1.OAUTH_BEARER
            else configuration.site_url
        )
        http_origin, self._path_prefix = jira_cloud_http_route(
            base_url,
            site_url=configuration.site_url,
            cloud_id=configuration.cloud_id,
        )
        kwargs: dict[str, Any] = {}
        if sleep is not None:
            kwargs["sleep"] = sleep
        runtime_credential = credential
        authorization_scheme: Literal["Bearer", "Basic"] = "Bearer"
        if configuration.auth_mode is JiraAuthModeV1.BASIC_API_TOKEN:
            if configuration.account_email is None:
                raise ValueError("Jira Basic compatibility mode requires an account email")
            token = base64.b64encode(
                f"{configuration.account_email}:{credential.secret.get_secret_value()}".encode()
            ).decode()
            runtime_credential = SourceRuntimeCredentialV1(secret=SecretStr(token))
            authorization_scheme = "Basic"
        self._http = SourceHttpClient(
            base_url=http_origin,
            credential=runtime_credential,
            limits=configuration.http_limits,
            authorization_scheme=authorization_scheme,
            request_budget=self._limits.max_requests,
            credential_refresh=credential_refresh,
            **kwargs,
        )

    def _get(self, path: str, query: Mapping[str, str | int] | None = None) -> SourceJsonResponseV1:
        try:
            return self._http.get(f"{self._path_prefix}{path}", query=query)
        except SourceHttpUnavailable as error:
            raise JiraAcquisitionUnavailable(
                "Jira provider is temporarily unavailable",
                retry_after_seconds=error.retry_after_seconds,
            ) from error
        except (SourceHttpError, SourceMalformedResponse) as error:
            raise JiraAcquisitionError(str(error)) from error

    def _post(self, path: str, payload: Mapping[str, object]) -> SourceJsonResponseV1:
        try:
            return self._http.post_json(f"{self._path_prefix}{path}", payload)
        except SourceHttpUnavailable as error:
            raise JiraAcquisitionUnavailable(
                "Jira provider is temporarily unavailable",
                retry_after_seconds=error.retry_after_seconds,
            ) from error
        except (SourceHttpError, SourceMalformedResponse) as error:
            raise JiraAcquisitionError(str(error)) from error

    def _authority(self) -> TrialCaptureAuthorityV1:
        return TrialCaptureAuthorityV1(
            tenant_id=self._configuration.tenant_id,
            source_instance_id=self._configuration.source_instance_id,
            connector_installation_id=self._configuration.connector_installation_id,
            installation_generation=self._configuration.installation_generation,
            configuration_digest=jira_trial_configuration_digest_v1(
                self._configuration, self._limits
            ),
        )

    def probe_disabled_selection(self, *, item_limit: int) -> int:
        """Verify authority and read one bounded issue page without custody or activation."""

        if self._configuration.enabled:
            raise JiraAcquisitionError("Jira onboarding probe requires a disabled installation")
        if type(item_limit) is not int or not 1 <= item_limit <= 100:
            raise ValueError("Jira onboarding probe item limit is invalid")
        identity = self._get("/rest/api/3/myself").payload
        account_id = _string(identity.get("accountId"), "account identity")
        if account_id != self._configuration.expected_account_id:
            raise JiraAcquisitionError("Jira provider principal does not match authority")
        project_id = min(self._configuration.allowed_project_ids, key=int)
        response = self._post(
            "/rest/api/3/search/jql",
            {
                "fields": ["id"],
                "jql": f"project = {project_id} ORDER BY id ASC",
                "maxResults": item_limit,
            },
        )
        issues = _list(response.payload.get("issues"), "issues")
        if len(issues) > item_limit or any(type(item) is not dict for item in issues):
            raise JiraAcquisitionError("Jira returned malformed bounded issue page")
        return len(issues)

    def _stored_issue_pages(
        self, custody: TrialFileCustody, resource_id: str
    ) -> Iterator[dict[str, object]]:
        for _, raw in custody.iter_resource_pages("jira", resource_id):
            yield _json(raw, "issue page")

    def _stored_summary(self, custody: TrialFileCustody) -> JiraCloudCaptureSummaryV1:
        manifest = custody.verify_sealed()
        issue_pages = comment_pages = 0
        issue_ids: set[str] = set()
        comment_ids: set[str] = set()
        for resource_id in manifest.resource_ids:
            pages = custody.read_resource_pages("jira", resource_id)
            if resource_id.startswith("issues:"):
                issue_pages += len(pages)
                for _, raw in pages:
                    for item in _list(_json(raw, "issue page").get("issues"), "issues"):
                        issue_ids.add(_identifier(_object(item, "issue").get("id"), "issue ID"))
            elif resource_id.startswith("comments:"):
                comment_pages += len(pages)
                for _, raw in pages:
                    for item in _list(_json(raw, "comment page").get("comments"), "comments"):
                        comment_ids.add(
                            _identifier(_object(item, "comment").get("id"), "comment ID")
                        )
        return JiraCloudCaptureSummaryV1(
            issue_pages=issue_pages,
            comment_pages=comment_pages,
            issue_count=len(issue_ids),
            comment_count=len(comment_ids),
        )

    def _capture_issues(self, custody: TrialFileCustody, project_id: str) -> None:
        resource_id = f"issues:{project_id}"
        checkpoint = custody.checkpoint("jira", resource_id)
        cursor = checkpoint.cursor
        seen = {cursor} if cursor else set()
        while not checkpoint.complete:
            if checkpoint.sequence >= self._limits.max_issue_pages_per_project:
                raise JiraAcquisitionError("Jira issue page bound exceeded")
            payload: dict[str, object] = {
                "fields": [
                    "assignee",
                    "comment",
                    "created",
                    "description",
                    "issuetype",
                    "labels",
                    "priority",
                    "project",
                    "reporter",
                    "status",
                    "summary",
                    "updated",
                ],
                "jql": f"project = {project_id} ORDER BY id ASC",
                "maxResults": self._limits.page_size,
            }
            if cursor is not None:
                payload["nextPageToken"] = cursor
            response = self._post("/rest/api/3/search/jql", payload)
            issues = _list(response.payload.get("issues"), "issues")
            if any(type(item) is not dict for item in issues):
                raise JiraAcquisitionError("Jira returned malformed issues")
            is_last = response.payload.get("isLast")
            next_cursor = response.payload.get("nextPageToken")
            if type(is_last) is not bool or (
                next_cursor is not None and type(next_cursor) is not str
            ):
                raise JiraAcquisitionError("Jira returned malformed issue pagination")
            parsed_cursor = None if is_last else _string(next_cursor, "issue cursor")
            if (is_last and next_cursor not in {None, ""}) or (
                not is_last and parsed_cursor in seen
            ):
                raise JiraAcquisitionError("Jira returned inconsistent issue pagination")
            custody.commit_page(
                source_type="jira",
                resource_id=resource_id,
                cursor_before=cursor,
                cursor_after=parsed_cursor,
                complete=is_last,
                raw_response=response.raw,
            )
            cursor = parsed_cursor
            if cursor is not None:
                seen.add(cursor)
            checkpoint = custody.checkpoint("jira", resource_id)

    def _capture_comments(self, custody: TrialFileCustody, issue_id: str) -> None:
        resource_id = f"comments:{issue_id}"
        checkpoint = custody.checkpoint("jira", resource_id)
        offset = int(checkpoint.cursor or "0")
        while not checkpoint.complete:
            if checkpoint.sequence >= self._limits.max_comment_pages_per_issue:
                raise JiraAcquisitionError("Jira comment page bound exceeded")
            response = self._get(
                f"/rest/api/3/issue/{issue_id}/comment",
                {"startAt": offset, "maxResults": self._limits.page_size},
            )
            comments = _list(response.payload.get("comments"), "comments")
            start = response.payload.get("startAt")
            maximum = response.payload.get("maxResults")
            total = response.payload.get("total")
            if any(type(item) is not dict for item in comments) or not all(
                isinstance(item, int) and not isinstance(item, bool) and item >= 0
                for item in (start, maximum, total)
            ):
                raise JiraAcquisitionError("Jira returned malformed comment pagination")
            assert isinstance(start, int)
            assert isinstance(maximum, int)
            assert isinstance(total, int)
            if start != offset or maximum < 1 or start + len(comments) > total:
                raise JiraAcquisitionError("Jira returned inconsistent comment pagination")
            next_offset = start + len(comments)
            complete = next_offset >= total
            if not complete and next_offset <= offset:
                raise JiraAcquisitionError("Jira comment pagination made no progress")
            cursor_after = None if complete else str(next_offset)
            custody.commit_page(
                source_type="jira",
                resource_id=resource_id,
                cursor_before=checkpoint.cursor,
                cursor_after=cursor_after,
                complete=complete,
                raw_response=response.raw,
            )
            offset = next_offset
            checkpoint = custody.checkpoint("jira", resource_id)

    def capture(self, custody: TrialFileCustody) -> JiraCloudCaptureSummaryV1:
        if not self._configuration.enabled:
            raise JiraAcquisitionError("Jira connector is disabled")
        try:
            custody.bind_authority(self._authority())
        except TrialCustodyConflict as error:
            raise JiraAcquisitionError("Jira capture authority does not match") from error

        identity = self._get("/rest/api/3/myself")
        if _string(identity.payload.get("accountId"), "account identity") != (
            self._configuration.expected_account_id
        ):
            raise JiraAcquisitionError("Jira account identity does not match configuration")
        if custody.is_sealed():
            try:
                return self._stored_summary(custody)
            except TrialCustodyConflict as error:
                raise JiraAcquisitionError("sealed Jira custody verification failed") from error

        if not custody.checkpoint("jira", "identity").complete:
            custody.commit_page(
                source_type="jira",
                resource_id="identity",
                cursor_before=None,
                cursor_after=None,
                complete=True,
                raw_response=identity.raw,
            )
        resources = ["identity"]
        issues_by_id: dict[str, dict[str, object]] = {}
        for project_id in sorted(self._configuration.allowed_project_ids):
            self._capture_issues(custody, project_id)
            resource_id = f"issues:{project_id}"
            resources.append(resource_id)
            for page in self._stored_issue_pages(custody, resource_id):
                for raw_issue in _list(page.get("issues"), "issues"):
                    if type(raw_issue) is not dict:
                        raise JiraAcquisitionError("Jira returned malformed issue")
                    issue_id = _identifier(raw_issue.get("id"), "issue ID")
                    fields = raw_issue.get("fields")
                    if type(fields) is not dict:
                        raise JiraAcquisitionError("Jira returned malformed issue fields")
                    project = fields.get("project")
                    if type(project) is not dict or project.get("id") != project_id:
                        raise JiraAcquisitionError("Jira issue escaped the Project allowlist")
                    previous = issues_by_id.get(issue_id)
                    if previous is not None and previous != raw_issue:
                        raise JiraAcquisitionError(
                            "Jira pagination repeated an issue with different content"
                        )
                    issues_by_id[issue_id] = raw_issue
        if len(issues_by_id) > self._limits.max_issues:
            raise JiraAcquisitionError("Jira issue bound exceeded")

        issues_with_comments: list[str] = []
        for issue_id, issue in sorted(issues_by_id.items(), key=lambda item: int(item[0])):
            fields = issue.get("fields")
            assert type(fields) is dict
            comment = fields.get("comment")
            if type(comment) is not dict or type(comment.get("total")) is not int:
                raise JiraAcquisitionError("Jira returned malformed comment summary")
            if comment["total"] > 0:
                issues_with_comments.append(issue_id)
        with ThreadPoolExecutor(max_workers=self._limits.acquisition_workers) as pool:
            tuple(
                pool.map(lambda item: self._capture_comments(custody, item), issues_with_comments)
            )
        comment_count = 0
        for issue_id in issues_with_comments:
            resource_id = f"comments:{issue_id}"
            resources.append(resource_id)
            for _, raw in custody.iter_resource_pages("jira", resource_id):
                comment_count += len(_list(_json(raw, "comment page").get("comments"), "comments"))
            if comment_count > self._limits.max_comments:
                raise JiraAcquisitionError("Jira comment bound exceeded")
        custody.seal("jira", tuple(resources))
        return self._stored_summary(custody)
