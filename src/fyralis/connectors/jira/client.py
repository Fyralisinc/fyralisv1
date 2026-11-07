import base64
import hashlib
import json
import time
from collections.abc import Callable
from datetime import UTC, datetime
from types import MappingProxyType
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from pydantic import ValidationError

from fyralis.connectors.jira.errors import (
    JiraAccessOrExistenceUnknown,
    JiraAcquisitionError,
    JiraAuthenticationError,
    JiraMalformedResponse,
)
from fyralis.connectors.jira.types import (
    JiraAuthModeV1,
    JiraDiagnosticV1,
    JiraInstallationConfigV1,
    JiraIssueV1,
    JiraRuntimeCredentialV1,
    JiraSearchPageV1,
)


class _NoRedirects(HTTPRedirectHandler):
    def redirect_request(
        self,
        req: Request,
        fp: Any,
        code: int,
        msg: str,
        headers: Any,
        newurl: str,
    ) -> None:
        return None


def _closed_json(raw: bytes) -> object:
    def reject_duplicates(pairs: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate JSON field")
            result[key] = value
        return result

    try:
        return json.loads(raw, object_pairs_hook=reject_duplicates)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as error:
        raise JiraMalformedResponse("Jira returned malformed JSON") from error


def _exact_object(value: object, *, fields: frozenset[str], label: str) -> dict[str, object]:
    if type(value) is not dict or frozenset(value) != fields:
        raise JiraMalformedResponse(f"Jira returned malformed {label}")
    return value


def _string(value: object, *, label: str) -> str:
    if type(value) is not str or not value or len(value) > 4096:
        raise JiraMalformedResponse(f"Jira returned malformed {label}")
    return value


def _timestamp(value: object, *, label: str) -> datetime:
    rendered = _string(value, label=label)
    try:
        parsed = datetime.fromisoformat(rendered)
    except ValueError as error:
        raise JiraMalformedResponse(f"Jira returned malformed {label}") from error
    if parsed.tzinfo is None:
        raise JiraMalformedResponse(f"Jira returned timezone-naive {label}")
    return parsed


def _parse_page(
    raw: bytes,
    *,
    configuration: JiraInstallationConfigV1,
    request_cursor: str | None,
) -> JiraSearchPageV1:
    payload = _closed_json(raw)
    if type(payload) is not dict or not {"issues", "isLast"}.issubset(payload):
        raise JiraMalformedResponse("Jira returned malformed search page")
    if frozenset(payload) - {"issues", "isLast", "nextPageToken"}:
        raise JiraMalformedResponse("Jira returned unexpected search-page fields")
    if type(payload["issues"]) is not list or type(payload["isLast"]) is not bool:
        raise JiraMalformedResponse("Jira returned malformed search page")
    is_last = payload["isLast"]
    token_value = payload.get("nextPageToken")
    if token_value is not None:
        token_value = _string(token_value, label="next-page token")
        if len(token_value) > 2048:
            raise JiraMalformedResponse("Jira returned oversized next-page token")

    issues: list[JiraIssueV1] = []
    for raw_issue in payload["issues"]:
        issue = _exact_object(raw_issue, fields=frozenset({"id", "key", "fields"}), label="issue")
        fields = _exact_object(
            issue["fields"],
            fields=frozenset({"project", "created", "updated", "description"}),
            label="issue fields",
        )
        project = _exact_object(fields["project"], fields=frozenset({"id"}), label="project")
        project_id = _string(project["id"], label="project ID")
        if project_id not in configuration.allowed_project_ids:
            raise JiraMalformedResponse("Jira issue project is not allowlisted")
        issue_bytes = json.dumps(
            issue, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        ).encode("utf-8")
        try:
            parsed_issue = JiraIssueV1(
                issue_id=_string(issue["id"], label="issue ID"),
                issue_key=_string(issue["key"], label="issue key"),
                project_id=project_id,
                created_at=_timestamp(fields["created"], label="created timestamp"),
                updated_at=_timestamp(fields["updated"], label="updated timestamp"),
                raw_issue_json=issue_bytes,
            )
        except ValidationError as error:
            raise JiraMalformedResponse("Jira returned malformed issue identifiers") from error
        issues.append(parsed_issue)

    try:
        return JiraSearchPageV1(
            installation_generation=configuration.installation_generation,
            request_cursor=request_cursor,
            next_page_token=token_value,
            is_last=is_last,
            issues=tuple(issues),
            raw_response=raw,
            raw_digest=hashlib.sha256(raw).hexdigest(),
        )
    except ValidationError as error:
        raise JiraMalformedResponse("Jira returned inconsistent pagination") from error


class JiraClientV1:
    """Bounded read-only client for loopback PR 2A-local qualification."""

    def __init__(
        self,
        configuration: JiraInstallationConfigV1,
        credential: JiraRuntimeCredentialV1,
        *,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._configuration = configuration
        self._credential = credential
        self._sleep = sleep
        self._opener = build_opener(ProxyHandler({}), _NoRedirects())
        self._request_count = 0
        self._retry_count = 0
        self._last_status_code: int | None = None
        self._last_error_kind: str | None = None

    def diagnostic(self) -> JiraDiagnosticV1:
        return JiraDiagnosticV1(
            enabled=self._configuration.enabled,
            installation_generation=self._configuration.installation_generation,
            request_count=self._request_count,
            retry_count=self._retry_count,
            last_status_code=self._last_status_code,
            last_error_kind=self._last_error_kind,
        )

    def assert_configuration(self, configuration: JiraInstallationConfigV1) -> None:
        if configuration != self._configuration:
            raise JiraAcquisitionError("Jira client configuration mismatch")

    def fetch_page(
        self, *, next_page_token: str | None, updated_since: datetime | None
    ) -> JiraSearchPageV1:
        if not self._configuration.enabled:
            raise JiraAcquisitionError("Jira connector is disabled")
        query = self._query(next_page_token=next_page_token, updated_since=updated_since)
        url = f"{self._configuration.base_url}/rest/api/3/search/jql?{urlencode(query)}"
        authorization = f"Bearer {self._credential.secret.get_secret_value()}"
        if self._configuration.auth_mode is JiraAuthModeV1.BASIC_API_TOKEN:
            if self._configuration.account_email is None:
                raise JiraAcquisitionError("Jira Basic compatibility authority is incomplete")
            token = base64.b64encode(
                (
                    f"{self._configuration.account_email}:"
                    f"{self._credential.secret.get_secret_value()}"
                ).encode()
            ).decode("ascii")
            authorization = f"Basic {token}"
        request = Request(
            url,
            method="GET",
            headers={
                "Accept": "application/json",
                "Authorization": authorization,
            },
        )
        for attempt in range(1, self._configuration.limits.max_attempts + 1):
            try:
                self._request_count += 1
                with self._opener.open(
                    request, timeout=self._configuration.limits.request_timeout_seconds
                ) as response:
                    self._last_status_code = response.status
                    raw = response.read(self._configuration.limits.max_response_bytes + 1)
                    if len(raw) > self._configuration.limits.max_response_bytes:
                        self._last_error_kind = "oversized_response"
                        raise JiraMalformedResponse("Jira response exceeded the configured bound")
                    self._last_error_kind = None
                    try:
                        return _parse_page(
                            raw,
                            configuration=self._configuration,
                            request_cursor=next_page_token,
                        )
                    except JiraMalformedResponse:
                        self._last_error_kind = "malformed_response"
                        raise
            except HTTPError as error:
                self._last_status_code = error.code
                if error.code == 401:
                    self._last_error_kind = "authentication"
                    raise JiraAuthenticationError("Jira authentication failed") from error
                if error.code in {403, 404}:
                    self._last_error_kind = "access_or_existence_unknown"
                    raise JiraAccessOrExistenceUnknown(error.code) from error
                if error.code == 429:
                    self._last_error_kind = "rate_limited"
                    delay = self._retry_after(error.headers.get("Retry-After"))
                elif 500 <= error.code <= 599:
                    self._last_error_kind = "transient_http"
                    delay = min(
                        2 ** (attempt - 1), self._configuration.limits.max_retry_after_seconds
                    )
                else:
                    self._last_error_kind = "http_error"
                    raise JiraAcquisitionError(
                        f"Jira request failed (HTTP {error.code})"
                    ) from error
            except (TimeoutError, URLError):
                self._last_error_kind = "transport"
                delay = min(2 ** (attempt - 1), self._configuration.limits.max_retry_after_seconds)
            if attempt == self._configuration.limits.max_attempts:
                raise JiraAcquisitionError("Jira retry limit exhausted")
            self._retry_count += 1
            self._sleep(float(delay))
        raise AssertionError("unreachable")

    def _retry_after(self, value: str | None) -> int:
        if value is None or not value.isascii() or not value.isdigit():
            raise JiraAcquisitionError("Jira Retry-After header is invalid")
        delay = int(value)
        if delay > self._configuration.limits.max_retry_after_seconds:
            raise JiraAcquisitionError("Jira Retry-After exceeds the configured bound")
        return delay

    def _query(
        self, *, next_page_token: str | None, updated_since: datetime | None
    ) -> MappingProxyType[str, str | int]:
        project_ids = ",".join(
            f'"{item}"' for item in sorted(self._configuration.allowed_project_ids)
        )
        clauses = [f"project in ({project_ids})"]
        if updated_since is not None:
            utc = updated_since.astimezone(UTC)
            clauses.append(f'updated >= "{utc:%Y-%m-%d %H:%M}"')
        query: dict[str, str | int] = {
            "jql": " AND ".join(clauses) + " ORDER BY updated ASC, id ASC",
            "maxResults": self._configuration.limits.page_size,
            "fields": "project,created,updated,description",
        }
        if next_page_token is not None:
            query["nextPageToken"] = next_page_token
        return MappingProxyType(query)
