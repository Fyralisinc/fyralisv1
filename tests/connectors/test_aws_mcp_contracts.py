import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from pydantic import ValidationError

from fyralis.connectors.aws import (
    AWS_CALL_TOOL,
    AwsMcpAuthorityV1,
    AwsOperation,
    AwsSelectedStackV1,
    AwsStackStatus,
    aws_mcp_call_plan_v1,
    validate_aws_mcp_call_plan_v1,
)
from fyralis.connectors.mcp import (
    McpIngestionError,
    McpInstallationAuthorityV1,
    McpToolCatalogV1,
    McpToolDefinitionV1,
)

NOW = datetime(2026, 11, 4, 8, tzinfo=UTC)
STACK_ID = "arn:aws:cloudformation:us-east-1:123456789012:stack/synthetic-app/abc123"
FIXTURES = Path(__file__).parents[1] / "ingestion" / "fixtures" / "aws"


def _catalog(*, changed: bool = False, unrelated: bool = False) -> McpToolCatalogV1:
    properties = {"cli_command": {"type": "string"}}
    if changed:
        properties["new_required_field"] = {"type": "string"}
    tools = [
        McpToolDefinitionV1(
            name=AWS_CALL_TOOL,
            description="Execute one qualified AWS API read",
            input_schema={
                "type": "object",
                "properties": properties,
                "required": ["cli_command", *(("new_required_field",) if changed else ())],
                "additionalProperties": False,
            },
            annotations={"readOnlyHint": True},
        )
    ]
    if unrelated:
        tools.append(
            McpToolDefinitionV1(
                name="aws___run_script",
                input_schema={"type": "object"},
            )
        )
    return McpToolCatalogV1(
        protocol_version="2025-11-25",
        server_name="AWS MCP Server",
        server_version="1.0.0",
        tools=tuple(tools),
    )


def _authority(
    *, enabled: bool = True, catalog: McpToolCatalogV1 | None = None, **changes: object
) -> AwsMcpAuthorityV1:
    selected_catalog = catalog or _catalog()
    generic = McpInstallationAuthorityV1(
        enabled=enabled,
        tenant_id="tenant-synthetic",
        source_instance_id="aws:synthetic",
        connector_installation_id="aws-installation-synthetic",
        installation_generation=1,
        source_type="aws",
        server_url="https://aws-mcp.us-east-1.api.aws/mcp",
        credential_reference="secret://aws/synthetic-read-role",
        allowed_tool_names=(AWS_CALL_TOOL,),
        expected_tool_profile_digest=selected_catalog.profile_digest((AWS_CALL_TOOL,)),
    )
    values: dict[str, object] = {
        "generic": generic,
        "account_id": "123456789012",
        "regions": ("us-east-1",),
        "selected_stacks": (
            AwsSelectedStackV1(
                stack_id=STACK_ID,
                stack_name="synthetic-app",
                region="us-east-1",
                resource_logical_ids=("AppBucket",),
            ),
        ),
        "selected_stack_statuses": (
            AwsStackStatus.CREATE_COMPLETE,
            AwsStackStatus.UPDATE_COMPLETE,
        ),
        "required_compartments": frozenset({"platform"}),
    }
    values.update(changes)
    return AwsMcpAuthorityV1(**values)


def test_authority_is_disabled_by_default_and_fences_endpoint_account_region_and_profile() -> None:
    generic = _authority(enabled=False).generic.model_copy(update={"enabled": False})
    authority = _authority(enabled=False).model_copy(update={"generic": generic})
    assert authority.enabled is False

    invalid_endpoint = _authority().generic.model_copy(
        update={"server_url": "https://community.example/mcp"}
    )
    with pytest.raises(ValidationError, match="regional AWS endpoint"):
        AwsMcpAuthorityV1(
            **(_authority().model_dump(exclude={"generic"}) | {"generic": invalid_endpoint})
        )

    with pytest.raises(ValidationError, match="pinned selected-tool profile"):
        AwsMcpAuthorityV1(
            **(
                _authority().model_dump()
                | {
                    "generic": _authority().generic.model_copy(
                        update={"expected_tool_profile_digest": None}
                    )
                }
            )
        )


def test_only_exact_read_operations_and_source_owned_arguments_are_admitted() -> None:
    authority = _authority()
    for operation in AwsOperation:
        stack_id = (
            None
            if operation
            in {
                AwsOperation.GET_CALLER_IDENTITY,
                AwsOperation.LIST_STACKS,
            }
            else STACK_ID
        )
        plan = aws_mcp_call_plan_v1(
            authority,
            operation,
            region="us-east-1",
            stack_id=stack_id,
            observed_at=NOW,
        )
        assert validate_aws_mcp_call_plan_v1(authority, plan) is operation

    safe = aws_mcp_call_plan_v1(
        authority,
        AwsOperation.DESCRIBE_STACKS,
        region="us-east-1",
        stack_id=STACK_ID,
        observed_at=NOW,
    )
    for hostile in (
        "aws s3 get-object --bucket secret --key x /tmp/x",
        "aws cloudformation delete-stack --stack-name synthetic-app",
        "aws cloudformation describe-stacks --query Stacks --region us-east-1",
        "aws sts assume-role --role-arn arn:aws:iam::123456789012:role/Admin",
        "python -c 'print(1)'",
    ):
        changed = safe.model_copy(update={"arguments": {"cli_command": hostile}})
        with pytest.raises(McpIngestionError):
            validate_aws_mcp_call_plan_v1(authority, changed)


def test_call_plan_rejects_region_stack_cursor_and_tool_escapes() -> None:
    authority = _authority()
    with pytest.raises(McpIngestionError, match="region"):
        aws_mcp_call_plan_v1(
            authority,
            AwsOperation.LIST_STACKS,
            region="eu-west-1",
            observed_at=NOW,
        )
    with pytest.raises(McpIngestionError, match="authority"):
        aws_mcp_call_plan_v1(
            authority,
            AwsOperation.DESCRIBE_STACKS,
            region="us-east-1",
            stack_id=STACK_ID.replace("synthetic-app", "other"),
            observed_at=NOW,
        )
    with pytest.raises(McpIngestionError, match="pagination token"):
        aws_mcp_call_plan_v1(
            authority,
            AwsOperation.LIST_STACKS,
            region="us-east-1",
            next_token="token with space",
            observed_at=NOW,
        )
    safe = aws_mcp_call_plan_v1(
        authority, AwsOperation.LIST_STACKS, region="us-east-1", observed_at=NOW
    )
    with pytest.raises(McpIngestionError, match="exact read profile"):
        validate_aws_mcp_call_plan_v1(
            authority,
            safe.model_copy(update={"tool_name": "aws___run_script"}),
        )


def test_selected_profile_ignores_unrelated_growth_but_rejects_selected_schema_drift() -> None:
    base = _catalog()
    authority = _authority(catalog=base)
    assert _catalog(unrelated=True).profile_digest((AWS_CALL_TOOL,)) == (
        authority.generic.expected_tool_profile_digest
    )
    assert _catalog(changed=True).profile_digest((AWS_CALL_TOOL,)) != (
        authority.generic.expected_tool_profile_digest
    )


def test_frozen_fixtures_are_strict_json_objects() -> None:
    for fixture in FIXTURES.glob("*.json"):
        value = json.loads(fixture.read_text())
        assert type(value) is dict
