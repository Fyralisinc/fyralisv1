import ipaddress
import unicodedata
from datetime import datetime, timedelta
from enum import StrEnum
from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import AwareDatetime, Field, SecretStr, field_validator, model_validator

from fyralis.connectors.http import (
    EnvironmentSecretReferenceV1,
    SourceHttpLimitsV1,
    validate_trial_base_url,
)
from fyralis.foundation import Contract, SourceInstanceId, TenantId

NonBlank = Annotated[str, Field(min_length=1, pattern=r"\S")]
PositiveInteger = Annotated[int, Field(ge=1)]
Sha256Hex = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
JiraProjectId = Annotated[str, Field(pattern=r"^[1-9][0-9]{0,19}$")]


def validate_jira_cloud_site_url(value: str) -> str:
    parsed = urlsplit(value)
    hostname = parsed.hostname
    if (
        parsed.scheme != "https"
        or hostname is None
        or hostname == "atlassian.net"
        or not hostname.endswith(".atlassian.net")
        or parsed.username is not None
        or parsed.password is not None
        or parsed.port is not None
        or parsed.path not in {"", "/"}
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError("Jira Cloud site URL must be an unambiguous HTTPS atlassian.net origin")
    return value.rstrip("/")


def validate_jira_cloud_discovery_base_url(
    value: str, *, site_url: str, cloud_id: str | None = None
) -> str:
    parsed = urlsplit(value)
    if (
        cloud_id is not None
        and parsed.scheme == "https"
        and parsed.hostname == "api.atlassian.com"
        and parsed.port is None
        and parsed.path == f"/ex/jira/{cloud_id}"
        and parsed.username is None
        and parsed.password is None
        and not parsed.query
        and not parsed.fragment
    ):
        return value.rstrip("/")
    normalized = validate_trial_base_url(value)
    if normalized == site_url:
        return normalized
    parsed = urlsplit(normalized)
    try:
        address = ipaddress.ip_address(parsed.hostname or "")
    except ValueError as error:
        raise ValueError("Jira discovery override must use a literal loopback origin") from error
    if parsed.scheme != "http" or not address.is_loopback or parsed.port is None:
        raise ValueError("Jira discovery override must use a literal loopback origin")
    return normalized


def jira_cloud_http_route(
    value: str, *, site_url: str, cloud_id: str | None = None
) -> tuple[str, str]:
    """Return a strict HTTP origin plus the Jira OAuth gateway path prefix, if present."""

    normalized = validate_jira_cloud_discovery_base_url(
        value, site_url=site_url, cloud_id=cloud_id
    )
    parsed = urlsplit(normalized)
    if parsed.hostname == "api.atlassian.com":
        return "https://api.atlassian.com", parsed.path.rstrip("/")
    return normalized, ""


class JiraAuthModeV1(StrEnum):
    BASIC_API_TOKEN = "basic_api_token"
    OAUTH_BEARER = "oauth_bearer"


class JiraCloudDiscoveryConfigV1(Contract):
    base_url: NonBlank
    site_url: NonBlank
    cloud_id: Annotated[
        str, Field(min_length=1, max_length=256, pattern=r"^[A-Za-z0-9-]+$")
    ] = "legacy-basic"
    account_email: Annotated[str, Field(pattern=r"^[^\s:@]+@[^\s:@]+$")] | None = None
    auth_mode: JiraAuthModeV1 = JiraAuthModeV1.BASIC_API_TOKEN
    http_limits: SourceHttpLimitsV1
    max_project_pages: Annotated[int, Field(ge=1, le=10_000)] = 100
    page_size: Annotated[int, Field(ge=1, le=100)] = 50

    @field_validator("site_url")
    @classmethod
    def site_is_jira_cloud(cls, value: str) -> str:
        return validate_jira_cloud_site_url(value)

    @model_validator(mode="after")
    def base_is_site_or_provider_free_loopback(self) -> "JiraCloudDiscoveryConfigV1":
        validate_jira_cloud_discovery_base_url(
            self.base_url, site_url=self.site_url, cloud_id=self.cloud_id
        )
        if self.auth_mode is JiraAuthModeV1.BASIC_API_TOKEN and self.account_email is None:
            raise ValueError("Jira Basic compatibility mode requires an account email")
        return self


class JiraCloudDiscoveredProjectV1(Contract):
    project_id: JiraProjectId
    project_key: NonBlank
    display_name: NonBlank
    project_type: NonBlank


class JiraCloudDiscoveryResultV1(Contract):
    site_url: NonBlank
    cloud_id: NonBlank = "legacy-basic"
    account_id: NonBlank
    account_display_name: NonBlank
    account_email_digest: Sha256Hex | None = None
    projects: tuple[JiraCloudDiscoveredProjectV1, ...]

    @field_validator("site_url")
    @classmethod
    def site_is_jira_cloud(cls, value: str) -> str:
        return validate_jira_cloud_site_url(value)


class JiraCloudTrialInstallationConfigV1(Contract):
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: NonBlank
    installation_generation: PositiveInteger
    enabled: bool = False
    site_url: NonBlank
    cloud_id: NonBlank = "legacy-basic"
    account_email: Annotated[str, Field(pattern=r"^[^\s:@]+@[^\s:@]+$")] | None = None
    auth_mode: JiraAuthModeV1 = JiraAuthModeV1.BASIC_API_TOKEN
    expected_account_id: NonBlank
    credential_reference: EnvironmentSecretReferenceV1
    allowed_project_ids: Annotated[frozenset[JiraProjectId], Field(min_length=1, max_length=10_000)]
    http_limits: SourceHttpLimitsV1

    @field_validator("site_url")
    @classmethod
    def site_is_jira_cloud(cls, value: str) -> str:
        return validate_jira_cloud_site_url(value)

    @field_validator(
        "tenant_id", "source_instance_id", "connector_installation_id", "expected_account_id"
    )
    @classmethod
    def normalize_identity(cls, value: str) -> str:
        normalized = unicodedata.normalize("NFC", value)
        if not normalized.strip():
            raise ValueError("Jira Cloud identity cannot be blank")
        return normalized


class JiraCloudCaptureLimitsV1(Contract):
    page_size: Annotated[int, Field(ge=1, le=100)] = 100
    acquisition_workers: Annotated[int, Field(ge=1, le=32)] = 8
    max_issue_pages_per_project: Annotated[int, Field(ge=1, le=100_000)] = 10_000
    max_comment_pages_per_issue: Annotated[int, Field(ge=1, le=100_000)] = 10_000
    max_issues: Annotated[int, Field(ge=1, le=10_000_000)] = 1_000_000
    max_comments: Annotated[int, Field(ge=1, le=20_000_000)] = 5_000_000
    max_requests: Annotated[int, Field(ge=1, le=20_000_000)] = 10_000_000
    max_issue_description_characters: Annotated[int, Field(ge=1, le=10_000_000)] = 1_000_000
    max_comment_characters: Annotated[int, Field(ge=1, le=10_000_000)] = 1_000_000


class JiraCloudCaptureSummaryV1(Contract):
    issue_pages: Annotated[int, Field(ge=0)]
    comment_pages: Annotated[int, Field(ge=0)]
    issue_count: Annotated[int, Field(ge=0)]
    comment_count: Annotated[int, Field(ge=0)]


class JiraNormalizationSummaryV2(Contract):
    schema_version: Literal["jira-normalization-summary-v2"] = "jira-normalization-summary-v2"
    staged: Annotated[int, Field(ge=0)]
    duplicates: Annotated[int, Field(ge=0)]
    skip_reasons: tuple[str, ...]
    truncation_reasons: tuple[str, ...]


class JiraSecretReferenceV1(Contract):
    """External secret location; never the secret value."""

    secret_name: Annotated[str, Field(pattern=r"^[a-z0-9](?:[-a-z0-9.]{0,61}[a-z0-9])?$")]
    secret_key: Annotated[str, Field(pattern=r"^[A-Za-z0-9._-]{1,128}$")]


class JiraRuntimeCredentialV1(Contract):
    """Resolved only at runtime; Pydantic redacts it from repr and JSON."""

    secret: SecretStr


class JiraAcquisitionLimitsV1(Contract):
    page_size: Annotated[int, Field(ge=1, le=100)] = 50
    max_pages: Annotated[int, Field(ge=1, le=100)] = 20
    max_issues: Annotated[int, Field(ge=1, le=5000)] = 500
    request_timeout_seconds: Annotated[int, Field(ge=1, le=30)] = 10
    max_attempts: Annotated[int, Field(ge=1, le=5)] = 3
    max_retry_after_seconds: Annotated[int, Field(ge=0, le=60)] = 30
    max_response_bytes: Annotated[int, Field(ge=1024, le=16_777_216)] = 4_194_304
    max_backfill_age: Annotated[timedelta, Field(gt=timedelta(0), le=timedelta(days=365))] = (
        timedelta(days=90)
    )


class JiraInstallationConfigV1(Contract):
    """Jira acquisition authority for either local qualification or Jira Cloud OAuth."""

    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: NonBlank
    installation_generation: PositiveInteger
    enabled: bool = False
    base_url: NonBlank
    cloud_id: Annotated[
        str, Field(min_length=1, max_length=256, pattern=r"^[A-Za-z0-9-]+$")
    ] = "legacy-basic"
    account_email: Annotated[str, Field(pattern=r"^[^\s:@]+@[^\s:@]+$")] | None = None
    auth_mode: JiraAuthModeV1
    credential_reference: JiraSecretReferenceV1
    allowed_project_ids: Annotated[
        frozenset[JiraProjectId], Field(min_length=1, max_length=10_000)
    ]
    limits: JiraAcquisitionLimitsV1

    @field_validator("tenant_id", "source_instance_id", "connector_installation_id")
    @classmethod
    def normalize_identity(cls, value: str) -> str:
        normalized = unicodedata.normalize("NFC", value)
        if not normalized.strip():
            raise ValueError("identity cannot be blank")
        return normalized

    @model_validator(mode="after")
    def provider_authority_is_exact(self) -> "JiraInstallationConfigV1":
        value = self.base_url
        parsed = urlsplit(value)
        if (
            parsed.scheme not in {"http", "https"}
            or not parsed.hostname
            or parsed.username is not None
            or parsed.password is not None
            or parsed.query
            or parsed.fragment
            or parsed.path not in {"", "/"}
        ):
            raise ValueError("Jira base URL must be an unambiguous HTTP(S) origin")
        if parsed.hostname == "api.atlassian.com":
            if (
                parsed.scheme != "https"
                or parsed.port is not None
                or self.auth_mode is not JiraAuthModeV1.OAUTH_BEARER
                or self.cloud_id == "legacy-basic"
            ):
                raise ValueError(
                    "Jira Cloud acquisition requires OAuth and an explicit cloud ID"
                )
            return self
        if parsed.port is None:
            raise ValueError("local Jira base URL must include an explicit port")
        try:
            address = ipaddress.ip_address(parsed.hostname)
        except ValueError as error:
            raise ValueError("local Jira base URL must use a literal loopback IP") from error
        if not address.is_loopback:
            raise ValueError("local Jira base URL must use a loopback address")
        return self

    def provider_path(self, path: str) -> str:
        if not path.startswith("/"):
            raise ValueError("Jira provider path must be absolute")
        if urlsplit(self.base_url).hostname == "api.atlassian.com":
            return f"/ex/jira/{self.cloud_id}{path}"
        return path

    def validate_backfill_start(self, value: datetime, *, now: datetime) -> datetime:
        if value.tzinfo is None or now.tzinfo is None:
            raise ValueError("backfill timestamps must be timezone-aware")
        if value > now:
            raise ValueError("backfill start cannot be in the future")
        if now - value > self.limits.max_backfill_age:
            raise ValueError("backfill bound exceeded")
        return value


class JiraIssueV1(Contract):
    issue_id: NonBlank
    issue_key: NonBlank
    project_id: JiraProjectId
    created_at: AwareDatetime
    updated_at: AwareDatetime
    raw_issue_json: bytes


class JiraSearchPageV1(Contract):
    installation_generation: PositiveInteger
    request_cursor: NonBlank | None
    next_page_token: NonBlank | None
    is_last: bool
    issues: tuple[JiraIssueV1, ...]
    raw_response: bytes
    raw_digest: Sha256Hex

    @model_validator(mode="after")
    def pagination_is_consistent(self) -> "JiraSearchPageV1":
        if self.is_last and self.next_page_token is not None:
            raise ValueError("last Jira page cannot contain a next-page token")
        if not self.is_last and self.next_page_token is None:
            raise ValueError("non-final Jira page requires a next-page token")
        return self


class JiraDiagnosticV1(Contract):
    enabled: bool
    installation_generation: PositiveInteger
    request_count: Annotated[int, Field(ge=0)]
    retry_count: Annotated[int, Field(ge=0)]
    last_status_code: int | None
    last_error_kind: str | None


class JiraLeaseV1(Contract):
    owner_id: NonBlank
    token: Annotated[str, Field(pattern=r"^[a-f0-9]{32}$")]
    installation_generation: PositiveInteger
    expires_at: AwareDatetime


class JiraCheckpointV1(Contract):
    installation_generation: PositiveInteger
    next_page_token: NonBlank | None
    page_ordinal: Annotated[int, Field(ge=0)]
    cycle_complete: bool
    last_page_digest: Sha256Hex | None


class JiraSyntheticCaptureAcknowledgementV1(Contract):
    """Process-local test acknowledgment. It is not durable S3 or Kafka custody."""

    page_digest: Sha256Hex
