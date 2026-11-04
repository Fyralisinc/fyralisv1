from __future__ import annotations

import re
from enum import StrEnum
from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import AwareDatetime, Field, JsonValue, field_validator, model_validator

from fyralis.connectors.mcp import McpInstallationAuthorityV1
from fyralis.foundation import Contract

NonBlank = Annotated[str, Field(min_length=1, max_length=1024, pattern=r"\S")]
Sha256Hex = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
AwsAccountId = Annotated[str, Field(pattern=r"^[0-9]{12}$")]
AwsRegion = Annotated[str, Field(pattern=r"^[a-z]{2}(?:-gov)?-[a-z]+-[1-9][0-9]*$")]
AwsProfile = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$")]

AWS_RUN_SCRIPT_TOOL = "aws___run_script"
AWS_GET_TASKS_TOOL = "aws___get_tasks"
AWS_READ_TOOLS = (AWS_GET_TASKS_TOOL, AWS_RUN_SCRIPT_TOOL)
AWS_COVERAGE_GAPS = (
    "IAM and service enablement bound every collector; absence is not deletion evidence",
    "the managed run_script service auto-pagination ceiling can truncate provider inventories",
    "identifier-dependent APIs require a reviewed fixed collector before they are source-complete",
    "secret values, decrypted parameters, credentials, object bodies, rows, snapshots and layers "
    "are excluded",
    "new AWS services and read schemas are not admitted until the source-owned manifest is revised",
)
AWS_PROVIDER_CAP_GAPS = (
    "run_script auto-pagination has a provider-managed ceiling that is not exposed in the MCP "
    "result contract",
    "the fixed collector manifest cannot enumerate identifier-dependent child APIs that it does "
    "not call",
)
AWS_RETENTION_GAPS = (
    "collectors produce current snapshots; historical retention is only visible where a fixed "
    "AWS operation returns it",
    "no collector proves complete configuration, event, metric, log, cost, or deletion history",
)

_TASK_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,255}$")


class AwsScopeV2(StrEnum):
    GLOBAL = "global"
    REGIONAL = "regional"


class AwsDispositionV2(StrEnum):
    OBSERVED = "observed"
    EXCLUDED = "excluded"
    INACCESSIBLE = "inaccessible"
    UNSUPPORTED = "unsupported"


class AwsAccountProfileV2(Contract):
    profile_name: AwsProfile
    account_id: AwsAccountId
    excluded_regions: tuple[AwsRegion, ...] = ()
    excluded_collectors: tuple[NonBlank, ...] = ()
    excluded_services: tuple[NonBlank, ...] = ()

    @field_validator("excluded_regions", "excluded_collectors", "excluded_services")
    @classmethod
    def exclusions_are_unique_sorted(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        if len(values) != len(set(values)):
            raise ValueError("AWS exclusions must be unique")
        return tuple(sorted(values))


class AwsMcpAuthorityV2(Contract):
    generic: McpInstallationAuthorityV1
    accounts: Annotated[tuple[AwsAccountProfileV2, ...], Field(min_length=1, max_length=32)]
    required_compartments: frozenset[NonBlank]
    max_regions_per_account: Annotated[int, Field(ge=1, le=40)] = 40
    max_exchanges: Annotated[int, Field(ge=1, le=10_000)] = 5_000
    max_items: Annotated[int, Field(ge=1, le=1_000_000)] = 250_000
    max_task_polls: Annotated[int, Field(ge=1, le=100)] = 20
    maximum_result_bytes: Annotated[int, Field(ge=1, le=64 * 1024 * 1024)] = 8 * 1024 * 1024
    maximum_total_result_bytes: Annotated[int, Field(ge=1, le=1024 * 1024 * 1024)] = (
        256 * 1024 * 1024
    )

    @field_validator("accounts")
    @classmethod
    def accounts_are_unique_sorted(
        cls, values: tuple[AwsAccountProfileV2, ...]
    ) -> tuple[AwsAccountProfileV2, ...]:
        keys = [(value.profile_name, value.account_id) for value in values]
        if len(keys) != len(set(keys)):
            raise ValueError("AWS profile/account authorities must be unique")
        if len({value.profile_name for value in values}) != len(values):
            raise ValueError("each AWS proxy profile must map to exactly one account")
        if len({value.account_id for value in values}) != len(values):
            raise ValueError("each AWS account must map to exactly one proxy profile")
        return tuple(sorted(values, key=lambda value: (value.profile_name, value.account_id)))

    @model_validator(mode="after")
    def authority_is_current_and_profile_pinned(self) -> AwsMcpAuthorityV2:
        generic = self.generic
        if generic.source_type != "aws":
            raise ValueError("AWS MCP authority requires the AWS source type")
        if generic.allowed_tool_names != AWS_READ_TOOLS:
            raise ValueError("AWS MCP authority requires only current run-script/task tools")
        if generic.expected_tool_profile_digest is None:
            raise ValueError("AWS MCP authority requires a pinned selected-tool profile")
        parsed = urlsplit(generic.server_url)
        if (
            parsed.scheme != "https"
            or parsed.hostname is None
            or not parsed.hostname.startswith("aws-mcp.")
            or not parsed.hostname.endswith(".api.aws")
            or parsed.path != "/mcp"
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError("AWS MCP authority requires an approved managed regional endpoint")
        endpoint_region = parsed.hostname.removeprefix("aws-mcp.").removesuffix(".api.aws")
        if not re.fullmatch(r"[a-z]{2}(?:-gov)?-[a-z]+-[1-9][0-9]*", endpoint_region):
            raise ValueError("AWS MCP endpoint region is malformed")
        return self

    @property
    def enabled(self) -> bool:
        return self.generic.enabled

    @property
    def endpoint_region(self) -> str:
        hostname = urlsplit(self.generic.server_url).hostname
        assert hostname is not None
        return hostname.removeprefix("aws-mcp.").removesuffix(".api.aws")

    def account(self, profile_name: str, account_id: str | None = None) -> AwsAccountProfileV2:
        matches = [value for value in self.accounts if value.profile_name == profile_name]
        if account_id is not None:
            matches = [value for value in matches if value.account_id == account_id]
        if len(matches) != 1:
            raise ValueError("AWS profile/account is outside source authority")
        return matches[0]


class AwsApiCallAuditV2(Contract):
    service_name: NonBlank
    operation_name: NonBlank
    region_name: AwsRegion


class AwsOperationResultV2(Contract):
    service_name: NonBlank
    operation_name: NonBlank
    region_name: AwsRegion
    status: Literal["ok", "access_denied", "unsupported"]
    data: dict[str, JsonValue] | None = None
    error_code: NonBlank | None = None

    @model_validator(mode="after")
    def success_and_error_fields_match(self) -> AwsOperationResultV2:
        if self.status == "ok" and (self.data is None or self.error_code is not None):
            raise ValueError("AWS successful operation requires data and no error code")
        if self.status != "ok" and (self.data is not None or self.error_code is None):
            raise ValueError("AWS terminal operation error requires only an error code")
        return self


class AwsCollectorReturnV2(Contract):
    schema_version: Literal["fyralis-aws-collector-v2"] = "fyralis-aws-collector-v2"
    profile_name: AwsProfile
    account_id: AwsAccountId
    collector_id: NonBlank
    region_name: AwsRegion
    results: tuple[AwsOperationResultV2, ...]

    @field_validator("results", mode="before")
    @classmethod
    def json_results_become_tuple(cls, values: object) -> object:
        return tuple(values) if type(values) is list else values


class AwsBootstrapReturnV2(Contract):
    schema_version: Literal["fyralis-aws-bootstrap-v2"] = "fyralis-aws-bootstrap-v2"
    profile_name: AwsProfile
    account_id: AwsAccountId
    enabled_regions: Annotated[tuple[AwsRegion, ...], Field(min_length=1)]

    @field_validator("enabled_regions", mode="before")
    @classmethod
    def json_regions_become_tuple(cls, values: object) -> object:
        return tuple(values) if type(values) is list else values

    @field_validator("enabled_regions")
    @classmethod
    def regions_are_unique_sorted(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        if len(values) != len(set(values)):
            raise ValueError("AWS bootstrap regions must be unique")
        return tuple(sorted(values))


class AwsObservationV2(Contract):
    schema_version: Literal["aws-mcp-observation-v2"] = "aws-mcp-observation-v2"
    profile_name: AwsProfile
    account_id: AwsAccountId
    collector_id: NonBlank
    region_name: AwsRegion
    service_name: NonBlank
    operation_name: NonBlank
    coverage_key: NonBlank
    source_item_key: NonBlank
    observed_at: AwareDatetime
    payload: dict[str, JsonValue]
    payload_digest: Sha256Hex


class AwsConfiguredCapsV2(Contract):
    max_regions_per_account: Annotated[int, Field(ge=1)]
    max_exchanges: Annotated[int, Field(ge=1)]
    max_items: Annotated[int, Field(ge=1)]
    max_task_polls: Annotated[int, Field(ge=1)]
    maximum_result_bytes: Annotated[int, Field(ge=1)]
    maximum_total_result_bytes: Annotated[int, Field(ge=1)]


class AwsTaskCompletionPollV2(Contract):
    task_id: NonBlank
    next_poll_iteration: Annotated[int, Field(ge=1)]
    recommended_wait_seconds: Annotated[int, Field(ge=0, le=300)]


class AwsCoverageReceiptV2(Contract):
    schema_version: Literal["aws-mcp-coverage-v2"] = "aws-mcp-coverage-v2"
    installation_generation: Annotated[int, Field(ge=1)]
    observed_at: AwareDatetime
    enabled_regions: tuple[tuple[AwsProfile, tuple[AwsRegion, ...]], ...]
    expected_keys: tuple[NonBlank, ...]
    observed_keys: tuple[NonBlank, ...]
    excluded_keys: tuple[NonBlank, ...]
    inaccessible_keys: tuple[NonBlank, ...]
    unsupported_keys: tuple[NonBlank, ...]
    exchange_digests: tuple[Sha256Hex, ...]
    captured_exchange_count: Annotated[int, Field(ge=1)]
    captured_bytes: Annotated[int, Field(ge=1)]
    capture_complete: bool
    task_completion_polls: tuple[AwsTaskCompletionPollV2, ...] = ()
    task_poll_wait_semantics: Literal["async_mcp_task_completion_not_source_refresh"] = (
        "async_mcp_task_completion_not_source_refresh"
    )
    configured_caps: AwsConfiguredCapsV2
    provider_inventory_complete: Literal[False] = False
    history_retention_complete: Literal[False] = False
    absence_is_deletion_evidence: Literal[False] = False
    provider_cap_gaps: tuple[NonBlank, ...] = AWS_PROVIDER_CAP_GAPS
    retention_gaps: tuple[NonBlank, ...] = AWS_RETENTION_GAPS
    coverage_gaps: tuple[NonBlank, ...] = AWS_COVERAGE_GAPS

    @model_validator(mode="after")
    def coverage_is_an_exact_partition(self) -> AwsCoverageReceiptV2:
        expected = set(self.expected_keys)
        raw_partitions = (
            self.observed_keys,
            self.excluded_keys,
            self.inaccessible_keys,
            self.unsupported_keys,
        )
        partitions = [set(values) for values in raw_partitions]
        if any(
            len(values) != len(raw) for values, raw in zip(partitions, raw_partitions, strict=True)
        ):
            raise ValueError("AWS coverage keys must be unique")
        if set().union(*partitions) != expected:
            raise ValueError("AWS coverage must classify every expected operation")
        if sum(len(values) for values in partitions) != len(expected):
            raise ValueError("AWS coverage partitions must be disjoint")
        if self.capture_complete is not True:
            raise ValueError("AWS completed coverage requires complete exact custody")
        if self.captured_exchange_count != len(self.exchange_digests):
            raise ValueError("AWS coverage exchange count changed from exact custody")
        return self


class AwsMcpRunV2(Contract):
    observations: tuple[AwsObservationV2, ...]
    coverage: AwsCoverageReceiptV2


def validate_aws_task_id_v2(value: str) -> str:
    if _TASK_ID.fullmatch(value) is None:
        raise ValueError("AWS MCP task identity is malformed")
    return value
