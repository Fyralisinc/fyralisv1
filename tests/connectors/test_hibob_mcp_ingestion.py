from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import cast

import pytest
from pydantic import JsonValue, ValidationError

from fyralis.connectors.hibob import (
    HiBobMcpApprovedCallV1,
    HiBobMcpInstallationAuthorityV1,
    HiBobMcpQualificationLimitsV1,
    HiBobMcpQualifierV1,
    HiBobMcpVerifiedOAuthPrincipalV1,
    replay_hibob_mcp_qualification_v1,
)
from fyralis.connectors.mcp import (
    McpExecutionV1,
    McpIngestionError,
    McpInstallationAuthorityV1,
    McpToolCatalogV1,
    McpToolDefinitionV1,
)
from fyralis.connectors.runtime import InMemoryRawBroker, InMemoryRawObjectStore

NOW = datetime(2026, 11, 4, 13, tzinfo=UTC)
FIXTURE = Path(__file__).parent / "fixtures" / "hibob" / "mcp_v1" / "opaque_results.json"
TOOLS = ("approved_directory_read", "approved_task_read")
REVIEWED_ENDPOINT = "https://mcp.hibob.example.invalid/provider-free"


def _tool(name: str, *, required: tuple[str, ...] = ()) -> McpToolDefinitionV1:
    return McpToolDefinitionV1(
        name=name,
        input_schema={
            "type": "object",
            "properties": {"scope": {"type": "string"}},
            "required": list(required),
            "additionalProperties": False,
        },
        annotations={
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
        },
    )


def _catalog(*, required: tuple[str, ...] = ()) -> McpToolCatalogV1:
    return McpToolCatalogV1(
        protocol_version="2025-11-25",
        server_name="hibob-sanitized-fixture",
        server_version="fixture-1",
        tools=tuple(_tool(name, required=required) for name in TOOLS),
    )


def _authority(
    *,
    catalog: McpToolCatalogV1 | None = None,
    enabled: bool = True,
    generation: int = 4,
    company_id: str = "company-synthetic",
    principal_company_id: str = "company-synthetic",
    allowed_tools: tuple[str, ...] = TOOLS,
    calls: tuple[HiBobMcpApprovedCallV1, ...] | None = None,
    limits: HiBobMcpQualificationLimitsV1 | None = None,
) -> HiBobMcpInstallationAuthorityV1:
    catalog = catalog or _catalog()
    mcp = McpInstallationAuthorityV1(
        enabled=enabled,
        tenant_id="tenant-synthetic",
        source_instance_id="hibob:synthetic",
        connector_installation_id="hibob-installation-synthetic",
        installation_generation=generation,
        source_type="hibob",
        protocol_mode="modern",
        server_url=REVIEWED_ENDPOINT,
        credential_reference="secret://hibob/oauth/operator",
        allowed_tool_names=allowed_tools,
        expected_tool_profile_digest=catalog.profile_digest(allowed_tools),
        max_result_bytes=16_384,
    )
    approved_calls = calls or (
        HiBobMcpApprovedCallV1(
            call_id="directory",
            tool_name="approved_directory_read",
            arguments={"scope": "selected-directory"},
            resource_kind="hibob_mcp_selected_read",
            resource_id="directory:selected",
        ),
        HiBobMcpApprovedCallV1(
            call_id="tasks",
            tool_name="approved_task_read",
            arguments={"scope": "selected-tasks"},
            resource_kind="hibob_mcp_selected_read",
            resource_id="tasks:selected",
        ),
    )
    return HiBobMcpInstallationAuthorityV1(
        mcp=mcp,
        reviewed_server_url=REVIEWED_ENDPOINT,
        expected_company_id=company_id,
        verified_oauth_principal=HiBobMcpVerifiedOAuthPrincipalV1(
            company_id=principal_company_id,
            principal_id="bob-user-synthetic",
            email="operator@example.invalid",
        ),
        approved_read_tool_names=allowed_tools,
        approved_calls=approved_calls,
        limits=limits or HiBobMcpQualificationLimitsV1(max_requests=4),
    )


class _Client:
    def __init__(
        self,
        catalog: McpToolCatalogV1,
        *,
        execution_catalogs: tuple[McpToolCatalogV1, ...] | None = None,
    ) -> None:
        self.catalog = catalog
        self.execution_catalogs = execution_catalogs
        self.results = cast(dict[str, dict[str, JsonValue]], json.loads(FIXTURE.read_bytes()))
        self.calls: list[tuple[str, dict[str, object]]] = []

    async def discover(self) -> McpToolCatalogV1:
        return self.catalog

    async def execute(self, tool_name: str, arguments: dict[str, object]) -> McpExecutionV1:
        call_index = len(self.calls)
        self.calls.append((tool_name, arguments))
        result = self.results["directory" if tool_name == TOOLS[0] else "tasks"]
        return McpExecutionV1(
            catalog=(
                self.execution_catalogs[call_index]
                if self.execution_catalogs is not None
                else self.catalog
            ),
            result=result,
            derived_structured_content=result.get("structuredContent"),
        )


def _run(
    authority: HiBobMcpInstallationAuthorityV1,
    client: _Client,
    *,
    objects: InMemoryRawObjectStore | None = None,
    broker: InMemoryRawBroker | None = None,
):
    objects = objects or InMemoryRawObjectStore()
    broker = broker or InMemoryRawBroker()
    result = asyncio.run(
        HiBobMcpQualifierV1(
            authority,
            client,
            objects=objects,
            broker=broker,
        ).capture(observed_at=NOW)
    )
    return result, objects, broker


def test_hibob_mcp_custodies_every_preapproved_call_without_claiming_semantics() -> None:
    catalog = _catalog()
    authority = _authority(catalog=catalog)
    result, objects, broker = _run(authority, _Client(catalog))

    assert result.manifest.company_id == "company-synthetic"
    assert result.manifest.principal_id == "bob-user-synthetic"
    assert result.manifest.call_ids == ("directory", "tasks")
    assert result.manifest.disposition == "captured_pending_live_schema_qualification"
    assert result.manifest.lifecycle_complete is False
    assert result.manifest.semantic_mapping_qualified is False
    assert objects.write_count == 2
    assert broker.publish_count == 2
    assert [item.call_id for item in result.captures] == ["directory", "tasks"]
    assert result.captures[0].exchange.result == _Client(catalog).results["directory"]


def test_hibob_mcp_replay_is_deterministic_and_does_not_call_provider() -> None:
    catalog = _catalog()
    authority = _authority(catalog=catalog)
    result, objects, _ = _run(authority, _Client(catalog))
    raw = tuple(
        objects.read(item.receipt.custody.object_receipt.object_key) for item in result.captures
    )

    digests = tuple(item.receipt.exchange_digest for item in result.captures)
    replay = replay_hibob_mcp_qualification_v1(
        authority,
        raw,
        expected_exchange_digests=digests,
    )

    assert replay.manifest == result.manifest
    assert tuple(item.exchange for item in replay.captures) == tuple(
        item.exchange for item in result.captures
    )

    with pytest.raises(McpIngestionError, match="replay authority changed"):
        replay_hibob_mcp_qualification_v1(
            _authority(catalog=catalog, generation=5),
            raw,
            expected_exchange_digests=digests,
        )

    tampered = json.loads(raw[0])
    tampered["result"] = {"content": [{"type": "text", "text": "changed"}]}
    tampered_raw = json.dumps(
        tampered,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    with pytest.raises(McpIngestionError, match="custody digest changed"):
        replay_hibob_mcp_qualification_v1(
            authority,
            (tampered_raw, raw[1]),
            expected_exchange_digests=digests,
        )


def test_hibob_mcp_discovery_ignores_unselected_tools_in_live_and_replay_manifest() -> None:
    selected_catalog = _catalog()
    discovery_catalog = selected_catalog.model_copy(
        update={"tools": (*selected_catalog.tools, _tool("unselected_fixture_tool"))}
    )
    authority = _authority(catalog=selected_catalog)
    result, objects, _ = _run(
        authority,
        _Client(
            discovery_catalog,
            execution_catalogs=(selected_catalog, selected_catalog),
        ),
    )
    raw = tuple(
        objects.read(item.receipt.custody.object_receipt.object_key) for item in result.captures
    )

    replay = replay_hibob_mcp_qualification_v1(
        authority,
        raw,
        expected_exchange_digests=tuple(item.receipt.exchange_digest for item in result.captures),
    )

    assert result.manifest.tool_catalog_digest == selected_catalog.digest
    assert result.manifest == replay.manifest


def test_hibob_mcp_rejects_inconsistent_call_exchange_catalog_identity() -> None:
    selected_catalog = _catalog()
    changed_catalog = selected_catalog.model_copy(
        update={"tools": (*selected_catalog.tools, _tool("unselected_fixture_tool"))}
    )
    authority = _authority(catalog=selected_catalog)

    with pytest.raises(McpIngestionError, match="inconsistent catalog identity"):
        _run(
            authority,
            _Client(
                selected_catalog,
                execution_catalogs=(selected_catalog, changed_catalog),
            ),
        )


def test_hibob_mcp_binds_company_principal_generation_endpoint_and_source() -> None:
    catalog = _catalog()
    authority = _authority(catalog=catalog)

    with pytest.raises(ValueError, match="company"):
        _authority(catalog=catalog, principal_company_id="different-company")
    with pytest.raises(ValidationError):
        HiBobMcpInstallationAuthorityV1.model_validate(
            {**authority.model_dump(), "authorization_mode": "service_user"}, strict=True
        )
    with pytest.raises(ValueError, match="changed from reviewed authority"):
        HiBobMcpInstallationAuthorityV1(
            **{
                **authority.model_dump(),
                "mcp": authority.mcp.model_copy(
                    update={"server_url": "https://example.invalid/mcp"}
                ),
            }
        )
    with pytest.raises(ValueError, match="HiBob source type"):
        HiBobMcpInstallationAuthorityV1(
            **{
                **authority.model_dump(),
                "mcp": authority.mcp.model_copy(update={"source_type": "other"}),
            }
        )
    with pytest.raises(ValueError, match="pinned"):
        HiBobMcpInstallationAuthorityV1(
            **{
                **authority.model_dump(),
                "mcp": authority.mcp.model_copy(update={"expected_tool_profile_digest": None}),
            }
        )
    with pytest.raises(ValueError, match="modern"):
        HiBobMcpInstallationAuthorityV1(
            **{
                **authority.model_dump(),
                "mcp": authority.mcp.model_copy(update={"protocol_mode": "legacy"}),
            }
        )


@pytest.mark.parametrize(
    "endpoint",
    (
        "http://mcp.hibob.example.invalid/provider-free",
        "https://user:pass@mcp.hibob.example.invalid/provider-free",
        "https://mcp.hibob.example.invalid/provider-free?tenant=synthetic",
        "https://mcp.hibob.example.invalid/provider-free#fragment",
    ),
)
def test_hibob_mcp_rejects_unreviewable_endpoint_forms(endpoint: str) -> None:
    authority = _authority()
    payload = authority.model_dump(mode="json")
    payload["mcp"]["server_url"] = endpoint
    payload["reviewed_server_url"] = endpoint
    with pytest.raises(ValidationError):
        HiBobMcpInstallationAuthorityV1.model_validate(payload, strict=True)


def test_hibob_mcp_rejects_disabled_authority_schema_drift_and_unknown_tools() -> None:
    catalog = _catalog()
    with pytest.raises(ValueError, match="enabled authority"):
        HiBobMcpQualifierV1(
            _authority(catalog=catalog, enabled=False),
            _Client(catalog),
            objects=InMemoryRawObjectStore(),
            broker=InMemoryRawBroker(),
        )

    changed = _catalog(required=("scope",))
    with pytest.raises(McpIngestionError, match="selected tool profile changed"):
        _run(_authority(catalog=catalog), _Client(changed))

    with pytest.raises(ValueError, match="outside the approved read profile"):
        _authority(
            catalog=catalog,
            calls=(
                HiBobMcpApprovedCallV1(
                    call_id="write",
                    tool_name="update_employee",
                    arguments={},
                    resource_kind="hibob_mcp_selected_read",
                    resource_id="employee:synthetic",
                ),
            ),
        )


def test_hibob_mcp_rejects_request_bounds_before_provider_calls() -> None:
    catalog = _catalog()
    client = _Client(catalog)
    authority = _authority(
        catalog=catalog,
        limits=HiBobMcpQualificationLimitsV1(max_requests=1),
    )

    with pytest.raises(ValueError, match="approved call count"):
        HiBobMcpQualifierV1(
            authority,
            client,
            objects=InMemoryRawObjectStore(),
            broker=InMemoryRawBroker(),
        )
    assert client.calls == []


@pytest.mark.parametrize("secret_key", ("authorization", "password", "secret", "token"))
def test_hibob_mcp_rejects_credentials_nested_in_approved_arguments(secret_key: str) -> None:
    approved = _authority(catalog=_catalog()).approved_calls[0]
    payload = approved.model_dump(mode="json")
    payload["arguments"] = {"filter": {secret_key: "must-not-enter-custody"}}

    with pytest.raises(ValidationError, match="cannot contain credentials"):
        HiBobMcpApprovedCallV1.model_validate(payload, strict=True)


def test_hibob_mcp_rejects_result_byte_bound_before_custody() -> None:
    catalog = _catalog()
    authority = _authority(catalog=catalog)
    authority = authority.model_copy(
        update={"mcp": authority.mcp.model_copy(update={"max_result_bytes": 1024})}
    )
    client = _Client(catalog)
    client.results["directory"] = {
        "content": [{"type": "text", "text": "x" * 2000}],
        "isError": False,
    }
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()

    with pytest.raises(McpIngestionError, match="byte bound"):
        _run(authority, client, objects=objects, broker=broker)

    assert objects.write_count == 0
    assert broker.publish_count == 0


def test_hibob_mcp_authority_contract_rejects_unknown_fields() -> None:
    authority = _authority()
    with pytest.raises(ValidationError):
        HiBobMcpInstallationAuthorityV1.model_validate(
            {**authority.model_dump(), "unreviewed": True}, strict=True
        )
