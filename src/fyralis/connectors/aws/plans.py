from __future__ import annotations

import shlex
from datetime import datetime

from pydantic import JsonValue

from fyralis.connectors.mcp import McpIngestionError, McpToolCallPlanV1, mcp_capture_id_v1

from .types import AWS_CALL_TOOL, AwsMcpAuthorityV1, AwsOperation, AwsSelectedStackV1


def aws_mcp_call_plan_v1(
    authority: AwsMcpAuthorityV1,
    operation: AwsOperation,
    *,
    region: str,
    observed_at: datetime,
    stack_id: str | None = None,
    next_token: str | None = None,
) -> McpToolCallPlanV1:
    if region not in authority.regions:
        raise McpIngestionError("AWS call region is outside source authority")
    if operation is AwsOperation.GET_CALLER_IDENTITY:
        if stack_id is not None or next_token is not None:
            raise McpIngestionError("AWS identity call does not accept stack or cursor input")
        service = "sts"
        verb = "get-caller-identity"
        resource_id = f"account/{authority.account_id}/region/{region}/identity"
    elif operation is AwsOperation.LIST_STACKS:
        if stack_id is not None:
            raise McpIngestionError("AWS stack listing does not accept a stack identity")
        service = "cloudformation"
        verb = "list-stacks"
        resource_id = f"account/{authority.account_id}/region/{region}/stacks"
    else:
        if stack_id is None:
            raise McpIngestionError("AWS stack operation requires an approved stack identity")
        stack = _selected_stack(authority, stack_id)
        if stack.region != region:
            raise McpIngestionError("AWS stack operation escaped its selected region")
        service = "cloudformation"
        verb = {
            AwsOperation.DESCRIBE_STACKS: "describe-stacks",
            AwsOperation.LIST_STACK_RESOURCES: "list-stack-resources",
            AwsOperation.DESCRIBE_STACK_EVENTS: "describe-stack-events",
        }[operation]
        resource_id = f"stack/{stack_id}/{operation.value}"

    tokens = ["aws", service, verb, "--region", region, "--output", "json", "--no-cli-pager"]
    if operation is AwsOperation.LIST_STACKS:
        tokens.extend(
            [
                "--stack-status-filter",
                *(status.value for status in authority.selected_stack_statuses),
                "--no-paginate",
            ]
        )
    elif operation not in {AwsOperation.GET_CALLER_IDENTITY}:
        tokens.extend(["--stack-name", stack_id or "", "--no-paginate"])
    if next_token is not None:
        if not next_token or any(character.isspace() for character in next_token):
            raise McpIngestionError("AWS pagination token is malformed")
        tokens.extend(["--next-token", next_token])
    arguments: dict[str, JsonValue] = {"cli_command": shlex.join(tokens)}
    plan = McpToolCallPlanV1(
        capture_id=mcp_capture_id_v1(
            authority.generic,
            resource_kind="aws_mcp_operation",
            resource_id=resource_id,
            tool_name=AWS_CALL_TOOL,
            arguments=arguments,
            observed_at=observed_at,
        ),
        resource_kind="aws_mcp_operation",
        resource_id=resource_id,
        raw_stream_name="fyralis.v1.raw.aws",
        tool_name=AWS_CALL_TOOL,
        arguments=arguments,
        observed_at=observed_at,
    )
    return plan


def validate_aws_mcp_call_plan_v1(
    authority: AwsMcpAuthorityV1, plan: McpToolCallPlanV1
) -> AwsOperation:
    if not authority.enabled:
        raise McpIngestionError("AWS MCP installation is disabled")
    if (
        plan.tool_name != AWS_CALL_TOOL
        or plan.raw_stream_name != "fyralis.v1.raw.aws"
        or plan.resource_kind != "aws_mcp_operation"
        or set(plan.arguments) != {"cli_command"}
    ):
        raise McpIngestionError("AWS MCP call plan is outside the exact read profile")
    command = plan.arguments.get("cli_command")
    if type(command) is not str:
        raise McpIngestionError("AWS MCP call command is malformed")
    try:
        tokens = shlex.split(command, posix=True)
    except ValueError as error:
        raise McpIngestionError("AWS MCP call command is malformed") from error
    if not tokens or shlex.join(tokens) != command:
        raise McpIngestionError("AWS MCP call command is not canonical")
    forbidden = {
        "--query",
        "--profile",
        "--endpoint-url",
        "--generate-cli-skeleton",
        "--cli-input-json",
        "--cli-input-yaml",
        "--role-arn",
    }
    if forbidden & set(tokens) or any(token.startswith("file://") for token in tokens):
        raise McpIngestionError("AWS MCP call contains forbidden CLI behavior")
    operation = _operation(tokens)
    region = _single_option(tokens, "--region")
    stack_id = _optional_single_option(tokens, "--stack-name")
    token = _optional_single_option(tokens, "--next-token")
    expected = aws_mcp_call_plan_v1(
        authority,
        operation,
        region=region,
        observed_at=plan.observed_at,
        stack_id=stack_id,
        next_token=token,
    )
    if expected != plan:
        raise McpIngestionError("AWS MCP call plan changed from its source-owned form")
    return operation


def _operation(tokens: list[str]) -> AwsOperation:
    if len(tokens) < 3 or tokens[0] != "aws":
        raise McpIngestionError("AWS MCP command is not an exact AWS read")
    pair = (tokens[1], tokens[2])
    operations = {
        ("sts", "get-caller-identity"): AwsOperation.GET_CALLER_IDENTITY,
        ("cloudformation", "list-stacks"): AwsOperation.LIST_STACKS,
        ("cloudformation", "describe-stacks"): AwsOperation.DESCRIBE_STACKS,
        ("cloudformation", "list-stack-resources"): AwsOperation.LIST_STACK_RESOURCES,
        ("cloudformation", "describe-stack-events"): AwsOperation.DESCRIBE_STACK_EVENTS,
    }
    try:
        return operations[pair]
    except KeyError as error:
        raise McpIngestionError("AWS MCP operation is outside the exact read allowlist") from error


def _single_option(tokens: list[str], name: str) -> str:
    value = _optional_single_option(tokens, name)
    if value is None:
        raise McpIngestionError("AWS MCP call omitted a source-owned argument")
    return value


def _optional_single_option(tokens: list[str], name: str) -> str | None:
    positions = [position for position, value in enumerate(tokens) if value == name]
    if len(positions) > 1:
        raise McpIngestionError("AWS MCP call repeated a source-owned argument")
    if not positions:
        return None
    position = positions[0]
    if position + 1 >= len(tokens) or tokens[position + 1].startswith("--"):
        raise McpIngestionError("AWS MCP call has a malformed source-owned argument")
    return tokens[position + 1]


def _selected_stack(authority: AwsMcpAuthorityV1, stack_id: str) -> AwsSelectedStackV1:
    try:
        return authority.stack(stack_id)
    except ValueError as error:
        raise McpIngestionError("AWS stack is outside source authority") from error
