import asyncio
from collections.abc import Callable
from datetime import UTC, datetime

import pytest

from fyralis.connectors.aws import (
    AWS_COLLECTORS,
    AWS_GET_TASKS_TOOL,
    AWS_READ_TOOLS,
    AWS_RUN_SCRIPT_TOOL,
    AwsAccountProfileV2,
    AwsMcpAuthorityV2,
    aws_bootstrap_script_v2,
    aws_collector_script_v2,
    aws_evidence_candidate_v2,
    collect_aws_mcp_v2,
)
from fyralis.connectors.mcp import (
    McpExecutionV1,
    McpIngestionError,
    McpInstallationAuthorityV1,
    McpToolCallPlanV1,
    McpToolCatalogV1,
    McpToolDefinitionV1,
    capture_mcp_exchange_v1,
    execute_mcp_tool_call_v1,
)
from fyralis.connectors.runtime import InMemoryRawBroker, InMemoryRawObjectStore

NOW = datetime(2026, 11, 4, 8, tzinfo=UTC)


def _catalog() -> McpToolCatalogV1:
    return McpToolCatalogV1(
        protocol_version="2025-06-18",
        server_name="AWS MCP Server",
        server_version="1.0.0",
        tools=(
            McpToolDefinitionV1(
                name=AWS_RUN_SCRIPT_TOOL,
                input_schema={
                    "type": "object",
                    "properties": {
                        "script": {"type": "string"},
                        "aws_profile": {"type": "string"},
                    },
                    "required": ["script"],
                    "additionalProperties": False,
                },
                annotations={"readOnlyHint": True},
            ),
            McpToolDefinitionV1(
                name=AWS_GET_TASKS_TOOL,
                input_schema={
                    "type": "object",
                    "properties": {
                        "task_ids": {"type": "array", "maxItems": 3},
                        "poll_iteration": {"type": ["integer", "null"]},
                        "aws_profile": {"type": "string"},
                    },
                    "required": ["task_ids"],
                    "additionalProperties": False,
                },
                annotations={"readOnlyHint": True},
            ),
        ),
    )


def _authority(
    *,
    account: AwsAccountProfileV2 | None = None,
    **changes: object,
) -> AwsMcpAuthorityV2:
    catalog = _catalog()
    values: dict[str, object] = {
        "generic": McpInstallationAuthorityV1(
            enabled=True,
            tenant_id="tenant-synthetic",
            source_instance_id="aws:synthetic",
            connector_installation_id="aws-installation-synthetic",
            installation_generation=2,
            source_type="aws",
            server_url="https://aws-mcp.us-east-1.api.aws/mcp",
            credential_reference="secret://aws/prod-readonly",
            allowed_tool_names=AWS_READ_TOOLS,
            expected_tool_profile_digest=catalog.profile_digest(AWS_READ_TOOLS),
        ),
        "accounts": (
            account
            or AwsAccountProfileV2(
                profile_name="prod-readonly",
                account_id="123456789012",
            ),
        ),
        "required_compartments": frozenset({"platform"}),
    }
    values.update(changes)
    return AwsMcpAuthorityV2(**values)


def _audit(service: str, operation: str, region: str = "us-east-1") -> dict[str, str]:
    return {
        "service_name": service,
        "operation_name": operation,
        "region_name": region,
    }


def _success(return_value: dict[str, object], api_calls: list[dict[str, str]]) -> dict[str, object]:
    return {
        "isError": False,
        "structuredContent": {
            "status": "success",
            "return_value": return_value,
            "api_calls": api_calls,
        },
    }


class _Client:
    def __init__(
        self,
        authority: AwsMcpAuthorityV2,
        *,
        dispositions: dict[tuple[str, str], tuple[str, str]] | None = None,
        task_bootstrap: bool = False,
        mutate: Callable[[dict[str, object]], dict[str, object]] | None = None,
    ) -> None:
        self.authority = authority
        self.dispositions = dispositions or {}
        self.task_bootstrap = task_bootstrap
        self.mutate = mutate
        self.calls: list[tuple[str, dict[str, object]]] = []

    async def execute(self, tool_name: str, arguments: dict[str, object]) -> McpExecutionV1:
        self.calls.append((tool_name, arguments))
        profile = self.authority.accounts[0]
        if tool_name == AWS_GET_TASKS_TOOL:
            completed = self._bootstrap_result()
            value = completed["structuredContent"]
            assert type(value) is dict
            result = {
                "isError": False,
                "structuredContent": {
                    "tasks": [{"task_id": "task-bootstrap", **value}],
                },
            }
        else:
            script = str(arguments["script"])
            if script == aws_bootstrap_script_v2(profile, self.authority.endpoint_region):
                if self.task_bootstrap and not any(
                    name == AWS_GET_TASKS_TOOL for name, _arguments in self.calls
                ):
                    result = {
                        "isError": False,
                        "structuredContent": {
                            "status": "working",
                            "task_id": "task-bootstrap",
                            "recommended_wait_seconds": 0,
                        },
                    }
                else:
                    result = self._bootstrap_result()
            else:
                result = self._collector_result(script)
        if self.mutate is not None:
            result = self.mutate(result)
        return McpExecutionV1(catalog=_catalog(), result=result)

    def _bootstrap_result(self) -> dict[str, object]:
        profile = self.authority.accounts[0]
        return _success(
            {
                "schema_version": "fyralis-aws-bootstrap-v2",
                "profile_name": profile.profile_name,
                "account_id": profile.account_id,
                "enabled_regions": ["us-east-1"],
            },
            [_audit("sts", "GetCallerIdentity"), _audit("ec2", "DescribeRegions")],
        )

    def _collector_result(self, script: str) -> dict[str, object]:
        profile = self.authority.accounts[0]
        for collector in AWS_COLLECTORS:
            effective = collector.__class__(
                collector.collector_id,
                collector.scope,
                tuple(
                    operation
                    for operation in collector.operations
                    if operation.service_name not in profile.excluded_services
                ),
            )
            expected = aws_collector_script_v2(profile, effective, region="us-east-1")
            if script != expected:
                continue
            results: list[dict[str, object]] = []
            calls: list[dict[str, str]] = []
            for operation in effective.operations:
                status, code = self.dispositions.get(
                    (operation.service_name, operation.operation_name), ("ok", "")
                )
                item: dict[str, object] = {
                    "service_name": operation.service_name,
                    "operation_name": operation.operation_name,
                    "region_name": "us-east-1",
                    "status": status,
                }
                if status == "ok":
                    item["data"] = {
                        "Items": [
                            {
                                "Id": f"{operation.service_name}:{operation.operation_name}",
                                "State": "synthetic",
                            }
                        ]
                    }
                else:
                    item["error_code"] = code
                results.append(item)
                calls.append(_audit(operation.service_name, operation.operation_name))
            calls.append(_audit("sts", "GetCallerIdentity"))
            return _success(
                {
                    "schema_version": "fyralis-aws-collector-v2",
                    "profile_name": profile.profile_name,
                    "account_id": profile.account_id,
                    "collector_id": collector.collector_id,
                    "region_name": "us-east-1",
                    "results": results,
                },
                calls,
            )
        raise AssertionError("test client received an unknown AWS collector script")


def _capture(
    authority: AwsMcpAuthorityV2,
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


def _run(authority: AwsMcpAuthorityV2, client: _Client | None = None):
    selected = client or _Client(authority)
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()
    run = asyncio.run(
        collect_aws_mcp_v2(
            authority,
            observed_at=NOW,
            capture=_capture(authority, selected, objects, broker),
        )
    )
    return run, selected, objects, broker


def test_broad_run_discovers_regions_custodies_every_collector_and_admits_candidates() -> None:
    authority = _authority()
    run, client, objects, broker = _run(authority)
    operation_count = sum(len(collector.operations) for collector in AWS_COLLECTORS)
    assert len(run.coverage.expected_keys) == operation_count
    assert run.coverage.observed_keys == run.coverage.expected_keys
    assert run.coverage.excluded_keys == ()
    assert run.coverage.inaccessible_keys == ()
    assert run.coverage.unsupported_keys == ()
    assert run.coverage.provider_inventory_complete is False
    assert run.coverage.absence_is_deletion_evidence is False
    assert run.coverage.history_retention_complete is False
    assert run.coverage.configured_caps.max_task_polls == authority.max_task_polls
    assert run.coverage.configured_caps.max_exchanges == authority.max_exchanges
    assert run.coverage.configured_caps.max_items == authority.max_items
    assert run.coverage.configured_caps.maximum_result_bytes == authority.maximum_result_bytes
    assert (
        run.coverage.configured_caps.maximum_total_result_bytes
        == authority.maximum_total_result_bytes
    )
    assert any("provider-managed" in gap for gap in run.coverage.provider_cap_gaps)
    assert any("current snapshots" in gap for gap in run.coverage.retention_gaps)
    assert len(run.observations) == operation_count
    assert objects.write_count == 1 + len(AWS_COLLECTORS)
    assert broker.publish_count == objects.write_count
    assert len(client.calls) == objects.write_count
    candidate = aws_evidence_candidate_v2(authority, run.coverage, run.observations[0])
    assert candidate.access.required_compartments == frozenset({"platform"})
    assert candidate.source_locator.startswith("aws://123456789012/")


def test_long_running_bootstrap_polls_current_task_and_custodies_both_exchanges() -> None:
    authority = _authority()
    run, client, objects, _broker = _run(authority, _Client(authority, task_bootstrap=True))
    assert client.calls[0][0] == AWS_RUN_SCRIPT_TOOL
    assert client.calls[1] == (
        AWS_GET_TASKS_TOOL,
        {
            "task_ids": ["task-bootstrap"],
            "poll_iteration": 1,
            "aws_profile": "prod-readonly",
        },
    )
    assert objects.write_count == 2 + len(AWS_COLLECTORS)
    assert run.coverage.captured_exchange_count == objects.write_count
    assert [poll.recommended_wait_seconds for poll in run.coverage.task_completion_polls] == [0]
    assert run.coverage.task_completion_polls[0].task_id == "task-bootstrap"
    assert run.coverage.task_completion_polls[0].next_poll_iteration == 1
    assert run.coverage.task_poll_wait_semantics == "async_mcp_task_completion_not_source_refresh"


def test_exclusions_and_access_narrowing_are_terminal_without_deletion_claims() -> None:
    account = AwsAccountProfileV2(
        profile_name="prod-readonly",
        account_id="123456789012",
        excluded_regions=("us-east-1",),
        excluded_collectors=("global-governance",),
        excluded_services=("s3",),
    )
    authority = _authority(account=account)
    client = _Client(
        authority,
        dispositions={
            ("route53", "ListHostedZones"): ("access_denied", "AccessDeniedException"),
            ("route53", "ListHealthChecks"): ("unsupported", "UnknownOperationException"),
        },
    )
    run, _client, _objects, _broker = _run(authority, client)
    assert any("global-governance" in key for key in run.coverage.excluded_keys)
    assert any("regional-network/us-east-1" in key for key in run.coverage.excluded_keys)
    assert any("/s3/" in key for key in run.coverage.excluded_keys)
    assert any("ListHostedZones" in key for key in run.coverage.inaccessible_keys)
    assert any("ListHealthChecks" in key for key in run.coverage.unsupported_keys)
    assert run.coverage.absence_is_deletion_evidence is False
    assert not (
        set(run.coverage.excluded_keys)
        & set(run.coverage.inaccessible_keys)
        & set(run.coverage.unsupported_keys)
    )


def test_hostile_account_audit_and_missing_operation_results_fail_closed() -> None:
    authority = _authority()

    def wrong_account(result: dict[str, object]) -> dict[str, object]:
        structured = result.get("structuredContent")
        if type(structured) is dict and type(structured.get("return_value")) is dict:
            returned = structured["return_value"]
            assert type(returned) is dict
            returned["account_id"] = "210987654321"
        return result

    with pytest.raises(McpIngestionError, match="profile/account"):
        _run(authority, _Client(authority, mutate=wrong_account))

    mutated = False

    def duplicate_audit(result: dict[str, object]) -> dict[str, object]:
        nonlocal mutated
        structured = result.get("structuredContent")
        if not mutated and type(structured) is dict and type(structured.get("api_calls")) is list:
            calls = structured["api_calls"]
            assert type(calls) is list
            calls.append(calls[0])
            mutated = True
        return result

    with pytest.raises(McpIngestionError, match="duplicate"):
        _run(authority, _Client(authority, mutate=duplicate_audit))

    bootstrap_seen = False

    def missing_result(result: dict[str, object]) -> dict[str, object]:
        nonlocal bootstrap_seen
        structured = result.get("structuredContent")
        if type(structured) is not dict or type(structured.get("return_value")) is not dict:
            return result
        returned = structured["return_value"]
        assert type(returned) is dict
        if returned.get("schema_version") == "fyralis-aws-bootstrap-v2":
            bootstrap_seen = True
        elif bootstrap_seen and type(returned.get("results")) is list:
            results = returned["results"]
            assert type(results) is list
            results.pop()
        return result

    with pytest.raises(McpIngestionError, match="every fixed operation"):
        _run(authority, _Client(authority, mutate=missing_result))


def test_exchange_item_and_aggregate_bounds_fail_without_partial_coverage() -> None:
    with pytest.raises(McpIngestionError, match="byte ceiling"):
        authority = _authority(maximum_result_bytes=128)
        _run(authority)
    with pytest.raises(McpIngestionError, match="aggregate byte ceiling"):
        authority = _authority(maximum_total_result_bytes=2_000)
        _run(authority)
    with pytest.raises(McpIngestionError, match="item ceiling"):
        authority = _authority(max_items=2)
        _run(authority)
    with pytest.raises(McpIngestionError, match="exchange ceiling"):
        authority = _authority(max_exchanges=1)
        _run(authority)


def test_candidate_requires_current_observed_coverage_and_authority() -> None:
    authority = _authority()
    run, _client, _objects, _broker = _run(authority)
    observation = run.observations[0]
    stale = run.coverage.model_copy(update={"installation_generation": 1})
    with pytest.raises(McpIngestionError, match="current observed coverage"):
        aws_evidence_candidate_v2(authority, stale, observation)
    inaccessible = run.coverage.model_copy(
        update={
            "observed_keys": tuple(
                key for key in run.coverage.observed_keys if key != observation.coverage_key
            ),
            "inaccessible_keys": (observation.coverage_key,),
        }
    )
    with pytest.raises(McpIngestionError, match="current observed coverage"):
        aws_evidence_candidate_v2(authority, inaccessible, observation)
