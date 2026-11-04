from __future__ import annotations

import asyncio
import hashlib
from datetime import UTC, datetime
from pathlib import Path

import pytest
from pydantic import ValidationError

from fyralis.connectors.ashby import (
    ASHBY_MCP_READ_TOOLS,
    AshbyMcpApprovedReadV1,
    AshbyMcpIngestionV1,
    AshbyMcpInstallationAuthorityV1,
    AshbyMcpReadDispositionV1,
    AshbyMcpRunResultV1,
    replay_ashby_mcp_exchanges_v1,
)
from fyralis.connectors.mcp import (
    McpExecutionV1,
    McpIngestionError,
    McpInstallationAuthorityV1,
    McpToolCatalogV1,
    McpToolDefinitionV1,
)
from fyralis.connectors.runtime import InMemoryRawBroker, InMemoryRawObjectStore

NOW = datetime(2026, 11, 4, 14, tzinfo=UTC)
FIXTURES = Path(__file__).parent / "fixtures" / "ashby" / "contracts_v1"


def _catalog() -> McpToolCatalogV1:
    return McpToolCatalogV1.model_validate_json((FIXTURES / "catalog.json").read_bytes())


def _reads() -> tuple[AshbyMcpApprovedReadV1, ...]:
    return (
        AshbyMcpApprovedReadV1(
            call_id="job-001-details",
            surface="jobs_and_hiring_teams",
            resource_id="job-001",
            tool_name="get_record_details",
            arguments={"syntheticApprovedSelection": "job-001"},
        ),
        AshbyMcpApprovedReadV1(
            call_id="posting-001-details",
            surface="job_postings",
            resource_id="posting-001",
            tool_name="get_record_details",
            arguments={"syntheticApprovedSelection": "posting-001"},
        ),
        AshbyMcpApprovedReadV1(
            call_id="candidate-001-profile",
            surface="candidates_feedback_and_notes",
            resource_id="candidate-001",
            tool_name="get_candidate",
            arguments={"syntheticApprovedSelection": "candidate-001"},
        ),
        AshbyMcpApprovedReadV1(
            call_id="application-001-details",
            surface="applications_and_stages",
            resource_id="application-001",
            tool_name="get_record_details",
            arguments={"syntheticApprovedSelection": "application-001"},
        ),
        AshbyMcpApprovedReadV1(
            call_id="application-001-plan",
            surface="interview_plans",
            resource_id="application-001",
            tool_name="get_interview_plan",
            arguments={"syntheticApprovedSelection": "application-001"},
        ),
        AshbyMcpApprovedReadV1(
            call_id="interview-001-details",
            surface="interviews_and_hiring_teams",
            resource_id="interview-001",
            tool_name="get_interview_details",
            arguments={"syntheticApprovedSelection": "interview-001"},
        ),
        AshbyMcpApprovedReadV1(
            call_id="offer-001-details",
            surface="offers",
            resource_id="offer-001",
            tool_name="get_record_details",
            arguments={"syntheticApprovedSelection": "offer-001"},
        ),
    )


def _authority(
    *,
    catalog: McpToolCatalogV1 | None = None,
    reads: tuple[AshbyMcpApprovedReadV1, ...] | None = None,
    max_requests: int = 32,
    max_argument_bytes: int = 65_536,
    verified_organization_id: str = "organization-synthetic",
    verified_principal_id: str = "user-synthetic",
) -> AshbyMcpInstallationAuthorityV1:
    catalog = catalog or _catalog()
    mcp = McpInstallationAuthorityV1(
        enabled=True,
        tenant_id="tenant-synthetic",
        source_instance_id="ashby:synthetic",
        connector_installation_id="ashby-installation-synthetic",
        installation_generation=2,
        source_type="ashby",
        protocol_mode="modern",
        server_url="https://mcp.ashbyhq.com/mcp/v1",
        credential_reference="secret://ashby/oauth/user-synthetic",
        allowed_tool_names=ASHBY_MCP_READ_TOOLS,
        expected_tool_profile_digest=catalog.profile_digest(ASHBY_MCP_READ_TOOLS),
    )
    return AshbyMcpInstallationAuthorityV1(
        mcp=mcp,
        expected_organization_id="organization-synthetic",
        expected_principal_id="user-synthetic",
        verified_organization_id=verified_organization_id,
        verified_principal_id=verified_principal_id,
        approved_reads=reads or _reads(),
        max_requests=max_requests,
        max_argument_bytes=max_argument_bytes,
    )


class _Client:
    def __init__(
        self,
        catalog: McpToolCatalogV1 | None = None,
        *,
        discovery_catalog: McpToolCatalogV1 | None = None,
        execution_catalogs: tuple[McpToolCatalogV1, ...] | None = None,
    ) -> None:
        self.catalog = catalog or _catalog()
        self.discovery_catalog = discovery_catalog or self.catalog
        self.execution_catalogs = execution_catalogs
        self.calls: list[tuple[str, dict[str, object]]] = []

    async def discover(self) -> McpToolCatalogV1:
        return self.discovery_catalog

    async def execute(self, tool_name: str, arguments: dict[str, object]) -> McpExecutionV1:
        execution_catalog = (
            self.execution_catalogs[len(self.calls)]
            if self.execution_catalogs is not None
            else self.catalog
        )
        self.calls.append((tool_name, arguments))
        structured = {
            "fixture": "opaque-sanitized-ashby-result",
            "selection": arguments["syntheticApprovedSelection"],
        }
        return McpExecutionV1(
            catalog=execution_catalog,
            result={
                "content": [{"type": "text", "text": "sanitized Ashby fixture"}],
                "structuredContent": structured,
                "isError": False,
            },
            derived_structured_content=structured,
        )


def _catalog_with_unselected_write_tool() -> McpToolCatalogV1:
    catalog = _catalog()
    return McpToolCatalogV1(
        protocol_version=catalog.protocol_version,
        server_name=catalog.server_name,
        server_version=catalog.server_version,
        tools=(
            *catalog.tools,
            McpToolDefinitionV1(
                name="create_candidate",
                input_schema={"type": "object", "additionalProperties": True},
                annotations={"readOnlyHint": False},
            ),
        ),
    )


def _run(
    authority: AshbyMcpInstallationAuthorityV1,
    client: _Client,
) -> tuple[AshbyMcpRunResultV1, InMemoryRawObjectStore, InMemoryRawBroker]:
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()
    result = asyncio.run(
        AshbyMcpIngestionV1(authority, client, objects=objects, broker=broker).ingest(
            observed_at=NOW
        )
    )
    return result, objects, broker


def test_ashby_mcp_custodies_preapproved_reads_and_marks_snapshot_incomplete() -> None:
    result, objects, broker = _run(_authority(), _Client())

    assert result.manifest.coverage_scope == "verified_user"
    assert result.manifest.semantic_mapping_qualified is False
    assert result.manifest.organization_complete is False
    assert result.manifest.inventory_complete is False
    assert result.manifest.lifecycle_complete is False
    assert result.manifest.expected_organization_id == "organization-synthetic"
    assert result.manifest.expected_principal_id == "user-synthetic"
    assert result.manifest.verified_organization_id == "organization-synthetic"
    assert result.manifest.verified_principal_id == "user-synthetic"
    assert result.manifest.surfaces == tuple(item.surface for item in _reads())
    assert objects.write_count == len(_reads())
    assert broker.publish_count == len(_reads())
    assert tuple(item.approved_read for item in result.dispositions) == _reads()
    assert all(item.status == "custodied_unmapped" for item in result.dispositions)


def test_ashby_mcp_preserves_opaque_results_without_claiming_semantic_mapping() -> None:
    result, objects, _ = _run(_authority(reads=(_reads()[2],)), _Client())

    assert result.dispositions[0].surface == "candidates_feedback_and_notes"
    assert result.dispositions[0].status == "custodied_unmapped"
    assert result.dispositions[0].exchange_digest == result.manifest.exchange_digests[0]
    assert objects.write_count == 1
    assert result.exchanges[0].derived_structured_content == {
        "fixture": "opaque-sanitized-ashby-result",
        "selection": "candidate-001",
    }


def test_ashby_mcp_profile_drift_and_write_capabilities_fail_closed() -> None:
    catalog = _catalog()
    changed_tool = catalog.tools[-1].model_copy(
        update={"input_schema": {"type": "object", "properties": {}}}
    )
    changed = catalog.model_copy(update={"tools": (*catalog.tools[:-1], changed_tool)})

    with pytest.raises(McpIngestionError, match="selected tool profile changed"):
        _run(_authority(catalog=catalog), _Client(changed))

    with pytest.raises(ValidationError, match="exact approved read-tool set"):
        AshbyMcpInstallationAuthorityV1(
            **{
                **_authority().model_dump(),
                "mcp": {
                    **_authority().mcp.model_dump(),
                    "allowed_tool_names": (*ASHBY_MCP_READ_TOOLS, "change_application_stage"),
                },
            }
        )


@pytest.mark.parametrize(
    ("organization", "principal", "message"),
    [
        ("different-organization", "user-synthetic", "organization"),
        ("organization-synthetic", "different-user", "principal"),
    ],
)
def test_ashby_mcp_requires_independent_oauth_authority_match(
    organization: str, principal: str, message: str
) -> None:
    with pytest.raises(ValidationError, match=message):
        _authority(
            verified_organization_id=organization,
            verified_principal_id=principal,
        )


def test_ashby_mcp_approved_reads_are_exact_unique_and_bounded() -> None:
    with pytest.raises(ValidationError, match="repeated an approved read"):
        _authority(reads=(_reads()[0], _reads()[0]))

    invalid = _reads()[0].model_copy(update={"tool_name": "get_candidate"})
    with pytest.raises(ValidationError, match="incompatible with its recruiting surface"):
        _authority(reads=(invalid,))

    same_operation = _reads()[0].model_copy(update={"call_id": "different-call-label"})
    with pytest.raises(ValidationError, match="repeated an approved read"):
        _authority(reads=(_reads()[0], same_operation))

    with pytest.raises(ValidationError, match="cannot contain credentials"):
        AshbyMcpApprovedReadV1(
            call_id="unsafe",
            surface="jobs_and_hiring_teams",
            resource_id="job-001",
            tool_name="get_record_details",
            arguments={"filters": {"token": "must-not-enter-custody"}},
        )

    with pytest.raises(ValidationError, match="approved reads exceed the request bound"):
        _authority(max_requests=1, reads=_reads()[:2])

    oversized = _reads()[0].model_copy(
        update={"arguments": {"syntheticApprovedSelection": "x" * 300}}
    )
    with pytest.raises(ValidationError, match="arguments exceed the byte bound"):
        _authority(reads=(oversized,), max_argument_bytes=256)


def _custodied_exchange_bytes(
    result: AshbyMcpRunResultV1, objects: InMemoryRawObjectStore
) -> tuple[bytes, ...]:
    return tuple(
        objects.read(receipt.custody.object_receipt.object_key)
        for _, receipt in result.call_receipts
    )


def _custodied_exchange_digests(result: AshbyMcpRunResultV1) -> tuple[str, ...]:
    return tuple(receipt.exchange_digest for _, receipt in result.call_receipts)


def test_ashby_mcp_replays_exact_custody_without_a_provider_call() -> None:
    authority = _authority(reads=(_reads()[2],))
    client = _Client()
    live, objects, _ = _run(authority, client)
    raw = _custodied_exchange_bytes(live, objects)
    digests = _custodied_exchange_digests(live)
    client.calls.clear()

    replayed = replay_ashby_mcp_exchanges_v1(authority, raw, expected_exchange_digests=digests)

    assert client.calls == []
    assert replayed.manifest == live.manifest
    assert replayed.dispositions == live.dispositions
    assert replayed.exchanges == live.exchanges
    assert (
        replay_ashby_mcp_exchanges_v1(authority, raw, expected_exchange_digests=digests) == replayed
    )


def test_ashby_mcp_live_and_replay_use_the_captured_call_catalog_identity() -> None:
    selected_catalog = _catalog()
    discovery_catalog = _catalog_with_unselected_write_tool()
    authority = _authority(catalog=selected_catalog, reads=_reads()[:2])
    live, objects, _ = _run(
        authority,
        _Client(selected_catalog, discovery_catalog=discovery_catalog),
    )
    raw = _custodied_exchange_bytes(live, objects)
    digests = _custodied_exchange_digests(live)

    replayed = replay_ashby_mcp_exchanges_v1(
        authority,
        raw,
        expected_exchange_digests=digests,
    )

    assert live.catalog.digest == discovery_catalog.digest
    assert live.manifest.tool_catalog_digest == selected_catalog.digest
    assert live.manifest == replayed.manifest
    assert live.dispositions == replayed.dispositions


def test_ashby_mcp_rejects_inconsistent_call_catalogs_before_second_custody() -> None:
    selected_catalog = _catalog()
    changed_catalog = _catalog_with_unselected_write_tool()
    authority = _authority(catalog=selected_catalog, reads=_reads()[:2])
    client = _Client(
        selected_catalog,
        execution_catalogs=(selected_catalog, changed_catalog),
    )
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()

    with pytest.raises(McpIngestionError, match="changed catalog or observation identity"):
        asyncio.run(
            AshbyMcpIngestionV1(
                authority,
                client,
                objects=objects,
                broker=broker,
            ).ingest(observed_at=NOW)
        )

    assert objects.write_count == 1
    assert broker.publish_count == 1


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("installation_generation", 99, "authority changed"),
        ("arguments", {"different": True}, "approved call or order changed"),
        ("tool_profile_digest", "0" * 64, "selected tool profile changed"),
    ],
)
def test_ashby_mcp_replay_rejects_authority_argument_and_profile_conflicts(
    field: str, value: object, message: str
) -> None:
    authority = _authority(reads=(_reads()[2],))
    live, _, _ = _run(authority, _Client())
    changed = live.exchanges[0].model_copy(update={field: value}).serialize()

    with pytest.raises(McpIngestionError, match=message):
        replay_ashby_mcp_exchanges_v1(
            authority,
            (changed,),
            expected_exchange_digests=(hashlib.sha256(changed).hexdigest(),),
        )


def test_ashby_mcp_replay_rejects_order_catalog_and_byte_tampering() -> None:
    authority = _authority(reads=_reads()[:2])
    live, objects, _ = _run(authority, _Client())
    raw = _custodied_exchange_bytes(live, objects)
    digests = _custodied_exchange_digests(live)

    with pytest.raises(McpIngestionError, match="approved call or order changed"):
        replay_ashby_mcp_exchanges_v1(
            authority,
            tuple(reversed(raw)),
            expected_exchange_digests=tuple(reversed(digests)),
        )

    changed_definition = live.exchanges[0].tool_definition.model_copy(
        update={"name": "get_candidate"}
    )
    changed_tool = live.exchanges[0].model_copy(update={"tool_definition": changed_definition})
    changed_tool_bytes = changed_tool.serialize()
    with pytest.raises(McpIngestionError, match="approved call or order changed"):
        replay_ashby_mcp_exchanges_v1(
            authority,
            (changed_tool_bytes, raw[1]),
            expected_exchange_digests=(
                hashlib.sha256(changed_tool_bytes).hexdigest(),
                digests[1],
            ),
        )

    inconsistent = live.exchanges[1].model_copy(update={"tool_catalog_digest": "0" * 64})
    inconsistent_bytes = inconsistent.serialize()
    with pytest.raises(McpIngestionError, match="catalog or observation is inconsistent"):
        replay_ashby_mcp_exchanges_v1(
            authority,
            (raw[0], inconsistent_bytes),
            expected_exchange_digests=(
                digests[0],
                hashlib.sha256(inconsistent_bytes).hexdigest(),
            ),
        )

    tampered = live.exchanges[0].model_copy(update={"result": {"tampered": True}}).serialize()
    with pytest.raises(McpIngestionError, match="custody digest changed"):
        replay_ashby_mcp_exchanges_v1(
            authority,
            (tampered, raw[1]),
            expected_exchange_digests=digests,
        )


def test_ashby_disposition_contract_rejects_unknown_fields() -> None:
    with pytest.raises(ValidationError):
        AshbyMcpReadDispositionV1.model_validate(
            {
                "approved_read": _reads()[0].model_dump(),
                "surface": "jobs_and_hiring_teams",
                "status": "custodied_unmapped",
                "exchange_digest": "0" * 64,
                "unexpected": True,
            }
        )
