from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass

from pydantic import JsonValue, ValidationError

from fyralis.connectors.mcp import McpCapturedExchangeV1, McpIngestionError, McpToolCallPlanV1

from .collectors import aws_collector_v2, aws_coverage_key_v2
from .plans import aws_task_poll_plan_v2, validate_aws_run_script_plan_v2
from .types import (
    AWS_GET_TASKS_TOOL,
    AwsApiCallAuditV2,
    AwsBootstrapReturnV2,
    AwsCollectorReturnV2,
    AwsMcpAuthorityV2,
    AwsObservationV2,
    validate_aws_task_id_v2,
)


@dataclass(frozen=True)
class AwsPendingTaskV2:
    task_id: str
    recommended_wait_seconds: int


@dataclass(frozen=True)
class AwsCompletedResultV2:
    bootstrap: AwsBootstrapReturnV2 | None
    collector: AwsCollectorReturnV2 | None
    observations: tuple[AwsObservationV2, ...]
    dispositions: tuple[tuple[str, str], ...]
    item_count: int


AwsParsedResultV2 = AwsPendingTaskV2 | AwsCompletedResultV2


def parse_aws_mcp_result_v2(
    authority: AwsMcpAuthorityV2,
    source_plan: McpToolCallPlanV1,
    capture_plan: McpToolCallPlanV1,
    exchange: McpCapturedExchangeV1,
) -> AwsParsedResultV2:
    profile, collector_id, region = validate_aws_run_script_plan_v2(authority, source_plan)
    _validate_capture_plan(authority, profile.profile_name, capture_plan, source_plan)
    _validate_exchange(authority, capture_plan, exchange)
    if set(exchange.result) != {"isError", "structuredContent"}:
        raise McpIngestionError("AWS MCP result envelope changed shape")
    if exchange.result.get("isError") is not False:
        raise McpIngestionError("AWS MCP tool returned an error result")
    structured = exchange.result.get("structuredContent")
    if type(structured) is not dict:
        raise McpIngestionError("AWS MCP structured result is malformed")
    value = _task_value(capture_plan, structured)
    status = value.get("status")
    if status == "working":
        if set(value) != {"status", "task_id", "recommended_wait_seconds"}:
            raise McpIngestionError("AWS MCP working task changed shape")
        task_id = value.get("task_id")
        wait = value.get("recommended_wait_seconds")
        if type(task_id) is not str or type(wait) is not int or not 0 <= wait <= 300:
            raise McpIngestionError("AWS MCP working task is malformed")
        try:
            validate_aws_task_id_v2(task_id)
        except ValueError as error:
            raise McpIngestionError(str(error)) from error
        return AwsPendingTaskV2(task_id=task_id, recommended_wait_seconds=wait)
    if status != "success" or set(value) != {"status", "return_value", "api_calls"}:
        raise McpIngestionError("AWS MCP completed task changed shape")
    returned = value.get("return_value")
    audit = value.get("api_calls")
    if type(returned) is not dict or type(audit) is not list:
        raise McpIngestionError("AWS MCP completed task is malformed")
    calls = _audit(audit)
    _validate_audit(profile.excluded_services, collector_id, region, calls)
    if collector_id == "bootstrap":
        try:
            bootstrap = AwsBootstrapReturnV2.model_validate(returned)
        except ValidationError as error:
            raise McpIngestionError("AWS bootstrap result changed shape") from error
        if (
            bootstrap.profile_name != profile.profile_name
            or bootstrap.account_id != profile.account_id
        ):
            raise McpIngestionError("AWS bootstrap escaped profile/account authority")
        if len(bootstrap.enabled_regions) > authority.max_regions_per_account:
            raise McpIngestionError("AWS bootstrap exceeded its region ceiling")
        return AwsCompletedResultV2(
            bootstrap=bootstrap,
            collector=None,
            observations=(),
            dispositions=(),
            item_count=len(bootstrap.enabled_regions),
        )
    try:
        collector = AwsCollectorReturnV2.model_validate(returned)
    except ValidationError as error:
        raise McpIngestionError("AWS collector result changed shape") from error
    if (
        collector.profile_name != profile.profile_name
        or collector.account_id != profile.account_id
        or collector.collector_id != collector_id
        or collector.region_name != region
    ):
        raise McpIngestionError("AWS collector result escaped source authority")
    observations, dispositions, item_count = _collector_records(
        source_plan, collector, profile.excluded_services
    )
    return AwsCompletedResultV2(
        bootstrap=None,
        collector=collector,
        observations=observations,
        dispositions=dispositions,
        item_count=item_count,
    )


def _task_value(plan: McpToolCallPlanV1, structured: dict[str, JsonValue]) -> dict[str, JsonValue]:
    if plan.tool_name != AWS_GET_TASKS_TOOL:
        return structured
    if not set(structured) <= {"tasks", "recommended_wait_seconds"} or "tasks" not in structured:
        raise McpIngestionError("AWS task-poll result changed shape")
    tasks = structured.get("tasks")
    if type(tasks) is not list or len(tasks) != 1 or type(tasks[0]) is not dict:
        raise McpIngestionError("AWS task-poll result must contain exactly one task")
    task = dict(tasks[0])
    expected_ids = plan.arguments.get("task_ids")
    if (
        type(expected_ids) is not list
        or len(expected_ids) != 1
        or task.get("task_id") != expected_ids[0]
    ):
        raise McpIngestionError("AWS task-poll result changed task identity")
    task.pop("task_id", None)
    if task.get("status") == "working" and "recommended_wait_seconds" not in task:
        wait = structured.get("recommended_wait_seconds")
        if type(wait) is int:
            task["recommended_wait_seconds"] = wait
    return task


def _validate_capture_plan(
    authority: AwsMcpAuthorityV2,
    profile_name: str,
    capture_plan: McpToolCallPlanV1,
    source_plan: McpToolCallPlanV1,
) -> None:
    if capture_plan.tool_name != AWS_GET_TASKS_TOOL:
        if capture_plan != source_plan:
            raise McpIngestionError("AWS initial capture changed from its source plan")
        return
    task_ids = capture_plan.arguments.get("task_ids")
    poll = capture_plan.arguments.get("poll_iteration")
    profile_arg = capture_plan.arguments.get("aws_profile")
    if (
        type(task_ids) is not list
        or len(task_ids) != 1
        or type(task_ids[0]) is not str
        or type(poll) is not int
        or profile_arg != profile_name
    ):
        raise McpIngestionError("AWS task-poll plan is malformed")
    try:
        profile = authority.account(profile_name)
        expected = aws_task_poll_plan_v2(
            authority,
            profile,
            task_id=task_ids[0],
            poll_iteration=poll,
            observed_at=capture_plan.observed_at,
        )
    except (ValueError, McpIngestionError) as error:
        raise McpIngestionError("AWS task-poll plan escaped source authority") from error
    if expected != capture_plan:
        raise McpIngestionError("AWS task-poll plan changed from its source-owned form")


def _validate_exchange(
    authority: AwsMcpAuthorityV2,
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
        raise McpIngestionError("AWS MCP result escaped its exact authority and capture plan")


def _audit(values: list[JsonValue]) -> tuple[AwsApiCallAuditV2, ...]:
    calls: list[AwsApiCallAuditV2] = []
    for value in values:
        if type(value) is not dict:
            raise McpIngestionError("AWS MCP API-call audit contains a non-object")
        try:
            calls.append(AwsApiCallAuditV2.model_validate(value))
        except ValidationError as error:
            raise McpIngestionError("AWS MCP API-call audit changed shape") from error
    keys = [(call.service_name, call.operation_name, call.region_name) for call in calls]
    if len(keys) != len(set(keys)):
        raise McpIngestionError("AWS MCP API-call audit contains a duplicate")
    return tuple(calls)


def _validate_audit(
    excluded_services: tuple[str, ...],
    collector_id: str,
    region: str,
    calls: tuple[AwsApiCallAuditV2, ...],
) -> None:
    if collector_id == "bootstrap":
        expected = {("sts", "GetCallerIdentity", region), ("ec2", "DescribeRegions", region)}
    else:
        collector = aws_collector_v2(collector_id)
        expected = {
            (operation.service_name, operation.operation_name, region)
            for operation in collector.operations
            if operation.service_name not in excluded_services
        }
        expected.add(("sts", "GetCallerIdentity", region))
    actual = {(call.service_name, call.operation_name, call.region_name) for call in calls}
    if actual != expected:
        raise McpIngestionError("AWS MCP API-call audit differs from the fixed collector")


def _collector_records(
    plan: McpToolCallPlanV1,
    returned: AwsCollectorReturnV2,
    excluded_services: tuple[str, ...],
) -> tuple[tuple[AwsObservationV2, ...], tuple[tuple[str, str], ...], int]:
    manifest = aws_collector_v2(returned.collector_id)
    expected = {
        (item.service_name, item.operation_name)
        for item in manifest.operations
        if item.service_name not in excluded_services
    }
    results = {(item.service_name, item.operation_name): item for item in returned.results}
    if len(results) != len(returned.results) or set(results) != expected:
        raise McpIngestionError("AWS collector did not return every fixed operation exactly once")
    observations: list[AwsObservationV2] = []
    dispositions: list[tuple[str, str]] = []
    item_count = 0
    for operation in manifest.operations:
        if operation.service_name in excluded_services:
            continue
        result = results[(operation.service_name, operation.operation_name)]
        if result.region_name != returned.region_name:
            raise McpIngestionError("AWS collector operation escaped its planned region")
        coverage_key = aws_coverage_key_v2(
            profile_name=returned.profile_name,
            account_id=returned.account_id,
            collector_id=returned.collector_id,
            region_name=returned.region_name,
            service_name=result.service_name,
            operation_name=result.operation_name,
        )
        if result.status != "ok":
            dispositions.append((coverage_key, result.status))
            continue
        assert result.data is not None
        item_count += _item_count(result.data)
        payload_bytes = json.dumps(
            result.data, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        ).encode()
        source_item_key = (
            f"account/{returned.account_id}/region/{returned.region_name}/"
            f"service/{result.service_name}/operation/{result.operation_name}"
        )
        observations.append(
            AwsObservationV2(
                profile_name=returned.profile_name,
                account_id=returned.account_id,
                collector_id=returned.collector_id,
                region_name=returned.region_name,
                service_name=result.service_name,
                operation_name=result.operation_name,
                coverage_key=coverage_key,
                source_item_key=source_item_key,
                observed_at=plan.observed_at,
                payload=result.data,
                payload_digest=hashlib.sha256(payload_bytes).hexdigest(),
            )
        )
        dispositions.append((coverage_key, "observed"))
    return tuple(observations), tuple(dispositions), item_count


def _item_count(value: JsonValue) -> int:
    if type(value) is list:
        return len(value) + sum(_item_count(item) for item in value)
    if type(value) is dict:
        return sum(_item_count(item) for item in value.values())
    return 0
