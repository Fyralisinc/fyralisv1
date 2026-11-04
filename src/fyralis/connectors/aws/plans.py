# ruff: noqa: E501 -- fixed provider scripts remain byte-readable as executable Python

from __future__ import annotations

import json
from datetime import datetime

from pydantic import JsonValue

from fyralis.connectors.mcp import McpIngestionError, McpToolCallPlanV1, mcp_capture_id_v1

from .collectors import AwsCollectorV2, aws_collector_v2
from .types import (
    AWS_GET_TASKS_TOOL,
    AWS_RUN_SCRIPT_TOOL,
    AwsAccountProfileV2,
    AwsMcpAuthorityV2,
    validate_aws_task_id_v2,
)


def aws_bootstrap_script_v2(profile: AwsAccountProfileV2, endpoint_region: str) -> str:
    return _script(
        profile,
        collector_id="bootstrap",
        region=endpoint_region,
        calls=(("sts", "GetCallerIdentity", {}), ("ec2", "DescribeRegions", {"AllRegions": False})),
        bootstrap=True,
    )


def aws_collector_script_v2(
    profile: AwsAccountProfileV2,
    collector: AwsCollectorV2,
    *,
    region: str,
) -> str:
    calls = tuple(
        (item.service_name, item.operation_name, item.params) for item in collector.operations
    )
    return _script(profile, collector_id=collector.collector_id, region=region, calls=calls)


def aws_bootstrap_plan_v2(
    authority: AwsMcpAuthorityV2,
    profile: AwsAccountProfileV2,
    *,
    observed_at: datetime,
) -> McpToolCallPlanV1:
    return _run_script_plan(
        authority,
        profile,
        collector_id="bootstrap",
        region=authority.endpoint_region,
        script=aws_bootstrap_script_v2(profile, authority.endpoint_region),
        observed_at=observed_at,
    )


def aws_collector_plan_v2(
    authority: AwsMcpAuthorityV2,
    profile: AwsAccountProfileV2,
    collector: AwsCollectorV2,
    *,
    region: str,
    observed_at: datetime,
) -> McpToolCallPlanV1:
    if collector.scope.value == "global" and region != authority.endpoint_region:
        raise McpIngestionError("AWS global collector requires the managed endpoint region")
    if collector.scope.value == "regional" and region in profile.excluded_regions:
        raise McpIngestionError("AWS collector region is explicitly excluded")
    effective = AwsCollectorV2(
        collector.collector_id,
        collector.scope,
        tuple(
            operation
            for operation in collector.operations
            if operation.service_name not in profile.excluded_services
        ),
    )
    if not effective.operations:
        raise McpIngestionError("AWS collector has no operations after explicit exclusions")
    return _run_script_plan(
        authority,
        profile,
        collector_id=collector.collector_id,
        region=region,
        script=aws_collector_script_v2(profile, effective, region=region),
        observed_at=observed_at,
    )


def aws_task_poll_plan_v2(
    authority: AwsMcpAuthorityV2,
    profile: AwsAccountProfileV2,
    *,
    task_id: str,
    poll_iteration: int,
    observed_at: datetime,
) -> McpToolCallPlanV1:
    try:
        validate_aws_task_id_v2(task_id)
    except ValueError as error:
        raise McpIngestionError(str(error)) from error
    if poll_iteration < 1 or poll_iteration > authority.max_task_polls:
        raise McpIngestionError("AWS MCP task poll iteration escaped its bound")
    arguments: dict[str, JsonValue] = {
        "task_ids": [task_id],
        "poll_iteration": poll_iteration,
        "aws_profile": profile.profile_name,
    }
    resource_id = f"profile/{profile.profile_name}/account/{profile.account_id}/task/{task_id}/{poll_iteration}"
    return _plan(
        authority,
        resource_id=resource_id,
        resource_kind="aws_mcp_task_poll",
        tool_name=AWS_GET_TASKS_TOOL,
        arguments=arguments,
        observed_at=observed_at,
    )


def validate_aws_run_script_plan_v2(
    authority: AwsMcpAuthorityV2,
    plan: McpToolCallPlanV1,
) -> tuple[AwsAccountProfileV2, str, str]:
    if not authority.enabled:
        raise McpIngestionError("AWS MCP installation is disabled")
    if plan.tool_name != AWS_RUN_SCRIPT_TOOL or set(plan.arguments) != {"script", "aws_profile"}:
        raise McpIngestionError("AWS MCP plan is outside the fixed run-script profile")
    profile_name = plan.arguments.get("aws_profile")
    script = plan.arguments.get("script")
    if type(profile_name) is not str or type(script) is not str:
        raise McpIngestionError("AWS MCP run-script arguments are malformed")
    try:
        profile = authority.account(profile_name)
    except ValueError as error:
        raise McpIngestionError(str(error)) from error
    parts = plan.resource_id.split("/")
    if (
        len(parts) != 8
        or parts[0] != "profile"
        or parts[2] != "account"
        or parts[4] != "collector"
        or parts[6] != "region"
    ):
        raise McpIngestionError("AWS MCP collector resource identity is malformed")
    _, resource_profile, _, account_id, _, collector_id, _, region = parts
    if resource_profile != profile.profile_name or account_id != profile.account_id:
        raise McpIngestionError("AWS MCP plan escaped profile/account authority")
    if collector_id == "bootstrap":
        expected = aws_bootstrap_plan_v2(authority, profile, observed_at=plan.observed_at)
    else:
        collector = aws_collector_v2(collector_id)
        expected = aws_collector_plan_v2(
            authority, profile, collector, region=region, observed_at=plan.observed_at
        )
    if expected != plan:
        raise McpIngestionError("AWS MCP run-script plan changed from its source-owned form")
    return profile, collector_id, region


def _run_script_plan(
    authority: AwsMcpAuthorityV2,
    profile: AwsAccountProfileV2,
    *,
    collector_id: str,
    region: str,
    script: str,
    observed_at: datetime,
) -> McpToolCallPlanV1:
    arguments: dict[str, JsonValue] = {"script": script, "aws_profile": profile.profile_name}
    resource_id = f"profile/{profile.profile_name}/account/{profile.account_id}/collector/{collector_id}/region/{region}"
    return _plan(
        authority,
        resource_id=resource_id,
        resource_kind="aws_mcp_collector",
        tool_name=AWS_RUN_SCRIPT_TOOL,
        arguments=arguments,
        observed_at=observed_at,
    )


def _plan(
    authority: AwsMcpAuthorityV2,
    *,
    resource_id: str,
    resource_kind: str,
    tool_name: str,
    arguments: dict[str, JsonValue],
    observed_at: datetime,
) -> McpToolCallPlanV1:
    generic = authority.generic
    return McpToolCallPlanV1(
        capture_id=mcp_capture_id_v1(
            generic,
            resource_kind=resource_kind,
            resource_id=resource_id,
            tool_name=tool_name,
            arguments=arguments,
            observed_at=observed_at,
        ),
        resource_kind=resource_kind,
        resource_id=resource_id,
        raw_stream_name="fyralis.v1.raw.aws",
        tool_name=tool_name,
        arguments=arguments,
        observed_at=observed_at,
    )


def _script(
    profile: AwsAccountProfileV2,
    *,
    collector_id: str,
    region: str,
    calls: tuple[tuple[str, str, dict[str, JsonValue]], ...],
    bootstrap: bool = False,
) -> str:
    call_rows = json.dumps(calls, sort_keys=True, separators=(",", ":"))
    common = f"""calls = json.loads({json.dumps(call_rows)})
today = datetime.datetime.now(datetime.timezone.utc).date()
start_400_days = today - datetime.timedelta(days=400)
def expand(params):
    value = json.dumps(params)
    value = value.replace("$ACCOUNT_ID", {profile.account_id!r})
    value = value.replace("$TODAY", today.isoformat())
    value = value.replace("$START_400_DAYS", start_400_days.isoformat())
    return json.loads(value)
async def invoke(service_name, operation_name, params):
    try:
        value = await call_boto3(service_name=service_name, operation_name=operation_name, region_name={region!r}, params=expand(params))
        return {{"service_name": service_name, "operation_name": operation_name, "region_name": {region!r}, "status": "ok", "data": value}}
    except ClientError as error:
        code = str(error.response.get("Error", {{}}).get("Code", "ClientError"))
        if "AccessDenied" in code or code in {{"UnauthorizedOperation", "UnrecognizedClientException"}}:
            status = "access_denied"
        elif code in {{"UnknownOperationException", "UnsupportedOperation", "OptInRequired", "InvalidAction", "SubscriptionRequiredException"}}:
            status = "unsupported"
        else:
            raise
        return {{"service_name": service_name, "operation_name": operation_name, "region_name": {region!r}, "status": status, "error_code": code}}
values = await asyncio.gather(*[invoke(service, operation, params) for service, operation, params in calls])
"""
    if bootstrap:
        tail = f"""identity = values[0]
regions = values[1]
if identity["status"] != "ok" or regions["status"] != "ok":
    result = {{"schema_version": "fyralis-aws-bootstrap-v2", "profile_name": {profile.profile_name!r}, "account_id": {profile.account_id!r}, "enabled_regions": []}}
else:
    account_id = str(identity["data"]["Account"])
    enabled = sorted(item["RegionName"] for item in regions["data"]["Regions"] if item.get("OptInStatus") in (None, "opt-in-not-required", "opted-in"))
    result = {{"schema_version": "fyralis-aws-bootstrap-v2", "profile_name": {profile.profile_name!r}, "account_id": account_id, "enabled_regions": enabled}}
result"""
    else:
        tail = f"""identity = await call_boto3(service_name="sts", operation_name="GetCallerIdentity", region_name={region!r}, params={{}})
result = {{"schema_version": "fyralis-aws-collector-v2", "profile_name": {profile.profile_name!r}, "account_id": str(identity["Account"]), "collector_id": {collector_id!r}, "region_name": {region!r}, "results": values}}
result"""
    return common + tail
