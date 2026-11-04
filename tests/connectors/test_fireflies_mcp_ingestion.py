from __future__ import annotations

import asyncio
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from fyralis.connectors.fireflies import (
    FirefliesCoverageModeV1,
    FirefliesInstallationConfigV1,
    FirefliesMcpIngestionV1,
    FirefliesMcpInstallationAuthorityV1,
    FirefliesMcpShapeError,
    FirefliesTranscriptHydrationV1,
    fireflies_mcp_native_capture_v1,
    fireflies_transcript_query_digest_v1,
    normalize_fireflies_transcript_capture_v1,
)
from fyralis.connectors.fireflies.custody import fireflies_transcript_capture_bytes_v1
from fyralis.connectors.http import EnvironmentSecretReferenceV1
from fyralis.connectors.mcp import (
    McpExecutionV1,
    McpIngestionError,
    McpInstallationAuthorityV1,
    McpToolCatalogV1,
    McpToolDefinitionV1,
    deserialize_mcp_exchange_v1,
)
from fyralis.connectors.runtime import InMemoryRawBroker, InMemoryRawObjectStore

NOW = datetime(2026, 11, 4, 10, tzinfo=UTC)
FIXTURES = Path(__file__).parent / "fixtures" / "fireflies" / "contracts_v1"


def _transcript() -> dict[str, object]:
    provider = json.loads((FIXTURES / "transcript_full.json").read_bytes())
    return provider["data"]["transcript"]


def _catalog(*, transcript_required: tuple[str, ...] = ("transcriptId",)) -> McpToolCatalogV1:
    return McpToolCatalogV1(
        protocol_version="2025-11-25",
        server_name="fireflies",
        server_version="fixture-1",
        tools=(
            McpToolDefinitionV1(
                name="get_user",
                input_schema={"type": "object", "properties": {}, "additionalProperties": False},
                annotations={"readOnlyHint": True},
            ),
            McpToolDefinitionV1(
                name="get_transcripts",
                input_schema={
                    "type": "object",
                    "properties": {
                        "limit": {"type": "integer"},
                        "cursor": {"type": "string"},
                    },
                    "required": ["limit"],
                    "additionalProperties": False,
                },
                annotations={"readOnlyHint": True},
            ),
            McpToolDefinitionV1(
                name="get_transcript",
                input_schema={
                    "type": "object",
                    "properties": {"transcriptId": {"type": "string"}},
                    "required": list(transcript_required),
                    "additionalProperties": False,
                },
                annotations={"readOnlyHint": True},
            ),
        ),
    )


def _authority(
    *,
    expected_user_id: str = "user-synthetic",
    generation: int = 3,
    catalog: McpToolCatalogV1 | None = None,
) -> FirefliesMcpInstallationAuthorityV1:
    catalog = catalog or _catalog()
    source = FirefliesInstallationConfigV1(
        enabled=True,
        tenant_id="tenant-synthetic",
        source_instance_id="fireflies:synthetic",
        connector_installation_id="fireflies-installation-synthetic",
        installation_generation=generation,
        credential_reference=EnvironmentSecretReferenceV1(variable_name="FIREFLIES_API_KEY"),
        expected_user_id=expected_user_id,
        coverage_mode=FirefliesCoverageModeV1.PRINCIPAL_ACCESSIBLE,
    )
    mcp = McpInstallationAuthorityV1(
        enabled=True,
        tenant_id=source.tenant_id,
        source_instance_id=source.source_instance_id,
        connector_installation_id=source.connector_installation_id,
        installation_generation=source.installation_generation,
        source_type="fireflies",
        server_url="https://api.fireflies.ai/mcp",
        credential_reference="secret://environment/FIREFLIES_MCP_TOKEN",
        allowed_tool_names=("get_transcript", "get_transcripts", "get_user"),
        expected_tool_profile_digest=catalog.profile_digest(
            ("get_transcript", "get_transcripts", "get_user")
        ),
    )
    return FirefliesMcpInstallationAuthorityV1(source=source, mcp=mcp)


class _Client:
    def __init__(
        self,
        catalog: McpToolCatalogV1,
        *,
        user_id: str = "user-synthetic",
        transcript: dict[str, object] | None = None,
    ) -> None:
        self.catalog = catalog
        self.user_id = user_id
        self.transcript = transcript or _transcript()
        self.calls: list[tuple[str, dict[str, object]]] = []

    async def discover(self) -> McpToolCatalogV1:
        return self.catalog

    async def execute(self, tool_name: str, arguments: dict[str, object]) -> McpExecutionV1:
        self.calls.append((tool_name, arguments))
        if tool_name == "get_user":
            structured: object = {
                "user": {
                    "user_id": self.user_id,
                    "name": "Synthetic Operator",
                    "email": "operator@example.invalid",
                    "is_admin": True,
                }
            }
        elif tool_name == "get_transcripts":
            structured = {
                "transcripts": [{"id": self.transcript["id"], "date": self.transcript["date"]}],
                "nextCursor": None,
            }
        elif tool_name == "get_transcript":
            structured = {"transcript": self.transcript}
        else:  # pragma: no cover - the authority prevents this path
            raise AssertionError(tool_name)
        return McpExecutionV1(
            catalog=self.catalog,
            result={
                "content": [{"type": "text", "text": "sanitized Fireflies fixture"}],
                "structuredContent": structured,
                "isError": False,
            },
            derived_structured_content=structured,  # type: ignore[arg-type]
        )


def _run(
    authority: FirefliesMcpInstallationAuthorityV1,
    client: _Client,
) -> tuple[object, InMemoryRawObjectStore, InMemoryRawBroker]:
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()
    result = asyncio.run(
        FirefliesMcpIngestionV1(
            authority,
            client,
            objects=objects,
            broker=broker,
        ).ingest(observed_at=NOW)
    )
    return result, objects, broker


def test_fireflies_mcp_custodies_exact_exchanges_before_reusing_native_normalization() -> None:
    catalog = _catalog()
    authority = _authority(catalog=catalog)
    result, objects, broker = _run(authority, _Client(catalog))

    assert result.manifest.complete is True
    assert result.manifest.transcript_ids == ("meeting-synthetic-001",)
    assert [name for name, _ in result.call_receipts] == [
        "get_user",
        "get_transcripts",
        "get_transcript",
    ]
    assert objects.write_count == 3
    assert broker.publish_count == 3
    assert result.transcripts[0].dossier.transcript_id == "meeting-synthetic-001"

    native = normalize_fireflies_transcript_capture_v1(result.transcripts[0].native_capture)
    assert native == result.transcripts[0].dossier
    assert native.transcript_sections[0].content.startswith("[00:00:01.200] Synthetic Operator:")
    transcript_receipt = result.call_receipts[-1][1]
    replayed_exchange = deserialize_mcp_exchange_v1(
        objects.read(transcript_receipt.custody.object_receipt.object_key)
    )
    replayed_capture = fireflies_mcp_native_capture_v1(
        replayed_exchange,
        result.transcripts[0].reference,
        authority,
    )
    assert replayed_capture == result.transcripts[0].native_capture
    assert normalize_fireflies_transcript_capture_v1(replayed_capture) == native


def test_fireflies_mcp_and_graphql_fixture_preserve_the_same_meeting_semantics() -> None:
    catalog = _catalog()
    authority = _authority(catalog=catalog)
    result, _, _ = _run(authority, _Client(catalog))
    provider_response = (FIXTURES / "transcript_full.json").read_bytes()
    transcript = _transcript()
    graphql_capture = fireflies_transcript_capture_bytes_v1(
        FirefliesTranscriptHydrationV1(
            installation_generation=authority.source.installation_generation,
            transcript_id=str(transcript["id"]),
            discovered_created_at_milliseconds=int(transcript["date"]),
            query_digest=fireflies_transcript_query_digest_v1(),
            variables={"transcriptId": str(transcript["id"])},
            provider_response=provider_response,
            provider_response_digest=hashlib.sha256(provider_response).hexdigest(),
        ),
        authority.source,
    )
    graphql = normalize_fireflies_transcript_capture_v1(graphql_capture)
    mcp = result.transcripts[0].dossier

    assert mcp.header == graphql.header
    assert mcp.sentences == graphql.sentences
    assert mcp.transcript_sections == graphql.transcript_sections
    assert mcp.provider_analysis == graphql.provider_analysis
    assert mcp.transcript_revision_digest == graphql.transcript_revision_digest
    assert mcp.analysis_revision_digest == graphql.analysis_revision_digest
    assert mcp.dossier_digest == graphql.dossier_digest


def test_fireflies_mcp_rejects_unexpected_principal_before_listing_transcripts() -> None:
    catalog = _catalog()
    client = _Client(catalog, user_id="different-user")

    with pytest.raises(McpIngestionError, match="unexpected principal"):
        _run(_authority(catalog=catalog), client)

    assert client.calls == [("get_user", {})]


def test_fireflies_mcp_rejects_unqualified_result_shape_after_preserving_exact_exchange() -> None:
    catalog = _catalog()
    client = _Client(catalog)
    original_execute = client.execute

    async def malformed(tool_name: str, arguments: dict[str, object]) -> McpExecutionV1:
        execution = await original_execute(tool_name, arguments)
        if tool_name == "get_transcripts":
            structured = {"items": []}
            return execution.model_copy(
                update={
                    "result": {**execution.result, "structuredContent": structured},
                    "derived_structured_content": structured,
                }
            )
        return execution

    client.execute = malformed  # type: ignore[method-assign]
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()

    with pytest.raises(FirefliesMcpShapeError, match="transcript list"):
        asyncio.run(
            FirefliesMcpIngestionV1(
                _authority(catalog=catalog), client, objects=objects, broker=broker
            ).ingest(observed_at=NOW)
        )

    assert objects.write_count == 2
    assert broker.publish_count == 2


def test_fireflies_mcp_exhausts_qualified_cursors_before_hydration() -> None:
    catalog = _catalog()
    client = _Client(catalog)
    original_execute = client.execute

    async def paginated(tool_name: str, arguments: dict[str, object]) -> McpExecutionV1:
        execution = await original_execute(tool_name, arguments)
        if tool_name != "get_transcripts":
            return execution
        if "cursor" not in arguments:
            structured: object = {"transcripts": [], "nextCursor": "page-2"}
        else:
            transcript = _transcript()
            structured = {
                "transcripts": [{"id": transcript["id"], "date": transcript["date"]}],
                "nextCursor": None,
            }
        return execution.model_copy(
            update={
                "result": {**execution.result, "structuredContent": structured},
                "derived_structured_content": structured,
            }
        )

    client.execute = paginated  # type: ignore[method-assign]
    result, _, _ = _run(_authority(catalog=catalog), client)

    assert result.manifest.complete is True
    assert [call for call in client.calls if call[0] == "get_transcripts"] == [
        ("get_transcripts", {"limit": 50}),
        ("get_transcripts", {"limit": 50, "cursor": "page-2"}),
    ]
    assert result.manifest.transcript_ids == ("meeting-synthetic-001",)


@pytest.mark.parametrize("field", ["id", "date"])
def test_fireflies_mcp_rejects_hydration_that_conflicts_with_discovery(field: str) -> None:
    catalog = _catalog()
    transcript = _transcript()
    transcript[field] = "meeting-different" if field == "id" else int(transcript["date"]) + 1
    client = _Client(catalog, transcript=transcript)
    original_execute = client.execute

    async def conflict(tool_name: str, arguments: dict[str, object]) -> McpExecutionV1:
        execution = await original_execute(tool_name, arguments)
        if tool_name == "get_transcripts":
            expected = _transcript()
            structured = {
                "transcripts": [{"id": expected["id"], "date": expected["date"]}],
                "nextCursor": None,
            }
            return execution.model_copy(
                update={
                    "result": {**execution.result, "structuredContent": structured},
                    "derived_structured_content": structured,
                }
            )
        return execution

    client.execute = conflict  # type: ignore[method-assign]

    with pytest.raises(FirefliesMcpShapeError, match="does not match discovery"):
        _run(_authority(catalog=catalog), client)


def test_fireflies_mcp_selected_tool_schema_is_pinned_and_write_tools_are_forbidden() -> None:
    catalog = _catalog()
    changed = _catalog(transcript_required=())
    authority = _authority(catalog=catalog)

    with pytest.raises(McpIngestionError, match="tool profile changed"):
        _run(authority, _Client(changed))

    with pytest.raises(ValueError, match="exact read-only tool set"):
        FirefliesMcpInstallationAuthorityV1(
            source=authority.source,
            mcp=McpInstallationAuthorityV1(
                **{
                    **authority.mcp.model_dump(),
                    "allowed_tool_names": (
                        *authority.mcp.allowed_tool_names,
                        "delete_transcript",
                    ),
                }
            ),
        )


def test_fireflies_mcp_generation_must_match_native_authority() -> None:
    authority = _authority()

    with pytest.raises(ValueError, match="does not match generic MCP authority"):
        FirefliesMcpInstallationAuthorityV1(
            source=authority.source,
            mcp=authority.mcp.model_copy(update={"installation_generation": 4}),
        )

    with pytest.raises(ValueError, match="pinned read-tool profile"):
        FirefliesMcpInstallationAuthorityV1(
            source=authority.source,
            mcp=authority.mcp.model_copy(update={"expected_tool_profile_digest": None}),
        )


def test_fireflies_mcp_replay_is_deterministic_for_same_qualified_results() -> None:
    catalog = _catalog()
    authority = _authority(catalog=catalog)

    first, _, _ = _run(authority, _Client(catalog))
    second, _, _ = _run(authority, _Client(catalog))

    assert first.manifest == second.manifest
    assert first.transcripts == second.transcripts
    assert [receipt for _, receipt in first.call_receipts] == [
        receipt for _, receipt in second.call_receipts
    ]
