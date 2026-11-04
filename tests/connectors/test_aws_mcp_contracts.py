import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from pydantic import ValidationError

from fyralis.connectors.aws import (
    AWS_COLLECTORS,
    AWS_GET_TASKS_TOOL,
    AWS_READ_TOOLS,
    AWS_RUN_SCRIPT_TOOL,
    AwsAccountProfileV2,
    AwsMcpAuthorityV2,
    aws_bootstrap_plan_v2,
    aws_collector_plan_v2,
    aws_collector_v2,
    aws_task_poll_plan_v2,
    validate_aws_run_script_plan_v2,
)
from fyralis.connectors.mcp import (
    McpIngestionError,
    McpInstallationAuthorityV1,
    McpToolCatalogV1,
    McpToolDefinitionV1,
)

NOW = datetime(2026, 11, 4, 8, tzinfo=UTC)
FIXTURES = Path(__file__).parents[1] / "ingestion" / "fixtures" / "aws"


def _catalog(*, changed: bool = False, unrelated: bool = False) -> McpToolCatalogV1:
    run_properties: dict[str, object] = {
        "script": {"type": "string"},
        "aws_profile": {"type": "string"},
    }
    if changed:
        run_properties["new_required_field"] = {"type": "string"}
    tools = [
        McpToolDefinitionV1(
            name=AWS_RUN_SCRIPT_TOOL,
            input_schema={
                "type": "object",
                "properties": run_properties,
                "required": ["script", *(("new_required_field",) if changed else ())],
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
    ]
    if unrelated:
        tools.append(McpToolDefinitionV1(name="aws___search_documentation", input_schema={}))
    return McpToolCatalogV1(
        protocol_version="2025-06-18",
        server_name="AWS MCP Server",
        server_version="1.0.0",
        tools=tuple(tools),
    )


def _authority(**changes: object) -> AwsMcpAuthorityV2:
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
            credential_reference="secret://aws/synthetic-read-role",
            allowed_tool_names=AWS_READ_TOOLS,
            expected_tool_profile_digest=catalog.profile_digest(AWS_READ_TOOLS),
        ),
        "accounts": (AwsAccountProfileV2(profile_name="prod-readonly", account_id="123456789012"),),
        "required_compartments": frozenset({"platform"}),
    }
    values.update(changes)
    return AwsMcpAuthorityV2(**values)


def test_authority_uses_only_current_managed_tools_and_exact_profiles() -> None:
    authority = _authority()
    assert authority.endpoint_region == "us-east-1"
    assert authority.generic.allowed_tool_names == (
        "aws___get_tasks",
        "aws___run_script",
    )
    with pytest.raises(ValidationError, match="current run-script"):
        _authority(
            generic=authority.generic.model_copy(update={"allowed_tool_names": ("aws___call_aws",)})
        )
    with pytest.raises(ValidationError, match="managed regional endpoint"):
        _authority(
            generic=authority.generic.model_copy(
                update={"server_url": "https://community.example/mcp"}
            )
        )
    with pytest.raises(ValidationError, match="exactly one account"):
        _authority(
            accounts=(
                AwsAccountProfileV2(profile_name="prod-readonly", account_id="123456789012"),
                AwsAccountProfileV2(profile_name="prod-readonly", account_id="210987654321"),
            )
        )


def test_manifest_is_broad_but_excludes_secret_bulk_and_write_operations() -> None:
    operations = [operation for collector in AWS_COLLECTORS for operation in collector.operations]
    assert len(AWS_COLLECTORS) == 12
    assert len(operations) >= 100
    services = {operation.service_name for operation in operations}
    assert {
        "ec2",
        "iam",
        "organizations",
        "s3",
        "rds",
        "lambda",
        "securityhub",
        "cloudtrail",
        "cloudwatch",
        "ce",
        "glue",
        "sagemaker",
    } <= services
    forbidden = {
        "GetSecretValue",
        "GetParameter",
        "Decrypt",
        "GetObject",
        "Scan",
        "ExecuteStatement",
        "CreateStack",
        "PutObject",
        "DeleteBucket",
    }
    assert not {operation.operation_name for operation in operations} & forbidden
    assert all(
        operation.operation_name.startswith(("Get", "List", "Describe", "Lookup", "Select"))
        for operation in operations
    )


def test_source_generated_scripts_and_plans_reject_caller_code_and_authority_escape() -> None:
    authority = _authority()
    profile = authority.accounts[0]
    bootstrap = aws_bootstrap_plan_v2(authority, profile, observed_at=NOW)
    assert validate_aws_run_script_plan_v2(authority, bootstrap) == (
        profile,
        "bootstrap",
        "us-east-1",
    )
    assert "call_boto3" in str(bootstrap.arguments["script"])
    assert "GetCallerIdentity" in str(bootstrap.arguments["script"])
    assert "DescribeRegions" in str(bootstrap.arguments["script"])

    network = aws_collector_plan_v2(
        authority,
        profile,
        aws_collector_v2("regional-network"),
        region="us-east-1",
        observed_at=NOW,
    )
    assert validate_aws_run_script_plan_v2(authority, network)[1:] == (
        "regional-network",
        "us-east-1",
    )
    hostile = network.model_copy(
        update={
            "arguments": {
                "script": "await call_boto3(service_name='s3', operation_name='GetObject')",
                "aws_profile": "prod-readonly",
            }
        }
    )
    with pytest.raises(McpIngestionError, match="source-owned"):
        validate_aws_run_script_plan_v2(authority, hostile)
    with pytest.raises(McpIngestionError, match="excluded"):
        aws_collector_plan_v2(
            _authority(
                accounts=(
                    AwsAccountProfileV2(
                        profile_name="prod-readonly",
                        account_id="123456789012",
                        excluded_regions=("us-east-1",),
                    ),
                )
            ),
            AwsAccountProfileV2(
                profile_name="prod-readonly",
                account_id="123456789012",
                excluded_regions=("us-east-1",),
            ),
            aws_collector_v2("regional-network"),
            region="us-east-1",
            observed_at=NOW,
        )


def test_task_polling_is_source_owned_and_bounded() -> None:
    authority = _authority()
    profile = authority.accounts[0]
    plan = aws_task_poll_plan_v2(
        authority,
        profile,
        task_id="task-123",
        poll_iteration=1,
        observed_at=NOW,
    )
    assert plan.tool_name == AWS_GET_TASKS_TOOL
    assert plan.arguments == {
        "task_ids": ["task-123"],
        "poll_iteration": 1,
        "aws_profile": "prod-readonly",
    }
    with pytest.raises(McpIngestionError, match="task identity"):
        aws_task_poll_plan_v2(
            authority,
            profile,
            task_id="../../escape",
            poll_iteration=1,
            observed_at=NOW,
        )
    with pytest.raises(McpIngestionError, match="poll iteration"):
        aws_task_poll_plan_v2(
            authority,
            profile,
            task_id="task-123",
            poll_iteration=authority.max_task_polls + 1,
            observed_at=NOW,
        )


def test_profile_digest_tolerates_unrelated_growth_and_rejects_selected_drift() -> None:
    authority = _authority()
    assert _catalog(unrelated=True).profile_digest(AWS_READ_TOOLS) == (
        authority.generic.expected_tool_profile_digest
    )
    assert _catalog(changed=True).profile_digest(AWS_READ_TOOLS) != (
        authority.generic.expected_tool_profile_digest
    )


def test_v2_fixtures_are_strict_json_objects_and_v1_shapes_are_retired() -> None:
    names = {path.name for path in FIXTURES.glob("*.json")}
    assert names == {
        "bootstrap-v2.json",
        "catalog-v2.json",
        "collector-v2.json",
        "task-poll-v2.json",
    }
    assert all(type(json.loads((FIXTURES / name).read_text())) is dict for name in names)
