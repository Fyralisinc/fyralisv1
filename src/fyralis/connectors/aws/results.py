from __future__ import annotations

import hashlib
import json
from datetime import datetime
from typing import cast

from pydantic import JsonValue, TypeAdapter, ValidationError

from fyralis.connectors.mcp import McpCapturedExchangeV1, McpIngestionError, McpToolCallPlanV1

from .plans import validate_aws_mcp_call_plan_v1
from .types import (
    AwsMcpAuthorityV1,
    AwsNormalizedRecordV1,
    AwsOperation,
    AwsParsedPageV1,
    AwsRecordKind,
    AwsSelectedStackV1,
    AwsStackStatus,
)

_DATETIME = TypeAdapter(datetime)
_SUMMARY_FIELDS = {
    "StackId",
    "StackName",
    "TemplateDescription",
    "CreationTime",
    "LastUpdatedTime",
    "DeletionTime",
    "StackStatus",
    "StackStatusReason",
    "ParentId",
    "RootId",
    "DriftInformation",
}
_STACK_FIELDS = _SUMMARY_FIELDS | {
    "Description",
    "Parameters",
    "RollbackConfiguration",
    "DisableRollback",
    "NotificationARNs",
    "TimeoutInMinutes",
    "Capabilities",
    "Outputs",
    "RoleARN",
    "Tags",
    "EnableTerminationProtection",
    "RetainExceptOnCreate",
    "DeletionMode",
    "DetailedStatus",
}
_RESOURCE_FIELDS = {
    "LogicalResourceId",
    "PhysicalResourceId",
    "ResourceType",
    "LastUpdatedTimestamp",
    "ResourceStatus",
    "ResourceStatusReason",
    "DriftInformation",
    "ModuleInfo",
}
_EVENT_FIELDS = {
    "StackId",
    "EventId",
    "StackName",
    "LogicalResourceId",
    "PhysicalResourceId",
    "ResourceType",
    "Timestamp",
    "ResourceStatus",
    "ResourceStatusReason",
    "ResourceProperties",
    "ClientRequestToken",
    "HookType",
    "HookStatus",
    "HookStatusReason",
    "HookInvocationPoint",
    "HookFailureMode",
    "DetailedStatus",
}


def parse_aws_mcp_page_v1(
    authority: AwsMcpAuthorityV1,
    plan: McpToolCallPlanV1,
    exchange: McpCapturedExchangeV1,
) -> AwsParsedPageV1:
    operation = validate_aws_mcp_call_plan_v1(authority, plan)
    _validate_exchange(authority, plan, exchange)
    if set(exchange.result) != {"isError", "structuredContent"}:
        raise McpIngestionError("AWS MCP result envelope changed shape")
    is_error = exchange.result.get("isError")
    structured = exchange.result.get("structuredContent")
    if type(is_error) is not bool or type(structured) is not dict:
        raise McpIngestionError("AWS MCP result envelope is malformed")
    if is_error:
        if structured != {"error": {"code": "AccessDeniedException"}}:
            raise McpIngestionError("AWS MCP operation failed")
        return AwsParsedPageV1(
            operation=operation,
            disposition="permission_narrowed",
        )

    region = _plan_region(plan)
    if operation is AwsOperation.GET_CALLER_IDENTITY:
        _identity(authority, structured)
        return AwsParsedPageV1(
            operation=operation,
            disposition="records",
            item_count=1,
        )
    if operation is AwsOperation.LIST_STACKS:
        items, token = _page(structured, "StackSummaries")
        for item in items:
            _stack_identity(authority, region, item, fields=_SUMMARY_FIELDS)
        return AwsParsedPageV1(
            operation=operation,
            disposition="records",
            next_token=token,
            item_count=len(items),
        )
    if operation is AwsOperation.DESCRIBE_STACKS:
        items, token = _page(structured, "Stacks")
        records = tuple(
            _stack_record(authority, region, item, exchange.observed_at) for item in items
        )
    elif operation is AwsOperation.LIST_STACK_RESOURCES:
        items, token = _page(structured, "StackResourceSummaries")
        stack = _stack_from_plan(authority, plan)
        records = tuple(
            _resource_record(authority, stack.stack_id, region, item, exchange.observed_at)
            for item in items
        )
    else:
        items, token = _page(structured, "StackEvents")
        stack = _stack_from_plan(authority, plan)
        records = tuple(
            _event_record(authority, stack.stack_id, region, item, exchange.observed_at)
            for item in items
        )
    return AwsParsedPageV1(
        operation=operation,
        disposition="records",
        records=records,
        next_token=token,
        item_count=len(items),
    )


def _validate_exchange(
    authority: AwsMcpAuthorityV1,
    plan: McpToolCallPlanV1,
    exchange: McpCapturedExchangeV1,
) -> None:
    generic = authority.generic
    expected = (
        generic.tenant_id,
        generic.source_instance_id,
        generic.connector_installation_id,
        generic.installation_generation,
        generic.source_type,
        generic.server_url,
        plan.resource_kind,
        plan.resource_id,
        plan.tool_name,
        plan.arguments,
        plan.observed_at,
        generic.expected_tool_profile_digest,
    )
    actual = (
        exchange.tenant_id,
        exchange.source_instance_id,
        exchange.connector_installation_id,
        exchange.installation_generation,
        exchange.source_type,
        exchange.server_url,
        exchange.resource_kind,
        exchange.resource_id,
        exchange.tool_definition.name,
        exchange.arguments,
        exchange.observed_at,
        exchange.tool_profile_digest,
    )
    if actual != expected:
        raise McpIngestionError("AWS MCP result escaped its exact authority and call plan")


def _identity(authority: AwsMcpAuthorityV1, value: dict[str, JsonValue]) -> None:
    if set(value) != {"Account", "Arn", "UserId"}:
        raise McpIngestionError("AWS caller identity changed shape")
    account = _text(value, "Account")
    arn = _text(value, "Arn")
    _text(value, "UserId")
    if account != authority.account_id or f":{authority.account_id}:" not in arn:
        raise McpIngestionError("AWS caller identity escaped the approved account")


def _page(
    value: dict[str, JsonValue], item_field: str
) -> tuple[tuple[dict[str, JsonValue], ...], str | None]:
    if not set(value) <= {item_field, "NextToken"} or item_field not in value:
        raise McpIngestionError("AWS operation result changed shape")
    raw_items = value.get(item_field)
    if type(raw_items) is not list:
        raise McpIngestionError("AWS operation result items are malformed")
    items: list[dict[str, JsonValue]] = []
    for raw in raw_items:
        if type(raw) is not dict:
            raise McpIngestionError("AWS operation result contains a non-object item")
        items.append(raw)
    token = value.get("NextToken")
    if token is not None and (type(token) is not str or not token or token.strip() != token):
        raise McpIngestionError("AWS operation returned a malformed pagination token")
    return tuple(items), token


def _stack_identity(
    authority: AwsMcpAuthorityV1,
    region: str,
    item: dict[str, JsonValue],
    *,
    fields: set[str],
) -> AwsSelectedStackV1:
    _exact_known_fields(item, fields, {"StackId", "StackName", "CreationTime", "StackStatus"})
    stack_id = _text(item, "StackId")
    stack_name = _text(item, "StackName")
    try:
        stack = authority.stack(stack_id)
    except ValueError as error:
        raise McpIngestionError("AWS result contains an unapproved stack identity") from error
    if stack.region != region or stack.stack_name != stack_name:
        raise McpIngestionError("AWS stack identity escaped its selected region or name")
    status = _text(item, "StackStatus")
    try:
        parsed_status = AwsStackStatus(status)
    except ValueError as error:
        raise McpIngestionError("AWS result contains an unknown stack status") from error
    if parsed_status not in authority.selected_stack_statuses:
        raise McpIngestionError("AWS result contains an unapproved stack status")
    _time(item, "CreationTime")
    for name in ("LastUpdatedTime", "DeletionTime"):
        if name in item:
            _time(item, name)
    return stack


def _stack_record(
    authority: AwsMcpAuthorityV1,
    region: str,
    item: dict[str, JsonValue],
    observed_at: datetime,
) -> AwsNormalizedRecordV1:
    stack = _stack_identity(authority, region, item, fields=_STACK_FIELDS)
    payload = dict(item)
    digest = _digest(payload)
    updated = _optional_time(item, "LastUpdatedTime") or _time(item, "CreationTime")
    status = _text(item, "StackStatus")
    return AwsNormalizedRecordV1(
        kind=AwsRecordKind.STACK_SNAPSHOT,
        account_id=authority.account_id,
        region=region,
        stack_id=stack.stack_id,
        stack_name=stack.stack_name,
        source_item_key=f"stack/{stack.stack_id}",
        revision_key=digest,
        observed_at=observed_at,
        source_created_at=_time(item, "CreationTime"),
        source_updated_at=updated,
        title=f"CloudFormation stack {stack.stack_name}",
        content=f"CloudFormation stack {stack.stack_name} is {status} in {region}.",
        payload=payload,
        payload_digest=digest,
    )


def _resource_record(
    authority: AwsMcpAuthorityV1,
    stack_id: str,
    region: str,
    item: dict[str, JsonValue],
    observed_at: datetime,
) -> AwsNormalizedRecordV1:
    _exact_known_fields(
        item,
        _RESOURCE_FIELDS,
        {"LogicalResourceId", "ResourceType", "LastUpdatedTimestamp", "ResourceStatus"},
    )
    stack = authority.stack(stack_id)
    logical_id = _text(item, "LogicalResourceId")
    if logical_id not in stack.resource_logical_ids:
        raise McpIngestionError("AWS result contains an unapproved resource identity")
    payload = dict(item)
    digest = _digest(payload)
    status = _text(item, "ResourceStatus")
    resource_type = _text(item, "ResourceType")
    updated = _time(item, "LastUpdatedTimestamp")
    return AwsNormalizedRecordV1(
        kind=AwsRecordKind.STACK_RESOURCE,
        account_id=authority.account_id,
        region=region,
        stack_id=stack.stack_id,
        stack_name=stack.stack_name,
        source_item_key=f"stack/{stack.stack_id}/resource/{logical_id}",
        revision_key=digest,
        observed_at=observed_at,
        source_updated_at=updated,
        title=f"CloudFormation resource {logical_id}",
        content=f"{resource_type} {logical_id} is {status} in stack {stack.stack_name}.",
        payload=payload,
        payload_digest=digest,
    )


def _event_record(
    authority: AwsMcpAuthorityV1,
    stack_id: str,
    region: str,
    item: dict[str, JsonValue],
    observed_at: datetime,
) -> AwsNormalizedRecordV1:
    _exact_known_fields(
        item,
        _EVENT_FIELDS,
        {
            "StackId",
            "EventId",
            "StackName",
            "LogicalResourceId",
            "ResourceType",
            "Timestamp",
            "ResourceStatus",
        },
    )
    stack = authority.stack(stack_id)
    if _text(item, "StackId") != stack.stack_id or _text(item, "StackName") != stack.stack_name:
        raise McpIngestionError("AWS stack event escaped its requested stack")
    logical_id = _text(item, "LogicalResourceId")
    if logical_id != stack.stack_name and logical_id not in stack.resource_logical_ids:
        raise McpIngestionError("AWS stack event contains an unapproved resource identity")
    event_id = _text(item, "EventId")
    resource_type = _text(item, "ResourceType")
    status = _text(item, "ResourceStatus")
    timestamp = _time(item, "Timestamp")
    payload = dict(item)
    digest = _digest(payload)
    return AwsNormalizedRecordV1(
        kind=AwsRecordKind.STACK_EVENT,
        account_id=authority.account_id,
        region=region,
        stack_id=stack.stack_id,
        stack_name=stack.stack_name,
        source_item_key=f"stack/{stack.stack_id}/event/{event_id}",
        revision_key=event_id,
        observed_at=observed_at,
        source_created_at=timestamp,
        source_updated_at=timestamp,
        title=f"CloudFormation event {event_id}",
        content=f"{resource_type} {logical_id} reported {status} in stack {stack.stack_name}.",
        payload=payload,
        payload_digest=digest,
    )


def _exact_known_fields(item: dict[str, JsonValue], allowed: set[str], required: set[str]) -> None:
    if not set(item) <= allowed or not required <= set(item):
        raise McpIngestionError("AWS operation item changed shape")


def _text(item: dict[str, JsonValue], name: str) -> str:
    value = item.get(name)
    if type(value) is not str or not value:
        raise McpIngestionError("AWS operation item contains a malformed field")
    return value


def _time(item: dict[str, JsonValue], name: str) -> datetime:
    value = item.get(name)
    if type(value) is not str:
        raise McpIngestionError("AWS operation item contains a malformed timestamp")
    try:
        parsed = _DATETIME.validate_python(value)
    except ValidationError as error:
        raise McpIngestionError("AWS operation item contains a malformed timestamp") from error
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise McpIngestionError("AWS operation item contains a naive timestamp")
    return parsed


def _optional_time(item: dict[str, JsonValue], name: str) -> datetime | None:
    return None if name not in item else _time(item, name)


def _plan_region(plan: McpToolCallPlanV1) -> str:
    command = cast(str, plan.arguments["cli_command"])
    tokens = command.split(" ")
    return tokens[tokens.index("--region") + 1]


def _stack_from_plan(authority: AwsMcpAuthorityV1, plan: McpToolCallPlanV1) -> AwsSelectedStackV1:
    command = cast(str, plan.arguments["cli_command"])
    tokens = command.split(" ")
    return authority.stack(tokens[tokens.index("--stack-name") + 1])


def _digest(value: object) -> str:
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest()
