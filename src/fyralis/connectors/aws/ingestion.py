from __future__ import annotations

import hashlib
from collections.abc import Awaitable, Callable
from datetime import datetime

from fyralis.connectors.mcp import (
    McpCapturedExchangeV1,
    McpIngestionError,
    McpIngestionReceiptV1,
    McpToolCallPlanV1,
)

from .plans import aws_mcp_call_plan_v1
from .results import parse_aws_mcp_page_v1
from .types import AwsMcpAuthorityV1, AwsMcpRunV1, AwsNormalizedRecordV1, AwsOperation

AwsCustodiedCall = Callable[
    [McpToolCallPlanV1],
    Awaitable[tuple[McpCapturedExchangeV1, McpIngestionReceiptV1]],
]


async def collect_aws_mcp_operation_v1(
    authority: AwsMcpAuthorityV1,
    operation: AwsOperation,
    *,
    region: str,
    observed_at: datetime,
    capture: AwsCustodiedCall,
    stack_id: str | None = None,
) -> AwsMcpRunV1:
    if not authority.enabled:
        raise McpIngestionError("AWS MCP installation is disabled")
    next_token: str | None = None
    seen_tokens: set[str] = set()
    records: list[AwsNormalizedRecordV1] = []
    digests: list[str] = []
    item_count = 0
    for _ in range(authority.max_calls):
        plan = aws_mcp_call_plan_v1(
            authority,
            operation,
            region=region,
            observed_at=observed_at,
            stack_id=stack_id,
            next_token=next_token,
        )
        exchange, receipt = await capture(plan)
        _receipt_matches_custody(plan, exchange, receipt)
        page = parse_aws_mcp_page_v1(authority, plan, exchange)
        digests.append(receipt.exchange_digest)
        if page.disposition == "permission_narrowed":
            return AwsMcpRunV1(
                operation=operation,
                records=(),
                exchange_digests=tuple(digests),
                permission_narrowed=True,
            )
        item_count += page.item_count
        if item_count > authority.max_items:
            raise McpIngestionError("AWS MCP operation exceeded its item ceiling")
        records.extend(page.records)
        if page.next_token is None:
            return AwsMcpRunV1(
                operation=operation,
                records=tuple(records),
                exchange_digests=tuple(digests),
            )
        if page.next_token in seen_tokens:
            raise McpIngestionError("AWS MCP operation repeated a pagination token")
        seen_tokens.add(page.next_token)
        next_token = page.next_token
    raise McpIngestionError("AWS MCP operation exceeded its call ceiling")


def _receipt_matches_custody(
    plan: McpToolCallPlanV1,
    exchange: McpCapturedExchangeV1,
    receipt: McpIngestionReceiptV1,
) -> None:
    digest = hashlib.sha256(exchange.serialize()).hexdigest()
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
        or receipt.custody.object_receipt.content_length != len(exchange.serialize())
    ):
        raise McpIngestionError("AWS MCP result was not exactly custodied before parsing")
