from __future__ import annotations

import hashlib
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import datetime

from fyralis.connectors.mcp import (
    McpCapturedExchangeV1,
    McpIngestionError,
    McpIngestionReceiptV1,
    McpToolCallPlanV1,
)

from .collectors import AWS_COLLECTORS, AwsCollectorV2, aws_coverage_key_v2
from .plans import aws_bootstrap_plan_v2, aws_collector_plan_v2, aws_task_poll_plan_v2
from .results import (
    AwsCompletedResultV2,
    AwsPendingTaskV2,
    parse_aws_mcp_result_v2,
)
from .types import (
    AwsAccountProfileV2,
    AwsConfiguredCapsV2,
    AwsCoverageReceiptV2,
    AwsMcpAuthorityV2,
    AwsMcpRunV2,
    AwsObservationV2,
    AwsTaskCompletionPollV2,
)

AwsCustodiedCall = Callable[
    [McpToolCallPlanV1],
    Awaitable[tuple[McpCapturedExchangeV1, McpIngestionReceiptV1]],
]


@dataclass
class _RunState:
    exchange_digests: list[str] = field(default_factory=list)
    captured_bytes: int = 0
    item_count: int = 0
    task_completion_polls: list[AwsTaskCompletionPollV2] = field(default_factory=list)


async def collect_aws_mcp_v2(
    authority: AwsMcpAuthorityV2,
    *,
    observed_at: datetime,
    capture: AwsCustodiedCall,
) -> AwsMcpRunV2:
    if not authority.enabled:
        raise McpIngestionError("AWS MCP installation is disabled")
    state = _RunState()
    observations: list[AwsObservationV2] = []
    expected: set[str] = set()
    dispositions: dict[str, str] = {}
    enabled_regions: list[tuple[str, tuple[str, ...]]] = []

    for profile in authority.accounts:
        bootstrap_plan = aws_bootstrap_plan_v2(authority, profile, observed_at=observed_at)
        bootstrap_result = await _capture_to_completion(
            authority, profile, bootstrap_plan, capture=capture, state=state
        )
        if bootstrap_result.bootstrap is None:
            raise McpIngestionError("AWS bootstrap did not return region authority")
        regions = bootstrap_result.bootstrap.enabled_regions
        enabled_regions.append((profile.profile_name, regions))
        state.item_count += bootstrap_result.item_count
        _check_item_bound(authority, state)

        for collector in AWS_COLLECTORS:
            collector_regions = (
                (authority.endpoint_region,) if collector.scope.value == "global" else regions
            )
            for region in collector_regions:
                active_operations = []
                for operation in collector.operations:
                    key = aws_coverage_key_v2(
                        profile_name=profile.profile_name,
                        account_id=profile.account_id,
                        collector_id=collector.collector_id,
                        region_name=region,
                        service_name=operation.service_name,
                        operation_name=operation.operation_name,
                    )
                    if key in expected:
                        raise McpIngestionError("AWS coverage manifest produced a duplicate key")
                    expected.add(key)
                    if (
                        collector.collector_id in profile.excluded_collectors
                        or (
                            collector.scope.value == "regional"
                            and region in profile.excluded_regions
                        )
                        or operation.service_name in profile.excluded_services
                    ):
                        dispositions[key] = "excluded"
                    else:
                        active_operations.append(operation)
                if not active_operations:
                    continue
                result = await _collect_collector(
                    authority,
                    profile,
                    collector,
                    region=region,
                    observed_at=observed_at,
                    capture=capture,
                    state=state,
                )
                observations.extend(result.observations)
                state.item_count += result.item_count
                _check_item_bound(authority, state)
                for key, status in result.dispositions:
                    mapped = {
                        "observed": "observed",
                        "access_denied": "inaccessible",
                        "unsupported": "unsupported",
                    }[status]
                    if key in dispositions:
                        raise McpIngestionError("AWS collector repeated a coverage disposition")
                    dispositions[key] = mapped

    if set(dispositions) != expected:
        raise McpIngestionError("AWS run did not classify every expected operation")
    observed_keys = tuple(sorted(key for key, value in dispositions.items() if value == "observed"))
    if {item.coverage_key for item in observations} != set(observed_keys):
        raise McpIngestionError("AWS observations changed from terminal coverage")
    coverage = AwsCoverageReceiptV2(
        installation_generation=authority.generic.installation_generation,
        observed_at=observed_at,
        enabled_regions=tuple(enabled_regions),
        expected_keys=tuple(sorted(expected)),
        observed_keys=observed_keys,
        excluded_keys=tuple(
            sorted(key for key, value in dispositions.items() if value == "excluded")
        ),
        inaccessible_keys=tuple(
            sorted(key for key, value in dispositions.items() if value == "inaccessible")
        ),
        unsupported_keys=tuple(
            sorted(key for key, value in dispositions.items() if value == "unsupported")
        ),
        exchange_digests=tuple(state.exchange_digests),
        captured_exchange_count=len(state.exchange_digests),
        captured_bytes=state.captured_bytes,
        capture_complete=True,
        task_completion_polls=tuple(state.task_completion_polls),
        configured_caps=AwsConfiguredCapsV2(
            max_regions_per_account=authority.max_regions_per_account,
            max_exchanges=authority.max_exchanges,
            max_items=authority.max_items,
            max_task_polls=authority.max_task_polls,
            maximum_result_bytes=authority.maximum_result_bytes,
            maximum_total_result_bytes=authority.maximum_total_result_bytes,
        ),
    )
    return AwsMcpRunV2(
        observations=tuple(sorted(observations, key=lambda item: item.coverage_key)),
        coverage=coverage,
    )


async def _collect_collector(
    authority: AwsMcpAuthorityV2,
    profile: AwsAccountProfileV2,
    collector: AwsCollectorV2,
    *,
    region: str,
    observed_at: datetime,
    capture: AwsCustodiedCall,
    state: _RunState,
) -> AwsCompletedResultV2:
    plan = aws_collector_plan_v2(
        authority,
        profile,
        collector,
        region=region,
        observed_at=observed_at,
    )
    result = await _capture_to_completion(authority, profile, plan, capture=capture, state=state)
    if result.collector is None:
        raise McpIngestionError("AWS collector returned bootstrap data")
    return result


async def _capture_to_completion(
    authority: AwsMcpAuthorityV2,
    profile: AwsAccountProfileV2,
    source_plan: McpToolCallPlanV1,
    *,
    capture: AwsCustodiedCall,
    state: _RunState,
) -> AwsCompletedResultV2:
    capture_plan = source_plan
    task_id: str | None = None
    for poll_iteration in range(0, authority.max_task_polls + 1):
        exchange, receipt = await _capture_one(
            authority, capture_plan, capture=capture, state=state
        )
        parsed = parse_aws_mcp_result_v2(authority, source_plan, capture_plan, exchange)
        if isinstance(parsed, AwsCompletedResultV2):
            return parsed
        assert isinstance(parsed, AwsPendingTaskV2)
        state.task_completion_polls.append(
            AwsTaskCompletionPollV2(
                task_id=parsed.task_id,
                next_poll_iteration=poll_iteration + 1,
                recommended_wait_seconds=parsed.recommended_wait_seconds,
            )
        )
        if task_id is None:
            task_id = parsed.task_id
        elif parsed.task_id != task_id:
            raise McpIngestionError("AWS MCP task identity changed while polling")
        if poll_iteration >= authority.max_task_polls:
            raise McpIngestionError("AWS MCP task exceeded its poll ceiling")
        capture_plan = aws_task_poll_plan_v2(
            authority,
            profile,
            task_id=task_id,
            poll_iteration=poll_iteration + 1,
            observed_at=source_plan.observed_at,
        )
        del receipt
    raise AssertionError("AWS task polling loop did not terminate")


async def _capture_one(
    authority: AwsMcpAuthorityV2,
    plan: McpToolCallPlanV1,
    *,
    capture: AwsCustodiedCall,
    state: _RunState,
) -> tuple[McpCapturedExchangeV1, McpIngestionReceiptV1]:
    if len(state.exchange_digests) >= authority.max_exchanges:
        raise McpIngestionError("AWS MCP run exceeded its exchange ceiling")
    exchange, receipt = await capture(plan)
    serialized = exchange.serialize()
    size = len(serialized)
    if size > authority.maximum_result_bytes:
        raise McpIngestionError("AWS MCP exchange exceeded its byte ceiling")
    if state.captured_bytes + size > authority.maximum_total_result_bytes:
        raise McpIngestionError("AWS MCP run exceeded its aggregate byte ceiling")
    _receipt_matches_custody(plan, exchange, receipt)
    state.exchange_digests.append(receipt.exchange_digest)
    state.captured_bytes += size
    return exchange, receipt


def _check_item_bound(authority: AwsMcpAuthorityV2, state: _RunState) -> None:
    if state.item_count > authority.max_items:
        raise McpIngestionError("AWS MCP run exceeded its item ceiling")


def _receipt_matches_custody(
    plan: McpToolCallPlanV1,
    exchange: McpCapturedExchangeV1,
    receipt: McpIngestionReceiptV1,
) -> None:
    serialized = exchange.serialize()
    digest = hashlib.sha256(serialized).hexdigest()
    if (
        receipt.capture_id != plan.capture_id
        or receipt.resource_kind != plan.resource_kind
        or receipt.resource_id != plan.resource_id
        or receipt.tool_name != plan.tool_name
        or receipt.profile_digest != exchange.tool_profile_digest
        or receipt.catalog_digest != exchange.tool_catalog_digest
        or receipt.observed_at != plan.observed_at
        or receipt.exchange_digest != digest
        or receipt.custody.object_receipt.content_digest != digest
        or receipt.custody.object_receipt.content_length != len(serialized)
    ):
        raise McpIngestionError("AWS MCP result was not exactly custodied before parsing")
