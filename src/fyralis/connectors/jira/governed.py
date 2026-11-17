from __future__ import annotations

import base64
import hashlib
import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any, Literal, Protocol, cast

from pydantic import Field, SecretStr

from fyralis.connectors.http import (
    SourceAccessOrExistenceUnknown,
    SourceAuthenticationError,
    SourceHttpClient,
    SourceHttpError,
    SourceHttpLimitsV1,
    SourceHttpUnavailable,
    SourceMalformedResponse,
    SourceRuntimeCredentialV1,
)
from fyralis.connectors.runtime import (
    AcquisitionCaptureAttemptV1,
    AcquisitionCaptureResultV1,
    AcquisitionInstallationV1,
    AcquisitionLaneV1,
    AcquisitionResourceV1,
    AcquisitionStateConflict,
    PostgresAcquisitionState,
    RawBroker,
    RawCaptureCommandV3,
    RawCustodyReceiptV3,
    RawObjectStore,
    capture_raw_page_v3,
)
from fyralis.foundation import Contract

from .errors import (
    JiraAccessOrExistenceUnknown,
    JiraAcquisitionError,
    JiraAcquisitionUnavailable,
    JiraAuthenticationError,
    JiraMalformedResponse,
)
from .observation import (
    JiraKnownIssueObservationV1,
    JiraObservationReceiptV1,
    deserialize_jira_known_issue_observation_v1,
    serialize_jira_known_issue_observation_v1,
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
        max_items: int | None = None,
    ) -> JiraResourcePageV1:
        if (
            self._current_configuration is not None
            and self._current_configuration() != self._configuration
        ):
            raise JiraAcquisitionError("Jira activation generation changed during acquisition")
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
                return self._fetch_issues(resource, cursor=cursor, max_items=max_items)
            if resource.resource_id.startswith("project/") and "/issue/" in resource.resource_id:
                return self._fetch_comments(resource, cursor=cursor)
            raise JiraAcquisitionError("unsupported Jira resource identity")
        except SourceAccessOrExistenceUnknown as error:
            raise JiraAccessOrExistenceUnknown(error.status_code) from error
        except SourceAuthenticationError as error:
            raise JiraAuthenticationError("Jira authentication failed") from error
        except SourceMalformedResponse as error:
            raise JiraMalformedResponse(str(error)) from error
        except SourceHttpUnavailable as error:
            raise JiraAcquisitionUnavailable(
                "Jira provider is temporarily unavailable",
                retry_after_seconds=error.retry_after_seconds,
            ) from error
        except SourceHttpError as error:
            raise JiraAcquisitionError(str(error)) from error

    def _fetch_issues(
        self, resource: AcquisitionResourceV1, *, cursor: str | None, max_items: int | None = None
    ) -> JiraResourcePageV1:
        ceiling = self._configuration.limits.max_issues if max_items is None else max_items
        if ceiling < 1:
            raise JiraAcquisitionError(
                "Jira cycle issue ceiling reached; review a narrower scope/window"
            )
        project_id = _project_resource_id(resource.resource_id)
        if project_id not in self._configuration.allowed_project_ids:
            raise JiraAcquisitionError("Jira Project resource is outside the allowlist")
        query: dict[str, str | int] = {
            "jql": f'project = "{project_id}" ORDER BY updated ASC, id ASC',
            "maxResults": min(self._configuration.limits.page_size, ceiling),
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
        if len(issues) > ceiling:
            raise JiraMalformedResponse("Jira response exceeded the remaining cycle issue ceiling")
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
        # Child resources survive parent searches: recheck current containment before body I/O.
        try:
            metadata = self._http.get(
                self._configuration.provider_path(f"/rest/api/3/issue/{issue_id}"),
                query={"fields": "project"},
            )
        except SourceAccessOrExistenceUnknown as error:
            return self._observation_page(
                resource,
                cursor,
                issue_id,
                project_id,
                metadata_status=error.status_code,
                metadata_raw=None,
                comments_status=None,
                comments_raw=None,
                complete=True,
                next_cursor=None,
            )
        parent = metadata.payload
        fields = _object(parent.get("fields"), "comment parent fields")
        project = _object(fields.get("project"), "comment parent Project")
        if parent.get("id") != issue_id or project.get("id") != project_id:
            raise JiraAcquisitionError("Jira comment parent left its approved Project resource")
        if (
            self._current_configuration is not None
            and self._current_configuration() != self._configuration
        ):
            raise JiraAcquisitionError(
                "Jira activation generation changed before comment acquisition"
            )
        try:
            response = self._http.get(
                self._configuration.provider_path(f"/rest/api/3/issue/{issue_id}/comment"),
                query={"startAt": offset, "maxResults": self._configuration.limits.page_size},
            )
        except SourceAccessOrExistenceUnknown as error:
            return self._observation_page(
                resource,
                cursor,
                issue_id,
                project_id,
                metadata_status=200,
                metadata_raw=metadata.raw,
                comments_status=error.status_code,
                comments_raw=None,
                complete=True,
                next_cursor=None,
            )
        comments = _list(response.payload.get("comments"), "comments")
        start = response.payload.get("startAt")
        maximum = response.payload.get("maxResults")
        total = response.payload.get("total")
        if not all(type(value) is int and int(value) >= 0 for value in (start, maximum, total)):
            raise JiraMalformedResponse("Jira returned malformed comment pagination")
        assert isinstance(start, int) and isinstance(maximum, int) and isinstance(total, int)
        if (
            start != offset
            or maximum < 1
            or start + len(comments) > total
            or len(comments) > self._configuration.limits.page_size
        ):
            raise JiraMalformedResponse("Jira returned inconsistent comment pagination")
        next_offset = start + len(comments)
        complete = next_offset >= total
        if not complete and next_offset <= offset:
            raise JiraMalformedResponse("Jira comment pagination made no progress")
        return self._observation_page(
            resource,
            cursor,
            issue_id,
            project_id,
            metadata_status=200,
            metadata_raw=metadata.raw,
            comments_status=200,
            comments_raw=response.raw,
            complete=complete,
            next_cursor=None if complete else str(next_offset),
        )

    def _observation_page(
        self,
        resource: AcquisitionResourceV1,
        cursor: str | None,
        issue_id: str,
        project_id: str,
        *,
        metadata_status: int,
        metadata_raw: bytes | None,
        comments_status: int | None,
        comments_raw: bytes | None,
        complete: bool,
        next_cursor: str | None,
    ) -> JiraResourcePageV1:
        value = JiraKnownIssueObservationV1(
            issue_id=issue_id,
            project_id=project_id,
            metadata_status=cast(Literal[200, 403, 404], metadata_status),
            metadata_body=metadata_raw.decode("utf-8") if metadata_raw is not None else None,
            comments_status=cast(Literal[200, 403, 404] | None, comments_status),
            comments_body=comments_raw.decode("utf-8") if comments_raw is not None else None,
            complete=complete,
        )
        raw = serialize_jira_known_issue_observation_v1(
            value, maximum_bytes=self._configuration.limits.max_response_bytes
        )
        return _page(
            self._configuration.installation_generation,
            "jira_known_issue_observation",
            resource.resource_id,
            cursor,
            next_cursor,
            complete,
            raw,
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
            previous, active = self.state.cycle_attempt_history(
                self.installation,
                resource,
                allow_audited_restart="/issue/" not in resource.resource_id,
            )
            issue_count = 0
            if "/issue/" not in resource.resource_id:
                issue_count = sum(
                    len(_list(json.loads(raw).get("issues"), "issues"))
                    for raw in self._verified_pages(active)
                )
            resumed = self._resume_page(resource, capture_id)
            if resumed is None:
                if "/issue/" not in resource.resource_id:
                    remaining = self.client._configuration.limits.max_issues - issue_count
                    if remaining < 1:
                        raise JiraAcquisitionError(
                            "Jira cycle issue ceiling reached; review a narrower scope/window"
                        )
                    page = self.client.fetch(
                        resource, cursor=cursor.cursor_value, max_items=remaining
                    )
                else:
                    page = self.client.fetch(resource, cursor=cursor.cursor_value)
                    page = self._attest_comment_cycle(page, previous, active)
                next_eligible = (
                    prior_attempt.next_eligible_at
                    if prior_attempt is not None
                    else (now if not page.complete else now + self.live_poll_interval)
                )
            else:
                page, next_eligible = resumed
            if (
                page.resource_kind == "jira_project_issues"
                and issue_count + len(_list(json.loads(page.raw_response).get("issues"), "issues"))
                > self.client._configuration.limits.max_issues
            ):
                raise JiraAcquisitionError(
                    "Jira captured cycle exceeds the issue ceiling; review a narrower scope/window"
                )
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
        if not isinstance(attempt.receipt, RawCustodyReceiptV3):
            raise JiraAcquisitionError("current Jira resume requires V3 custody")
        kind = attempt.receipt.resource_kind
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

    def _verified_pages(self, attempts: tuple[AcquisitionCaptureAttemptV1, ...]) -> list[bytes]:
        if len(attempts) > self.client.max_pages:
            raise JiraAcquisitionError("Jira cycle history exceeds the configured page ceiling")
        pages = []
        for attempt in attempts:
            receipt = attempt.receipt
            if not isinstance(receipt, RawCustodyReceiptV3):
                raise JiraAcquisitionError("Jira cycle requires immutable V3 raw receipts")
            raw = self.objects.read(receipt.object_receipt.object_key)
            if (
                hashlib.sha256(raw).hexdigest() != attempt.page_digest
                or len(raw) != receipt.object_receipt.content_length
            ):
                raise JiraAcquisitionError("Jira cycle raw custody failed integrity verification")
            pages.append(raw)
        return pages

    def _attest_comment_cycle(
        self,
        page: JiraResourcePageV1,
        previous: tuple[AcquisitionCaptureAttemptV1, ...],
        active: tuple[AcquisitionCaptureAttemptV1, ...],
    ) -> JiraResourcePageV1:
        observation = deserialize_jira_known_issue_observation_v1(page.raw_response)
        prior_raw = self._verified_pages(previous)
        active_raw = self._verified_pages(active)

        def inventory(raw_pages: list[bytes]) -> set[str]:
            ids: set[str] = set()
            offset = 0
            total = None
            for raw in raw_pages:
                payload = json.loads(raw)
                if payload.get("schema_version") == "jira-known-issue-observation-v1":
                    item = deserialize_jira_known_issue_observation_v1(raw)
                    if (
                        item.issue_id != observation.issue_id
                        or item.project_id != observation.project_id
                    ):
                        raise JiraAcquisitionError(
                            "Jira cycle observation changed resource identity"
                        )
                    body = (
                        json.loads(item.comments_body)
                        if item.comments_body is not None
                        else {"comments": []}
                    )
                else:
                    body = payload  # Historical bare V3 pages remain recoverable mid-cycle.
                values = _list(body.get("comments"), "comments")
                if not values and "startAt" not in body:
                    continue  # A typed unknown-status observation is not a provider inventory.
                start = body.get("startAt")
                count = body.get("total")
                if (
                    type(start) is not int
                    or start != offset
                    or type(count) is not int
                    or (total is not None and count != total)
                ):
                    raise JiraAcquisitionError(
                        "Jira comment inventory lacks a consistent complete page chain"
                    )
                total = count
                offset += len(values)
                page_ids = {
                    _identifier(_object(c, "comment").get("id"), "comment ID") for c in values
                }
                if len(page_ids) != len(values) or ids & page_ids:
                    raise JiraAcquisitionError("Jira comment inventory repeats an identity")
                ids.update(page_ids)
            return ids

        prior = inventory(prior_raw)
        seen = inventory(active_raw)
        if observation.comments_body is not None:
            current_body = json.loads(observation.comments_body)
            current_values = _list(current_body.get("comments"), "comments")
            expected = len(seen)
            if active_raw:
                last = json.loads(active_raw[-1])
                if last.get("schema_version") == "jira-known-issue-observation-v1":
                    last = json.loads(
                        cast(
                            str,
                            deserialize_jira_known_issue_observation_v1(
                                active_raw[-1]
                            ).comments_body,
                        )
                    )
                if last.get("total") != current_body.get("total"):
                    raise JiraAcquisitionError(
                        "Jira comment inventory total changed during pagination"
                    )
            if current_body.get("startAt") != expected:
                raise JiraAcquisitionError(
                    "Jira current comment page is not contiguous with durable custody"
                )
            current_ids = {
                _identifier(_object(c, "comment").get("id"), "comment ID") for c in current_values
            }
            if seen & current_ids or len(current_ids) != len(current_values):
                raise JiraAcquisitionError("Jira comment inventory repeats an identity")
            seen.update(
                _identifier(_object(c, "comment").get("id"), "comment ID")
                for c in _list(json.loads(observation.comments_body).get("comments"), "comments")
            )
        ceiling = self.client.max_pages * self.client._configuration.limits.page_size
        if len(prior) > ceiling or len(seen) > ceiling:
            raise JiraAcquisitionError("Jira comment inventory exceeds the existing cycle ceiling")
        references = tuple(
            JiraObservationReceiptV1(
                object_key=cast(RawCustodyReceiptV3, a.receipt).object_receipt.object_key,
                digest=a.page_digest,
            )
            for a in (*previous, *active)
        )
        restore_issue = not active and any(
            json.loads(raw).get("schema_version") == "jira-known-issue-observation-v1"
            and deserialize_jira_known_issue_observation_v1(raw).metadata_status != 200
            for raw in prior_raw
        )
        observation = observation.model_copy(
            update={
                "restore_issue_access": restore_issue,
                "prior_comment_ids": tuple(sorted(prior)),
                "observed_comment_ids": tuple(sorted(seen)),
                "receipt_references": references,
            }
        )
        raw = serialize_jira_known_issue_observation_v1(
            observation, maximum_bytes=self.client._configuration.limits.max_response_bytes
        )
        return page.model_copy(
            update={"raw_response": raw, "raw_digest": hashlib.sha256(raw).hexdigest()}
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
            _object(fields.get("comment"), "comment summary")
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
            if child.lane is AcquisitionLaneV1.BACKFILL:
                self.state.register_resource(
                    child.model_copy(
                        update={
                            "lane": AcquisitionLaneV1.LIVE,
                            "range_start": None,
                            "range_end": None,
                        }
                    ),
                    now=now,
                )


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
