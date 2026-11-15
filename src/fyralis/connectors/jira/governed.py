from __future__ import annotations

import base64
import hashlib
import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any, Literal, Protocol

from pydantic import Field, SecretStr

from fyralis.connectors.http import (
    SourceAccessOrExistenceUnknown,
    SourceAuthenticationError,
    SourceHttpClient,
    SourceHttpError,
    SourceHttpLimitsV1,
    SourceMalformedResponse,
    SourceRuntimeCredentialV1,
)
from fyralis.connectors.runtime import (
    AcquisitionCaptureResultV1,
    AcquisitionInstallationV1,
    AcquisitionLaneV1,
    AcquisitionResourceV1,
    AcquisitionStateConflict,
    PostgresAcquisitionState,
    RawBroker,
    RawCaptureCommandV3,
    RawObjectStore,
    capture_raw_page_v3,
)
from fyralis.foundation import Contract

from .errors import (
    JiraAccessOrExistenceUnknown,
    JiraAcquisitionError,
    JiraAuthenticationError,
    JiraMalformedResponse,
)
from .types import JiraAuthModeV1, JiraInstallationConfigV1, JiraRuntimeCredentialV1

NonBlank = Annotated[str, Field(min_length=1, max_length=512, pattern=r"\S")]


class JiraRawCustody(RawObjectStore, Protocol):
    def read(self, key: str) -> bytes: ...


class JiraResourcePageV1(Contract):
    installation_generation: int = Field(ge=1)
    resource_kind: NonBlank
    resource_id: NonBlank
    request_cursor: str | None
    next_cursor: str | None
    complete: bool
    raw_response: bytes
    raw_digest: str = Field(pattern=r"^[a-f0-9]{64}$")


class JiraResourceClientV1:
    """Bounded Jira resource reader fenced to one reviewed configuration generation."""

    def __init__(
        self,
        configuration: JiraInstallationConfigV1,
        credential: JiraRuntimeCredentialV1,
        *,
        credential_refresh: Callable[[], SourceRuntimeCredentialV1] | None = None,
        current_configuration: Callable[[], JiraInstallationConfigV1] | None = None,
        live_updated_since: Mapping[str, datetime] | None = None,
    ) -> None:
        self._configuration = configuration
        self._current_configuration = current_configuration
        self._live_updated_since = (
            {project: _epoch_millis(value) for project, value in live_updated_since.items()}
            if live_updated_since is not None
            else None
        )
        if (
            self._live_updated_since is not None
            and set(self._live_updated_since) != configuration.allowed_project_ids
        ):
            raise ValueError("Jira live cutoff must cover exactly the selected Projects")
        runtime_credential = SourceRuntimeCredentialV1(secret=credential.secret)
        authorization_scheme: Literal["Bearer", "Basic"] = "Bearer"
        if configuration.auth_mode is JiraAuthModeV1.BASIC_API_TOKEN:
            if configuration.account_email is None:
                raise ValueError("Jira Basic compatibility authority is incomplete")
            token = base64.b64encode(
                f"{configuration.account_email}:{credential.secret.get_secret_value()}".encode()
            ).decode()
            runtime_credential = SourceRuntimeCredentialV1(secret=SecretStr(token))
            authorization_scheme = "Basic"
        limits = configuration.limits
        self._http = SourceHttpClient(
            base_url=configuration.base_url,
            credential=runtime_credential,
            limits=SourceHttpLimitsV1(
                request_timeout_seconds=limits.request_timeout_seconds,
                max_attempts=limits.max_attempts,
                max_retry_after_seconds=limits.max_retry_after_seconds,
                max_response_bytes=limits.max_response_bytes,
            ),
            authorization_scheme=authorization_scheme,
            credential_refresh=credential_refresh,
        )

    @property
    def max_pages(self) -> int:
        return self._configuration.limits.max_pages

    def fetch(
        self,
        resource: AcquisitionResourceV1,
        *,
        cursor: str | None,
    ) -> JiraResourcePageV1:
        if (
            self._current_configuration is not None
            and self._current_configuration() != self._configuration
        ):
            raise JiraAcquisitionError(
                "Jira activation generation changed during acquisition"
            )
        if not self._configuration.enabled:
            raise JiraAcquisitionError("Jira connector is disabled")
        expected = (
            self._configuration.tenant_id,
            self._configuration.source_instance_id,
            self._configuration.connector_installation_id,
            self._configuration.installation_generation,
        )
        actual = (
            resource.tenant_id,
            resource.source_instance_id,
            resource.connector_installation_id,
            resource.installation_generation,
        )
        if actual != expected:
            raise JiraAcquisitionError("Jira resource authority does not match configuration")
        try:
            if (
                resource.resource_id.startswith("project/")
                and "/issue/" not in resource.resource_id
            ):
                return self._fetch_issues(resource, cursor=cursor)
            if resource.resource_id.startswith("project/") and "/issue/" in resource.resource_id:
                return self._fetch_comments(resource, cursor=cursor)
            raise JiraAcquisitionError("unsupported Jira resource identity")
        except SourceAccessOrExistenceUnknown as error:
            raise JiraAccessOrExistenceUnknown(error.status_code) from error
        except SourceAuthenticationError as error:
            raise JiraAuthenticationError("Jira authentication failed") from error
        except SourceMalformedResponse as error:
            raise JiraMalformedResponse(str(error)) from error
        except SourceHttpError as error:
            raise JiraAcquisitionError(str(error)) from error

    def _fetch_issues(
        self, resource: AcquisitionResourceV1, *, cursor: str | None
    ) -> JiraResourcePageV1:
        project_id = _project_resource_id(resource.resource_id)
        if project_id not in self._configuration.allowed_project_ids:
            raise JiraAcquisitionError("Jira Project resource is outside the allowlist")
        query: dict[str, str | int] = {
            "jql": f'project = "{project_id}" ORDER BY updated ASC, id ASC',
            "maxResults": self._configuration.limits.page_size,
            "fields": (
                "assignee,comment,created,description,issuetype,labels,priority,project,"
                "reporter,status,summary,updated"
            ),
        }
        live_since: int | None = None
        live_maximum: int | None = None
        provider_cursor = cursor
        if resource.lane is AcquisitionLaneV1.BACKFILL:
            assert resource.range_start is not None and resource.range_end is not None
            query["jql"] = (
                f'project = "{project_id}" AND updated >= {_epoch_millis(resource.range_start)} '
                f"AND updated < {_epoch_millis(resource.range_end)} "
                "ORDER BY updated ASC, id ASC"
            )
        elif self._live_updated_since is not None:
            initial = self._live_updated_since[project_id]
            live_since, provider_cursor, live_maximum = _decode_live_cursor(cursor, initial)
            query["jql"] = (
                f'project = "{project_id}" AND updated >= {live_since} ORDER BY updated ASC, id ASC'
            )
        if provider_cursor is not None:
            query["nextPageToken"] = provider_cursor
        response = self._http.get(
            self._configuration.provider_path("/rest/api/3/search/jql"), query=query
        )
        issues = _list(response.payload.get("issues"), "issues")
        is_last = response.payload.get("isLast")
        next_cursor = response.payload.get("nextPageToken")
        if type(is_last) is not bool or (next_cursor is not None and type(next_cursor) is not str):
            raise JiraMalformedResponse("Jira returned malformed issue pagination")
        if bool(is_last) and next_cursor not in {None, ""}:
            raise JiraMalformedResponse("Jira returned inconsistent issue pagination")
        if not bool(is_last) and (not isinstance(next_cursor, str) or not next_cursor):
            raise JiraMalformedResponse("Jira returned inconsistent issue pagination")
        for value in issues:
            issue = _object(value, "issue")
            fields = _object(issue.get("fields"), "issue fields")
            project = _object(fields.get("project"), "issue Project")
            if project.get("id") != project_id:
                raise JiraMalformedResponse("Jira issue escaped the Project resource")
            comment = _object(fields.get("comment"), "comment summary")
            if type(comment.get("total")) is not int or int(comment["total"]) < 0:
                raise JiraMalformedResponse("Jira returned malformed comment summary")
            if live_since is not None:
                updated = _updated_millis(fields.get("updated"))
                if updated < live_since:
                    raise JiraMalformedResponse("Jira issue escaped the live updated cutoff")
                assert live_maximum is not None
                live_maximum = max(live_maximum, updated)
        successor = None if bool(is_last) else str(next_cursor)
        if live_since is not None:
            assert live_maximum is not None
            successor = _encode_live_cursor(
                live_maximum if bool(is_last) else live_since,
                None if bool(is_last) else str(next_cursor),
                live_maximum,
            )
        return _page(
            self._configuration.installation_generation,
            "jira_project_issues",
            resource.resource_id,
            cursor,
            successor,
            bool(is_last),
            response.raw,
        )

    def _fetch_comments(
        self, resource: AcquisitionResourceV1, *, cursor: str | None
    ) -> JiraResourcePageV1:
        project_id, issue_id = _comment_resource_ids(resource.resource_id)
        if project_id not in self._configuration.allowed_project_ids:
            raise JiraAcquisitionError("Jira comment resource is outside the allowlist")
        offset = int(cursor or "0")
        response = self._http.get(
            self._configuration.provider_path(
                f"/rest/api/3/issue/{issue_id}/comment"
            ),
            query={"startAt": offset, "maxResults": self._configuration.limits.page_size},
        )
        comments = _list(response.payload.get("comments"), "comments")
        start = response.payload.get("startAt")
        maximum = response.payload.get("maxResults")
        total = response.payload.get("total")
        if not all(type(value) is int and int(value) >= 0 for value in (start, maximum, total)):
            raise JiraMalformedResponse("Jira returned malformed comment pagination")
        assert isinstance(start, int) and isinstance(maximum, int) and isinstance(total, int)
        if start != offset or maximum < 1 or start + len(comments) > total:
            raise JiraMalformedResponse("Jira returned inconsistent comment pagination")
        next_offset = start + len(comments)
        complete = next_offset >= total
        if not complete and next_offset <= offset:
            raise JiraMalformedResponse("Jira comment pagination made no progress")
        return _page(
            self._configuration.installation_generation,
            "jira_issue_comments",
            resource.resource_id,
            cursor,
            None if complete else str(next_offset),
            complete,
            response.raw,
        )


@dataclass
class JiraGovernedAcquisitionWorker:
    state: PostgresAcquisitionState
    installation: AcquisitionInstallationV1
    client: JiraResourceClientV1
    objects: JiraRawCustody
    broker: RawBroker
    owner_id: str
    lease_ttl: timedelta = timedelta(minutes=5)
    live_poll_interval: timedelta = timedelta(minutes=5)
    after_stage: Callable[[str], None] | None = None

    def process_one(self, *, now: datetime) -> AcquisitionCaptureResultV1 | None:
        try:
            lease = self.state.acquire_next_lease(
                self.installation, owner_id=self.owner_id, now=now, ttl=self.lease_ttl
            )
        except AcquisitionStateConflict as error:
            if str(error) == "no acquisition resource is currently eligible":
                return None
            raise
        try:
            resource = self.state.resource_for_lease(self.installation, lease, now=now)
            cursor = self.state.cursor(self.installation, resource)
            if self.state.cycle_page_count(self.installation, resource) >= self.client.max_pages:
                raise JiraAcquisitionError("Jira resource page bound exceeded")
            capture_id = _capture_id(
                self.installation, resource, cursor.cursor_value, cursor.cursor_version
            )
            try:
                prior_attempt = self.state.capture_attempt(self.installation, capture_id)
                prior_command = self.state.capture_command(self.installation, capture_id)
            except AcquisitionStateConflict as error:
                if str(error) != "capture attempt is not prepared":
                    raise
                prior_attempt = None
                captured_at = now
            else:
                if not isinstance(prior_command, RawCaptureCommandV3):
                    raise JiraAcquisitionError(
                        "current Jira capture cannot resume a pre-V3 prepared attempt"
                    )
                captured_at = prior_command.captured_at
            resumed = self._resume_page(resource, capture_id)
            if resumed is None:
                page = self.client.fetch(resource, cursor=cursor.cursor_value)
                next_eligible = (
                    prior_attempt.next_eligible_at
                    if prior_attempt is not None
                    else (now if not page.complete else now + self.live_poll_interval)
                )
            else:
                page, next_eligible = resumed
            command = RawCaptureCommandV3(
                tenant_id=self.installation.tenant_id,
                source_instance_id=self.installation.source_instance_id,
                connector_installation_id=self.installation.connector_installation_id,
                installation_generation=self.installation.installation_generation,
                capture_id=capture_id,
                captured_at=captured_at,
                ingress_kind="jira_poll",
                resource_kind=page.resource_kind,
                resource_id=page.resource_id,
                stream_name="fyralis.v1.raw.jira",
            )
            attempt = self.state.prepare_capture(
                self.installation,
                lease,
                resource,
                command,
                page_digest=page.raw_digest,
                cursor_after=page.next_cursor,
                cycle_complete=page.complete,
                next_eligible_at=next_eligible,
                now=now,
            )
            if self.after_stage is not None:
                self.after_stage("capture_prepared")
            if attempt.receipt is None:
                receipt = capture_raw_page_v3(
                    command, page, objects=self.objects, broker=self.broker
                )
                attempt = self.state.record_custody(
                    self.installation, lease, command, receipt, now=now
                )
            if self.after_stage is not None:
                self.after_stage("custody_recorded")
            if page.resource_kind == "jira_project_issues":
                self._register_comment_resources(resource, page.raw_response, now=now)
            result = self.state.advance_cursor(
                self.installation, lease, command.capture_id, now=now
            )
        finally:
            self.state.release_lease(self.installation, lease, now=now)
        return result

    def _resume_page(
        self, resource: AcquisitionResourceV1, capture_id: str
    ) -> tuple[JiraResourcePageV1, datetime] | None:
        try:
            attempt = self.state.capture_attempt(self.installation, capture_id)
        except AcquisitionStateConflict as error:
            if str(error) == "capture attempt is not prepared":
                return None
            raise
        if attempt.receipt is None:
            return None
        raw = self.objects.read(attempt.receipt.object_receipt.object_key)
        if (
            hashlib.sha256(raw).hexdigest() != attempt.page_digest
            or len(raw) != attempt.receipt.object_receipt.content_length
        ):
            raise JiraAcquisitionError("durable Jira raw custody failed integrity verification")
        kind = (
            "jira_issue_comments" if "/issue/" in resource.resource_id else "jira_project_issues"
        )
        return (
            _page(
                self.installation.installation_generation,
                kind,
                resource.resource_id,
                attempt.cursor_before,
                attempt.cursor_after,
                attempt.cycle_complete,
                raw,
            ),
            attempt.next_eligible_at,
        )

    def _register_comment_resources(
        self, parent: AcquisitionResourceV1, raw_page: bytes, *, now: datetime
    ) -> None:
        try:
            value = json.loads(raw_page)
        except (UnicodeDecodeError, json.JSONDecodeError) as error:  # pragma: no cover
            raise JiraMalformedResponse("Jira issue page changed after validation") from error
        assert isinstance(value, dict)
        project_id = _project_resource_id(parent.resource_id)
        for raw_issue in _list(value.get("issues"), "issues"):
            issue = _object(raw_issue, "issue")
            fields = _object(issue.get("fields"), "issue fields")
            comment = _object(fields.get("comment"), "comment summary")
            if int(comment.get("total", 0)) < 1:
                continue
            issue_id = _identifier(issue.get("id"), "issue ID")
            child = AcquisitionResourceV1(
                tenant_id=parent.tenant_id,
                source_instance_id=parent.source_instance_id,
                connector_installation_id=parent.connector_installation_id,
                installation_generation=parent.installation_generation,
                resource_id=f"project/{project_id}/issue/{issue_id}",
                lane=parent.lane,
                range_start=parent.range_start,
                range_end=parent.range_end,
            )
            self.state.register_resource(child, now=now)


def jira_acquisition_installation_v1(
    configuration: JiraInstallationConfigV1, *, authority_digest: str
) -> AcquisitionInstallationV1:
    return AcquisitionInstallationV1(
        tenant_id=configuration.tenant_id,
        source_instance_id=configuration.source_instance_id,
        connector_installation_id=configuration.connector_installation_id,
        installation_generation=configuration.installation_generation,
        source_type="jira",
        authority_digest=authority_digest,
        credential_reference=(
            f"secret://{configuration.credential_reference.secret_name}/"
            f"{configuration.credential_reference.secret_key}"
        ),
        enabled=configuration.enabled,
    )


def jira_project_resource_v1(
    installation: AcquisitionInstallationV1,
    *,
    project_id: str,
    lane: AcquisitionLaneV1 = AcquisitionLaneV1.LIVE,
    range_start: datetime | None = None,
    range_end: datetime | None = None,
) -> AcquisitionResourceV1:
    return AcquisitionResourceV1(
        tenant_id=installation.tenant_id,
        source_instance_id=installation.source_instance_id,
        connector_installation_id=installation.connector_installation_id,
        installation_generation=installation.installation_generation,
        resource_id=f"project/{_identifier(project_id, 'Project ID')}",
        lane=lane,
        range_start=range_start,
        range_end=range_end,
    )


def _page(
    generation: int,
    kind: str,
    resource_id: str,
    request_cursor: str | None,
    next_cursor: str | None,
    complete: bool,
    raw: bytes,
) -> JiraResourcePageV1:
    return JiraResourcePageV1(
        installation_generation=generation,
        resource_kind=kind,
        resource_id=resource_id,
        request_cursor=request_cursor,
        next_cursor=next_cursor,
        complete=complete,
        raw_response=raw,
        raw_digest=hashlib.sha256(raw).hexdigest(),
    )


def _capture_id(
    installation: AcquisitionInstallationV1,
    resource: AcquisitionResourceV1,
    cursor: str | None,
    cursor_version: int,
) -> str:
    basis = json.dumps(
        {
            "connector_installation_id": installation.connector_installation_id,
            "cursor": cursor,
            "cursor_version": cursor_version,
            "generation": installation.installation_generation,
            "lane": resource.lane.value,
            "resource_id": resource.resource_id,
            "source_instance_id": installation.source_instance_id,
            "tenant_id": installation.tenant_id,
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    return hashlib.sha256(basis).hexdigest()[:32]


def _epoch_millis(value: datetime) -> int:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("Jira updated cutoff must be timezone-aware")
    elapsed = value - datetime(1970, 1, 1, tzinfo=UTC)
    micros = (elapsed.days * 86400 + elapsed.seconds) * 1_000_000 + elapsed.microseconds
    # JQL numeric date operands are epoch milliseconds, independent of member timezone.
    return (micros + 999) // 1000


def _updated_millis(value: object) -> int:
    if not isinstance(value, str):
        raise JiraMalformedResponse("Jira returned malformed issue updated time")
    try:
        return _epoch_millis(datetime.fromisoformat(value))
    except ValueError as error:
        raise JiraMalformedResponse("Jira returned malformed issue updated time") from error


def _decode_live_cursor(cursor: str | None, initial: int) -> tuple[int, str | None, int]:
    if cursor is None:
        return initial, None, initial
    try:
        value = json.loads(cursor)
    except (ValueError, TypeError) as error:
        raise JiraAcquisitionError(
            "Jira live cursor predates bounded polling; pause and explicitly reset the "
            "reviewed live resource cursor before retrying"
        ) from error
    if (
        type(value) is not dict
        or set(value) != {"schema", "since", "page", "maximum"}
        or value["schema"] != "jira-live-updated-v1"
        or type(value["since"]) is not int
        or type(value["maximum"]) is not int
        or value["since"] < initial
        or value["maximum"] < value["since"]
        or (value["page"] is not None and (type(value["page"]) is not str or not value["page"]))
    ):
        raise JiraAcquisitionError("Jira bounded live cursor is invalid")
    return value["since"], value["page"], value["maximum"]


def _encode_live_cursor(since: int, page: str | None, maximum: int) -> str:
    value = json.dumps(
        {"schema": "jira-live-updated-v1", "since": since, "page": page, "maximum": maximum},
        sort_keys=True,
        separators=(",", ":"),
    )
    if len(value) > 4096:
        raise JiraMalformedResponse("Jira bounded live cursor exceeds the durable cursor limit")
    return value


def _project_resource_id(value: str) -> str:
    parts = value.split("/")
    if len(parts) != 2 or parts[0] != "project":
        raise JiraAcquisitionError("malformed Jira Project resource")
    return _identifier(parts[1], "Project ID")


def _comment_resource_ids(value: str) -> tuple[str, str]:
    parts = value.split("/")
    if len(parts) != 4 or parts[0] != "project" or parts[2] != "issue":
        raise JiraAcquisitionError("malformed Jira comment resource")
    return _identifier(parts[1], "Project ID"), _identifier(parts[3], "issue ID")


def _list(value: object, label: str) -> list[object]:
    if type(value) is not list:
        raise JiraMalformedResponse(f"Jira returned malformed {label}")
    return value


def _object(value: object, label: str) -> dict[str, Any]:
    if type(value) is not dict:
        raise JiraMalformedResponse(f"Jira returned malformed {label}")
    return value


def _identifier(value: object, label: str) -> str:
    if (
        type(value) is not str
        or not value.isascii()
        or not value.isdigit()
        or value.startswith("0")
    ):
        raise JiraMalformedResponse(f"Jira returned malformed {label}")
    return value
