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

AWS_CALL_TOOL = "aws___call_aws"
_STACK_ARN = re.compile(
    r"^arn:(?P<partition>aws(?:-us-gov|-cn)?):cloudformation:"
    r"(?P<region>[a-z0-9-]+):(?P<account>[0-9]{12}):stack/"
    r"(?P<name>[A-Za-z0-9-]{1,128})/[A-Za-z0-9-]+$"
)


class AwsOperation(StrEnum):
    GET_CALLER_IDENTITY = "GetCallerIdentity"
    LIST_STACKS = "ListStacks"
    DESCRIBE_STACKS = "DescribeStacks"
    LIST_STACK_RESOURCES = "ListStackResources"
    DESCRIBE_STACK_EVENTS = "DescribeStackEvents"


class AwsStackStatus(StrEnum):
    CREATE_IN_PROGRESS = "CREATE_IN_PROGRESS"
    CREATE_FAILED = "CREATE_FAILED"
    CREATE_COMPLETE = "CREATE_COMPLETE"
    ROLLBACK_IN_PROGRESS = "ROLLBACK_IN_PROGRESS"
    ROLLBACK_FAILED = "ROLLBACK_FAILED"
    ROLLBACK_COMPLETE = "ROLLBACK_COMPLETE"
    DELETE_IN_PROGRESS = "DELETE_IN_PROGRESS"
    DELETE_FAILED = "DELETE_FAILED"
    DELETE_COMPLETE = "DELETE_COMPLETE"
    UPDATE_IN_PROGRESS = "UPDATE_IN_PROGRESS"
    UPDATE_COMPLETE_CLEANUP_IN_PROGRESS = "UPDATE_COMPLETE_CLEANUP_IN_PROGRESS"
    UPDATE_COMPLETE = "UPDATE_COMPLETE"
    UPDATE_FAILED = "UPDATE_FAILED"
    UPDATE_ROLLBACK_IN_PROGRESS = "UPDATE_ROLLBACK_IN_PROGRESS"
    UPDATE_ROLLBACK_FAILED = "UPDATE_ROLLBACK_FAILED"
    UPDATE_ROLLBACK_COMPLETE_CLEANUP_IN_PROGRESS = "UPDATE_ROLLBACK_COMPLETE_CLEANUP_IN_PROGRESS"
    UPDATE_ROLLBACK_COMPLETE = "UPDATE_ROLLBACK_COMPLETE"
    REVIEW_IN_PROGRESS = "REVIEW_IN_PROGRESS"
    IMPORT_IN_PROGRESS = "IMPORT_IN_PROGRESS"
    IMPORT_COMPLETE = "IMPORT_COMPLETE"
    IMPORT_ROLLBACK_IN_PROGRESS = "IMPORT_ROLLBACK_IN_PROGRESS"
    IMPORT_ROLLBACK_FAILED = "IMPORT_ROLLBACK_FAILED"
    IMPORT_ROLLBACK_COMPLETE = "IMPORT_ROLLBACK_COMPLETE"


class AwsSelectedStackV1(Contract):
    stack_id: NonBlank
    stack_name: Annotated[str, Field(pattern=r"^[A-Za-z][A-Za-z0-9-]{0,127}$")]
    region: AwsRegion
    resource_logical_ids: tuple[Annotated[str, Field(pattern=r"^[A-Za-z0-9._-]{1,255}$")], ...]

    @field_validator("resource_logical_ids")
    @classmethod
    def resources_are_unique_and_sorted(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        if len(values) != len(set(values)):
            raise ValueError("AWS selected resource logical IDs must be unique")
        return tuple(sorted(values))

    @model_validator(mode="after")
    def arn_matches_selection(self) -> AwsSelectedStackV1:
        match = _STACK_ARN.fullmatch(self.stack_id)
        if match is None:
            raise ValueError("AWS selected stack requires a CloudFormation stack ARN")
        if match.group("region") != self.region or match.group("name") != self.stack_name:
            raise ValueError("AWS selected stack ARN does not match its region and name")
        return self

    @property
    def account_id(self) -> str:
        match = _STACK_ARN.fullmatch(self.stack_id)
        assert match is not None
        return match.group("account")


class AwsMcpAuthorityV1(Contract):
    generic: McpInstallationAuthorityV1
    account_id: AwsAccountId
    regions: Annotated[tuple[AwsRegion, ...], Field(min_length=1)]
    selected_stacks: Annotated[tuple[AwsSelectedStackV1, ...], Field(min_length=1)]
    selected_stack_statuses: Annotated[tuple[AwsStackStatus, ...], Field(min_length=1)]
    required_compartments: frozenset[NonBlank]
    max_calls: Annotated[int, Field(ge=1, le=100)] = 25
    max_items: Annotated[int, Field(ge=1, le=10_000)] = 2_000

    @field_validator("regions")
    @classmethod
    def regions_are_unique_and_sorted(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        if len(values) != len(set(values)):
            raise ValueError("AWS authority regions must be unique")
        return tuple(sorted(values))

    @field_validator("selected_stack_statuses")
    @classmethod
    def statuses_are_unique_and_sorted(
        cls, values: tuple[AwsStackStatus, ...]
    ) -> tuple[AwsStackStatus, ...]:
        if len(values) != len(set(values)):
            raise ValueError("AWS authority stack statuses must be unique")
        return tuple(sorted(values, key=lambda item: item.value))

    @model_validator(mode="after")
    def authority_is_exact_and_profile_pinned(self) -> AwsMcpAuthorityV1:
        generic = self.generic
        if generic.source_type != "aws":
            raise ValueError("AWS MCP authority requires the AWS source type")
        if generic.allowed_tool_names != (AWS_CALL_TOOL,):
            raise ValueError("AWS MCP authority permits only aws___call_aws")
        if generic.expected_tool_profile_digest is None:
            raise ValueError("AWS MCP authority requires a pinned selected-tool profile")
        parsed = urlsplit(generic.server_url)
        expected_hosts = {f"aws-mcp.{region}.api.aws" for region in self.regions}
        if (
            parsed.scheme != "https"
            or parsed.hostname not in expected_hosts
            or parsed.path != "/mcp"
            or parsed.query
        ):
            raise ValueError("AWS MCP authority requires an approved regional AWS endpoint")
        stack_keys = [(stack.region, stack.stack_id) for stack in self.selected_stacks]
        if len(stack_keys) != len(set(stack_keys)):
            raise ValueError("AWS selected stacks must be unique")
        if any(stack.region not in self.regions for stack in self.selected_stacks):
            raise ValueError("AWS selected stack escaped the approved regions")
        if any(stack.account_id != self.account_id for stack in self.selected_stacks):
            raise ValueError("AWS selected stack escaped the approved account")
        return self

    @property
    def enabled(self) -> bool:
        return self.generic.enabled

    def stack(self, stack_id: str) -> AwsSelectedStackV1:
        matches = [stack for stack in self.selected_stacks if stack.stack_id == stack_id]
        if len(matches) != 1:
            raise ValueError("AWS stack is outside source authority")
        return matches[0]


class AwsRecordKind(StrEnum):
    STACK_SNAPSHOT = "stack_snapshot"
    STACK_RESOURCE = "stack_resource"
    STACK_EVENT = "stack_event"


class AwsNormalizedRecordV1(Contract):
    schema_version: Literal["aws-mcp-normalized-record-v1"] = "aws-mcp-normalized-record-v1"
    kind: AwsRecordKind
    account_id: AwsAccountId
    region: AwsRegion
    stack_id: NonBlank
    stack_name: NonBlank
    source_item_key: NonBlank
    revision_key: NonBlank
    observed_at: AwareDatetime
    source_created_at: AwareDatetime | None = None
    source_updated_at: AwareDatetime | None = None
    title: NonBlank
    content: NonBlank
    payload: dict[str, JsonValue]
    payload_digest: Sha256Hex


class AwsParsedPageV1(Contract):
    operation: AwsOperation
    disposition: Literal["records", "permission_narrowed"]
    records: tuple[AwsNormalizedRecordV1, ...] = ()
    next_token: NonBlank | None = None
    item_count: Annotated[int, Field(ge=0)] = 0

    @model_validator(mode="after")
    def narrowing_has_no_semantic_output(self) -> AwsParsedPageV1:
        if self.disposition == "permission_narrowed" and (
            self.records or self.next_token or self.item_count
        ):
            raise ValueError("AWS permission narrowing cannot imply records or deletion")
        return self


class AwsMcpRunV1(Contract):
    operation: AwsOperation
    records: tuple[AwsNormalizedRecordV1, ...]
    exchange_digests: tuple[Sha256Hex, ...]
    permission_narrowed: bool = False

    @model_validator(mode="after")
    def narrowed_run_has_no_records(self) -> AwsMcpRunV1:
        if self.permission_narrowed and self.records:
            raise ValueError("AWS narrowed run cannot be treated as observed absence")
        return self
