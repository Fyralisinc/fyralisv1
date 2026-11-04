import asyncio
import json
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

import pytest

from fyralis.connectors.aws import (
    AWS_CALL_TOOL,
    AwsMcpAuthorityV1,
    AwsOperation,
    AwsRecordKind,
    AwsSelectedStackV1,
    AwsStackStatus,
    aws_evidence_candidate_v1,
    aws_mcp_call_plan_v1,
    collect_aws_mcp_operation_v1,
    parse_aws_mcp_page_v1,
)
from fyralis.connectors.mcp import (
    McpCapturedExchangeV1,
    McpExecutionV1,
    McpIngestionError,
    McpInstallationAuthorityV1,
    McpToolCallPlanV1,
    McpToolCatalogV1,
    McpToolDefinitionV1,
    capture_mcp_exchange_v1,
    execute_mcp_tool_call_v1,
)
from fyralis.connectors.runtime import (
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    RawCustodyConflict,
    RawCustodyError,
)

NOW = datetime(2026, 11, 4, 8, tzinfo=UTC)
STACK_ID = "arn:aws:cloudformation:us-east-1:123456789012:stack/synthetic-app/abc123"
FIXTURES = Path(__file__).parents[1] / "ingestion" / "fixtures" / "aws"


def _fixture(name: str) -> dict[str, object]:
    value = json.loads((FIXTURES / name).read_text())
    assert type(value) is dict
    return value


def _catalog(*, changed: bool = False, unrelated: bool = False) -> McpToolCatalogV1:
    properties: dict[str, object] = {"cli_command": {"type": "string"}}
    if changed:
        properties["changed"] = {"type": "string"}
    tools = [
        McpToolDefinitionV1(
            name=AWS_CALL_TOOL,
            input_schema={
                "type": "object",
                "properties": properties,
                "required": ["cli_command"],
                "additionalProperties": False,
            },
            annotations={"readOnlyHint": True},
        )
    ]
    if unrelated:
        tools.append(McpToolDefinitionV1(name="aws___run_script", input_schema={"type": "object"}))
    return McpToolCatalogV1(
        protocol_version="2025-11-25",
        server_name="AWS MCP Server",
        server_version="1.0.0",
        tools=tuple(tools),
    )


def _authority(
    *,
    enabled: bool = True,
    max_calls: int = 25,
    max_items: int = 2_000,
) -> AwsMcpAuthorityV1:
    catalog = _catalog()
    return AwsMcpAuthorityV1(
        generic=McpInstallationAuthorityV1(
            enabled=enabled,
            tenant_id="tenant-synthetic",
            source_instance_id="aws:synthetic",
            connector_installation_id="aws-installation-synthetic",
            installation_generation=1,
            source_type="aws",
            server_url="https://aws-mcp.us-east-1.api.aws/mcp",
            credential_reference="secret://aws/synthetic-read-role",
            allowed_tool_names=(AWS_CALL_TOOL,),
            expected_tool_profile_digest=catalog.profile_digest((AWS_CALL_TOOL,)),
        ),
        account_id="123456789012",
        regions=("us-east-1",),
        selected_stacks=(
            AwsSelectedStackV1(
                stack_id=STACK_ID,
                stack_name="synthetic-app",
                region="us-east-1",
                resource_logical_ids=("AppBucket",),
            ),
        ),
        selected_stack_statuses=(
            AwsStackStatus.CREATE_COMPLETE,
            AwsStackStatus.UPDATE_COMPLETE,
        ),
        required_compartments=frozenset({"platform"}),
        max_calls=max_calls,
        max_items=max_items,
    )


class _Client:
    def __init__(
        self,
        result_for: Callable[[dict[str, object]], dict[str, object]],
        *,
        catalog: McpToolCatalogV1 | None = None,
        fail: bool = False,
    ) -> None:
        self._result_for = result_for
        self._catalog = catalog or _catalog()
        self._fail = fail
        self.calls: list[dict[str, object]] = []

    async def execute(self, tool_name: str, arguments: dict[str, object]) -> McpExecutionV1:
        self.calls.append(arguments)
        if self._fail:
            raise McpIngestionError("AWS MCP transport failed")
        return McpExecutionV1(
            catalog=self._catalog,
            result=self._result_for(arguments),
        )


def _success(value: dict[str, object]) -> dict[str, object]:
    return {"isError": False, "structuredContent": value}


def _custodied_capture(
    authority: AwsMcpAuthorityV1,
    client: _Client,
    objects: InMemoryRawObjectStore,
    broker: InMemoryRawBroker,
):
    async def capture(plan: McpToolCallPlanV1):
        exchange = await execute_mcp_tool_call_v1(authority.generic, plan, client)  # type: ignore[arg-type]
        receipt = capture_mcp_exchange_v1(
            authority.generic,
            plan,
            exchange,
            objects=objects,
            broker=broker,
        )
        return exchange, receipt

    return capture


def test_exact_identity_and_all_three_record_shapes_cross_v3_custody_before_evidence() -> None:
    authority = _authority()
    fixtures = {
        AwsOperation.GET_CALLER_IDENTITY: "get_caller_identity.json",
        AwsOperation.DESCRIBE_STACKS: "describe_stacks.json",
        AwsOperation.LIST_STACK_RESOURCES: "list_stack_resources.json",
        AwsOperation.DESCRIBE_STACK_EVENTS: "describe_stack_events.json",
    }
    for operation, fixture in fixtures.items():
        client = _Client(lambda _arguments, fixture=fixture: _success(_fixture(fixture)))
        objects = InMemoryRawObjectStore()
        broker = InMemoryRawBroker()
        run = asyncio.run(
            collect_aws_mcp_operation_v1(
                authority,
                operation,
                region="us-east-1",
                stack_id=None if operation is AwsOperation.GET_CALLER_IDENTITY else STACK_ID,
                observed_at=NOW,
                capture=_custodied_capture(authority, client, objects, broker),
            )
        )
        assert objects.write_count == 1
        assert broker.publish_count == 1
        assert len(run.exchange_digests) == 1
        if operation is AwsOperation.GET_CALLER_IDENTITY:
            assert run.records == ()
        else:
            assert len(run.records) == 1
            candidate = aws_evidence_candidate_v1(authority, run.records[0])
            assert candidate.access.required_compartments == frozenset({"platform"})
            assert candidate.source_item_key == run.records[0].source_item_key

    assert {
        AwsRecordKind.STACK_SNAPSHOT,
        AwsRecordKind.STACK_RESOURCE,
        AwsRecordKind.STACK_EVENT,
    } == {
        asyncio.run(
            collect_aws_mcp_operation_v1(
                authority,
                operation,
                region="us-east-1",
                stack_id=STACK_ID,
                observed_at=NOW,
                capture=_custodied_capture(
                    authority,
                    _Client(lambda _arguments, fixture=fixture: _success(_fixture(fixture))),
                    InMemoryRawObjectStore(),
                    InMemoryRawBroker(),
                ),
            )
        )
        .records[0]
        .kind
        for operation, fixture in tuple(fixtures.items())[1:]
    }


def test_pagination_is_exhaustive_source_owned_and_rejects_repeated_tokens_and_bounds() -> None:
    authority = _authority()

    def pages(arguments: dict[str, object]) -> dict[str, object]:
        command = str(arguments["cli_command"])
        fixture = (
            "list_stacks_page_2.json" if "--next-token" in command else "list_stacks_page_1.json"
        )
        return _success(_fixture(fixture))

    client = _Client(pages)
    run = asyncio.run(
        collect_aws_mcp_operation_v1(
            authority,
            AwsOperation.LIST_STACKS,
            region="us-east-1",
            observed_at=NOW,
            capture=_custodied_capture(
                authority, client, InMemoryRawObjectStore(), InMemoryRawBroker()
            ),
        )
    )
    assert len(client.calls) == 2
    assert "--next-token synthetic-token-2" in str(client.calls[1]["cli_command"])
    assert len(run.exchange_digests) == 2

    repeated = _Client(lambda _arguments: _success(_fixture("list_stacks_page_1.json")))
    with pytest.raises(McpIngestionError, match="repeated a pagination token"):
        asyncio.run(
            collect_aws_mcp_operation_v1(
                authority,
                AwsOperation.LIST_STACKS,
                region="us-east-1",
                observed_at=NOW,
                capture=_custodied_capture(
                    authority, repeated, InMemoryRawObjectStore(), InMemoryRawBroker()
                ),
            )
        )

    with pytest.raises(McpIngestionError, match="item ceiling"):
        asyncio.run(
            collect_aws_mcp_operation_v1(
                _authority(max_items=1),
                AwsOperation.DESCRIBE_STACKS,
                region="us-east-1",
                stack_id=STACK_ID,
                observed_at=NOW,
                capture=_custodied_capture(
                    _authority(max_items=1),
                    _Client(
                        lambda _arguments: _success(
                            {"Stacks": _fixture("describe_stacks.json")["Stacks"] * 2}
                        )
                    ),
                    InMemoryRawObjectStore(),
                    InMemoryRawBroker(),
                ),
            )
        )

    with pytest.raises(McpIngestionError, match="call ceiling"):
        asyncio.run(
            collect_aws_mcp_operation_v1(
                _authority(max_calls=1),
                AwsOperation.LIST_STACKS,
                region="us-east-1",
                observed_at=NOW,
                capture=_custodied_capture(
                    _authority(max_calls=1),
                    _Client(lambda _arguments: _success(_fixture("list_stacks_page_1.json"))),
                    InMemoryRawObjectStore(),
                    InMemoryRawBroker(),
                ),
            )
        )


def test_permission_narrowing_is_not_a_deletion_or_empty_inventory() -> None:
    authority = _authority()
    client = _Client(
        lambda _arguments: {"isError": True, "structuredContent": _fixture("access_denied.json")}
    )
    run = asyncio.run(
        collect_aws_mcp_operation_v1(
            authority,
            AwsOperation.DESCRIBE_STACKS,
            region="us-east-1",
            stack_id=STACK_ID,
            observed_at=NOW,
            capture=_custodied_capture(
                authority, client, InMemoryRawObjectStore(), InMemoryRawBroker()
            ),
        )
    )
    assert run.permission_narrowed is True
    assert run.records == ()


def test_unknown_hostile_and_authority_escaping_results_are_secret_free() -> None:
    authority = _authority()
    plan = aws_mcp_call_plan_v1(
        authority,
        AwsOperation.DESCRIBE_STACKS,
        region="us-east-1",
        stack_id=STACK_ID,
        observed_at=NOW,
    )
    bodies = []
    unknown = _fixture("describe_stacks.json")
    unknown["Unexpected"] = "TOP_SECRET_PROVIDER_BODY"
    bodies.append(_success(unknown))
    escaped = _fixture("describe_stacks.json")
    escaped["Stacks"][0]["StackId"] = STACK_ID.replace("synthetic-app", "other")  # type: ignore[index]
    bodies.append(_success(escaped))
    bad_status = _fixture("describe_stacks.json")
    bad_status["Stacks"][0]["StackStatus"] = "DELETE_IN_PROGRESS"  # type: ignore[index]
    bodies.append(_success(bad_status))
    bodies.append(
        {
            "isError": True,
            "structuredContent": {
                "error": {"code": "ValidationException", "message": "TOP_SECRET_PROVIDER_BODY"}
            },
        }
    )
    for body in bodies:
        exchange = _exchange(authority, plan, body)
        with pytest.raises(McpIngestionError) as caught:
            parse_aws_mcp_page_v1(authority, plan, exchange)
        message = str(caught.value)
        assert "TOP_SECRET_PROVIDER_BODY" not in message
        assert "synthetic-read-role" not in message


def test_same_plan_replay_is_idempotent_different_bytes_conflict_and_failure_recovers() -> None:
    authority = _authority()
    client = _Client(lambda _arguments: _success(_fixture("describe_stacks.json")))
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()
    capture = _custodied_capture(authority, client, objects, broker)
    kwargs = {
        "authority": authority,
        "operation": AwsOperation.DESCRIBE_STACKS,
        "region": "us-east-1",
        "stack_id": STACK_ID,
        "observed_at": NOW,
        "capture": capture,
    }
    first = asyncio.run(collect_aws_mcp_operation_v1(**kwargs))
    second = asyncio.run(collect_aws_mcp_operation_v1(**kwargs))
    assert first == second
    assert objects.write_count == broker.publish_count == 1

    plan = aws_mcp_call_plan_v1(
        authority,
        AwsOperation.DESCRIBE_STACKS,
        region="us-east-1",
        stack_id=STACK_ID,
        observed_at=NOW,
    )
    changed = _exchange(
        authority,
        plan,
        _success(
            {
                "Stacks": [
                    {
                        **_fixture("describe_stacks.json")["Stacks"][0],  # type: ignore[index]
                        "Description": "changed",
                    }
                ]
            }
        ),
    )
    with pytest.raises(RawCustodyConflict):
        capture_mcp_exchange_v1(authority.generic, plan, changed, objects=objects, broker=broker)

    failing_objects = InMemoryRawObjectStore(fail_writes=True)
    with pytest.raises(RawCustodyError):
        asyncio.run(
            collect_aws_mcp_operation_v1(
                authority,
                AwsOperation.DESCRIBE_STACKS,
                region="us-east-1",
                stack_id=STACK_ID,
                observed_at=NOW,
                capture=_custodied_capture(authority, client, failing_objects, InMemoryRawBroker()),
            )
        )
    failing_objects.fail_writes = False
    recovered = asyncio.run(
        collect_aws_mcp_operation_v1(
            authority,
            AwsOperation.DESCRIBE_STACKS,
            region="us-east-1",
            stack_id=STACK_ID,
            observed_at=NOW,
            capture=_custodied_capture(authority, client, failing_objects, InMemoryRawBroker()),
        )
    )
    assert recovered.records == first.records


def test_failures_before_and_after_custody_recover_without_duplicate_publication() -> None:
    authority = _authority()
    before_objects = InMemoryRawObjectStore()
    before_client = _Client(
        lambda _arguments: _success(_fixture("describe_stacks.json")), fail=True
    )
    with pytest.raises(McpIngestionError, match="transport failed"):
        asyncio.run(
            collect_aws_mcp_operation_v1(
                authority,
                AwsOperation.DESCRIBE_STACKS,
                region="us-east-1",
                stack_id=STACK_ID,
                observed_at=NOW,
                capture=_custodied_capture(
                    authority, before_client, before_objects, InMemoryRawBroker()
                ),
            )
        )
    assert before_objects.write_count == 0

    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()
    base_capture = _custodied_capture(
        authority,
        _Client(lambda _arguments: _success(_fixture("describe_stacks.json"))),
        objects,
        broker,
    )
    fail_once = True

    async def crash_after_custody(plan: McpToolCallPlanV1):
        nonlocal fail_once
        exact = await base_capture(plan)
        if fail_once:
            fail_once = False
            raise McpIngestionError("synthetic crash after exact custody")
        return exact

    with pytest.raises(McpIngestionError, match="after exact custody"):
        asyncio.run(
            collect_aws_mcp_operation_v1(
                authority,
                AwsOperation.DESCRIBE_STACKS,
                region="us-east-1",
                stack_id=STACK_ID,
                observed_at=NOW,
                capture=crash_after_custody,
            )
        )
    recovered = asyncio.run(
        collect_aws_mcp_operation_v1(
            authority,
            AwsOperation.DESCRIBE_STACKS,
            region="us-east-1",
            stack_id=STACK_ID,
            observed_at=NOW,
            capture=crash_after_custody,
        )
    )
    assert len(recovered.records) == 1
    assert objects.write_count == broker.publish_count == 1


def test_disabled_and_selected_schema_drift_fail_before_custody() -> None:
    disabled = _authority(enabled=False)
    client = _Client(lambda _arguments: _success(_fixture("get_caller_identity.json")))
    with pytest.raises(McpIngestionError, match="disabled"):
        asyncio.run(
            collect_aws_mcp_operation_v1(
                disabled,
                AwsOperation.GET_CALLER_IDENTITY,
                region="us-east-1",
                observed_at=NOW,
                capture=_custodied_capture(
                    disabled, client, InMemoryRawObjectStore(), InMemoryRawBroker()
                ),
            )
        )
    assert client.calls == []

    authority = _authority()
    objects = InMemoryRawObjectStore()
    with pytest.raises(McpIngestionError, match="profile changed"):
        asyncio.run(
            collect_aws_mcp_operation_v1(
                authority,
                AwsOperation.GET_CALLER_IDENTITY,
                region="us-east-1",
                observed_at=NOW,
                capture=_custodied_capture(
                    authority,
                    _Client(
                        lambda _arguments: _success(_fixture("get_caller_identity.json")),
                        catalog=_catalog(changed=True),
                    ),
                    objects,
                    InMemoryRawBroker(),
                ),
            )
        )
    assert objects.write_count == 0


def _exchange(
    authority: AwsMcpAuthorityV1,
    plan: McpToolCallPlanV1,
    result: dict[str, object],
) -> McpCapturedExchangeV1:
    catalog = _catalog()
    return McpCapturedExchangeV1(
        tenant_id=authority.generic.tenant_id,
        source_instance_id=authority.generic.source_instance_id,
        connector_installation_id=authority.generic.connector_installation_id,
        installation_generation=authority.generic.installation_generation,
        source_type="aws",
        server_url=authority.generic.server_url,
        protocol_version=catalog.protocol_version,
        server_name=catalog.server_name,
        server_version=catalog.server_version,
        tool_catalog_digest=catalog.digest,
        tool_profile_digest=catalog.profile_digest((AWS_CALL_TOOL,)),
        tool_definition=catalog.tools[0],
        resource_kind=plan.resource_kind,
        resource_id=plan.resource_id,
        arguments=plan.arguments,
        result=result,
        observed_at=plan.observed_at,
    )
