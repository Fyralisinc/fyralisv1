import base64
import hashlib
from collections.abc import Callable
from typing import Literal

from pydantic import SecretStr, ValidationError

from fyralis.connectors.http import (
    SourceHttpClient,
    SourceHttpError,
    SourceHttpUnavailable,
    SourceMalformedResponse,
    SourceRuntimeCredentialV1,
)

from .errors import JiraAcquisitionError, JiraAcquisitionUnavailable
from .types import (
    JiraAuthModeV1,
    JiraCloudDiscoveredProjectV1,
    JiraCloudDiscoveryConfigV1,
    JiraCloudDiscoveryResultV1,
    jira_cloud_http_route,
)


def _object(value: object, label: str) -> dict[str, object]:
    if type(value) is not dict:
        raise JiraAcquisitionError(f"Jira returned malformed {label}")
    return value


def _list(value: object, label: str) -> list[object]:
    if type(value) is not list:
        raise JiraAcquisitionError(f"Jira returned malformed {label}")
    return value


def _string(value: object, label: str) -> str:
    if type(value) is not str or not value.strip() or len(value) > 4096:
        raise JiraAcquisitionError(f"Jira returned malformed {label}")
    return value


def _integer(value: object, label: str) -> int:
    if type(value) is not int or value < 0:
        raise JiraAcquisitionError(f"Jira returned malformed {label}")
    return value


class JiraCloudDiscoveryClientV1:
    """Read-only Jira Cloud identity and visible-Project discovery."""

    def __init__(
        self,
        configuration: JiraCloudDiscoveryConfigV1,
        credential: SourceRuntimeCredentialV1,
        *,
        credential_refresh: Callable[[], SourceRuntimeCredentialV1] | None = None,
    ) -> None:
        self._configuration = configuration
        runtime_credential = credential
        authorization_scheme: Literal["Bearer", "Basic"] = "Bearer"
        if configuration.auth_mode is JiraAuthModeV1.BASIC_API_TOKEN:
            if configuration.account_email is None:
                raise ValueError("Jira Basic compatibility mode requires an account email")
            raw = f"{configuration.account_email}:{credential.secret.get_secret_value()}".encode()
            runtime_credential = SourceRuntimeCredentialV1(
                secret=SecretStr(base64.b64encode(raw).decode("ascii"))
            )
            authorization_scheme = "Basic"
        base_url, self._path_prefix = jira_cloud_http_route(
            configuration.base_url,
            site_url=configuration.site_url,
            cloud_id=configuration.cloud_id,
        )
        self._http = SourceHttpClient(
            base_url=base_url,
            credential=runtime_credential,
            limits=configuration.http_limits,
            authorization_scheme=authorization_scheme,
            request_budget=configuration.max_project_pages + 1,
            credential_refresh=credential_refresh,
        )

    def discover(self) -> JiraCloudDiscoveryResultV1:
        try:
            identity = self._http.get(f"{self._path_prefix}/rest/api/3/myself").payload
            account_id = _string(identity.get("accountId"), "account identity")
            display_name = _string(identity.get("displayName"), "account display name")
            projects: dict[str, JiraCloudDiscoveredProjectV1] = {}
            start_at = 0
            for _ in range(self._configuration.max_project_pages):
                payload = self._http.get(
                    f"{self._path_prefix}/rest/api/3/project/search",
                    query={"startAt": start_at, "maxResults": self._configuration.page_size},
                ).payload
                values = _list(payload.get("values"), "Project page")
                returned_start = _integer(payload.get("startAt"), "Project page start")
                _integer(payload.get("maxResults"), "Project page size")
                total = _integer(payload.get("total"), "Project total")
                is_last = payload.get("isLast")
                if returned_start != start_at or type(is_last) is not bool:
                    raise JiraAcquisitionError("Jira returned inconsistent Project pagination")
                for raw_project in values:
                    project = _object(raw_project, "Project")
                    parsed = JiraCloudDiscoveredProjectV1(
                        project_id=_string(project.get("id"), "Project ID"),
                        project_key=_string(project.get("key"), "Project key"),
                        display_name=_string(project.get("name"), "Project name"),
                        project_type=_string(project.get("projectTypeKey"), "Project type"),
                    )
                    if parsed.project_id in projects:
                        raise JiraAcquisitionError("Jira repeated a Project during discovery")
                    projects[parsed.project_id] = parsed
                next_start = start_at + len(values)
                if is_last:
                    if next_start < total:
                        raise JiraAcquisitionError("Jira returned inconsistent Project pagination")
                    break
                if not values or next_start >= total:
                    raise JiraAcquisitionError("Jira returned inconsistent Project pagination")
                start_at = next_start
            else:
                raise JiraAcquisitionError("Jira Project discovery page bound exceeded")
        except SourceHttpUnavailable as error:
            raise JiraAcquisitionUnavailable(
                "Jira provider is temporarily unavailable",
                retry_after_seconds=error.retry_after_seconds,
            ) from error
        except (SourceHttpError, SourceMalformedResponse, ValidationError) as error:
            raise JiraAcquisitionError(str(error)) from error
        return JiraCloudDiscoveryResultV1(
            site_url=self._configuration.site_url,
            cloud_id=self._configuration.cloud_id,
            account_id=account_id,
            account_display_name=display_name,
            account_email_digest=(
                hashlib.sha256(self._configuration.account_email.encode()).hexdigest()
                if self._configuration.account_email is not None
                else None
            ),
            projects=tuple(projects[key] for key in sorted(projects)),
        )
