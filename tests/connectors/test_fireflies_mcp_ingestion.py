from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from fyralis.connectors.fireflies import (
    FIREFLIES_MCP_TOOLS,
    FirefliesCoverageModeV1,
    FirefliesInstallationConfigV1,
    FirefliesMcpIngestionV1,
    FirefliesMcpInstallationAuthorityV1,
    FirefliesMcpShapeError,
    FirefliesMeetingDossierV1,
    compare_fireflies_native_mcp_v1,
    fireflies_mcp_principal_v1,
)
from fyralis.connectors.http import EnvironmentSecretReferenceV1
from fyralis.connectors.mcp import (
    McpCapturedExchangeV1,
    McpExecutionV1,
    McpIngestionError,
    McpInstallationAuthorityV1,
    McpToolCatalogV1,
    McpToolDefinitionV1,
    deserialize_mcp_exchange_v1,
)
from fyralis.connectors.runtime import InMemoryRawBroker, InMemoryRawObjectStore

NOW = datetime(2026, 11, 4, 10, tzinfo=UTC)
FROM = datetime(2026, 10, 1, tzinfo=UTC)
TO = datetime(2026, 11, 1, tzinfo=UTC)
FIXTURES = Path(__file__).parent / "fixtures" / "fireflies"


def _catalog(*, transcript_required: tuple[str, ...] = ("transcriptId",)) -> McpToolCatalogV1:
    return McpToolCatalogV1(
        protocol_version="2026-07-28",
        server_name="fireflies",
        server_version="fixture-2",
        tools=(
            McpToolDefinitionV1(
                name="fireflies_get_user",
                input_schema={
                    "type": "object",
                    "properties": {"userId": {"type": "string"}},
                    "additionalProperties": False,
                },
                annotations={"readOnlyHint": True},
            ),
            McpToolDefinitionV1(
                name="fireflies_get_transcripts",
                input_schema={
                    "type": "object",
                    "properties": {
                        "fromDate": {"type": "string"},
                        "toDate": {"type": "string"},
                        "limit": {"type": "integer", "maximum": 50},
                        "skip": {"type": "integer", "minimum": 0},
                        "format": {"type": "string", "enum": ["toon", "json", "text"]},
                    },
                    "required": ["fromDate", "toDate", "limit", "skip", "format"],
                    "additionalProperties": False,
                },
                annotations={"readOnlyHint": True},
            ),
            McpToolDefinitionV1(
                name="fireflies_get_transcript",
                input_schema={
                    "type": "object",
                    "properties": {"transcriptId": {"type": "string"}},
                    "required": list(transcript_required),
                    "additionalProperties": False,
                },
                annotations={"readOnlyHint": True},
            ),
            McpToolDefinitionV1(
                name="fireflies_get_summary",
                input_schema={
                    "type": "object",
                    "properties": {"transcriptId": {"type": "string"}},
                    "required": ["transcriptId"],
                    "additionalProperties": False,
                },
                annotations={"readOnlyHint": True},
            ),
            McpToolDefinitionV1(
                name="fireflies_share_meeting",
                input_schema={"type": "object"},
                annotations={"readOnlyHint": False},
            ),
            McpToolDefinitionV1(
                name="fireflies_fetch",
                input_schema={"type": "object"},
                annotations={"readOnlyHint": True},
            ),
        ),
    )


def _authority(
    *,
    expected_user_id: str = "user-synthetic",
    generation: int = 3,
    catalog: McpToolCatalogV1 | None = None,
    page_size: int = 50,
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
        limits={"page_size": page_size, "max_pages": 4, "max_transcripts": 100, "max_requests": 20},
    )
    mcp = McpInstallationAuthorityV1(
        enabled=True,
        tenant_id=source.tenant_id,
        source_instance_id=source.source_instance_id,
        connector_installation_id=source.connector_installation_id,
        installation_generation=source.installation_generation,
        source_type="fireflies",
        protocol_mode="modern",
        server_url="https://api.fireflies.ai/mcp",
        credential_reference="secret://environment/FIREFLIES_MCP_TOKEN",
        allowed_tool_names=FIREFLIES_MCP_TOOLS,
        expected_tool_profile_digest=catalog.profile_digest(FIREFLIES_MCP_TOOLS),
    )
    return FirefliesMcpInstallationAuthorityV1(source=source, mcp=mcp)


def _reference(transcript_id: str = "meeting-synthetic-001") -> dict[str, object]:
    item = json.loads((FIXTURES / "mcp_transcripts_list_v1.json").read_bytes())[0]
    item["id"] = transcript_id
    return item


def _transcript(transcript_id: str = "meeting-synthetic-001") -> dict[str, object]:
    return {
        "id": transcript_id,
        "dateString": "2026-10-02T00:00:00.000Z",
        "title": "Synthetic review",
        "sentences": [
            {
                "speaker_name": "Synthetic Operator",
                "text": "A bounded provider-free sentence.",
                "start_time": 1.2,
                "end_time": 3.4,
            }
        ],
    }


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
        if tool_name == "fireflies_get_user":
            structured: object = {
                "user_id": self.user_id,
                "name": "Synthetic Operator",
                "email": "operator@example.invalid",
                "is_admin": True,
            }
        elif tool_name == "fireflies_get_transcripts":
            structured = [_reference()]
        elif tool_name == "fireflies_get_transcript":
            structured = {"transcript": self.transcript}
        elif tool_name == "fireflies_get_summary":
            structured = {
                "summary": {
                    "transcript_id": self.transcript["id"],
                    "action_items": "Synthetic action",
                    "overview": "Synthetic overview",
                }
            }
        else:  # pragma: no cover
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
        ).ingest(observed_at=NOW, from_date=FROM, to_date=TO)
    )
    return result, objects, broker


def _plaintext_principal_exchange(text: str) -> McpCapturedExchangeV1:
    catalog = _catalog()
    authority = _authority(catalog=catalog).mcp
    tool = next(item for item in catalog.tools if item.name == "fireflies_get_user")
    return McpCapturedExchangeV1(
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
        source_type=authority.source_type,
        server_url=authority.server_url,
        protocol_version=catalog.protocol_version,
        server_name=catalog.server_name,
        server_version=catalog.server_version,
        tool_catalog_digest=catalog.digest,
        tool_profile_digest=catalog.profile_digest(FIREFLIES_MCP_TOOLS),
        tool_definition=tool,
        resource_kind="fireflies_mcp_principal",
        resource_id="principal-current",
        arguments={},
        result={
            "content": [{"type": "text", "text": text}],
            "isError": False,
        },
        derived_structured_content=None,
        observed_at=NOW,
    )


def test_fireflies_mcp_parses_exact_official_plaintext_principal_shape() -> None:
    text = (FIXTURES / "mcp_user_plaintext_v1.txt").read_text()

    principal = fireflies_mcp_principal_v1(_plaintext_principal_exchange(text))

    assert principal.user_id == "user-synthetic"
    assert principal.email == "operator@example.invalid"
    assert principal.name == "Synthetic Operator"
    assert principal.is_admin is False


@pytest.mark.parametrize(
    ("original", "replacement"),
    (
        ("Is Admin: false", "Is Admin: FALSE"),
        ("Integrations: calendar", "Unknown: value"),
        ("Integrations: calendar", "Is Admin: false"),
        ("Is Admin: false\n", ""),
        ("User Id: user-synthetic", "User Id: user-synthetic "),
    ),
)
def test_fireflies_mcp_rejects_nonexact_plaintext_principal_shape(
    original: str, replacement: str
) -> None:
    exact = (FIXTURES / "mcp_user_plaintext_v1.txt").read_text()
    changed = exact.replace(original, replacement)
    assert changed != exact
    with pytest.raises(FirefliesMcpShapeError, match="principal"):
        fireflies_mcp_principal_v1(_plaintext_principal_exchange(changed))


def test_fireflies_mcp_custodies_split_transcript_and_summary_without_graphql_fabrication() -> None:
    catalog = _catalog()
    result, objects, broker = _run(_authority(catalog=catalog), _Client(catalog))

    assert result.manifest.complete is True
    assert result.manifest.transcript_ids == ("meeting-synthetic-001",)
    assert [name for name, _ in result.call_receipts] == [
        *FIREFLIES_MCP_TOOLS[3:],
        "fireflies_get_transcripts",
        "fireflies_get_transcript",
        "fireflies_get_summary",
    ]
    assert objects.write_count == broker.publish_count == 4
    observation = result.transcripts[0]
    assert observation.reference.transcript_id == "meeting-synthetic-001"
    assert observation.transcript_content["sentences"] == _transcript()["sentences"]
    assert observation.summary_content["action_items"] == "Synthetic action"
    assert "transcript.sentences[].text" in observation.field_availability.available
    assert "transcript.sentences[].raw_text" in observation.field_availability.unavailable
    assert "transcript.privacy" in observation.field_availability.unavailable
    assert "summary.action_items" in observation.field_availability.available
    assert not hasattr(observation, "native_capture")
    assert not hasattr(observation, "dossier")

    transcript_receipt = result.call_receipts[2][1]
    summary_receipt = result.call_receipts[3][1]
    assert (
        deserialize_mcp_exchange_v1(
            objects.read(transcript_receipt.custody.object_receipt.object_key)
        ).tool_definition.name
        == "fireflies_get_transcript"
    )
    assert (
        deserialize_mcp_exchange_v1(
            objects.read(summary_receipt.custody.object_receipt.object_key)
        ).tool_definition.name
        == "fireflies_get_summary"
    )


def test_fireflies_mcp_rejects_unexpected_principal_before_listing_transcripts() -> None:
    catalog = _catalog()
    client = _Client(catalog, user_id="different-user")

    with pytest.raises(McpIngestionError, match="unexpected principal"):
        _run(_authority(catalog=catalog), client)

    assert client.calls == [("fireflies_get_user", {})]


def test_fireflies_mcp_uses_bounded_offset_pages_and_half_open_window() -> None:
    catalog = _catalog()
    client = _Client(catalog)
    original_execute = client.execute

    async def paginated(tool_name: str, arguments: dict[str, object]) -> McpExecutionV1:
        execution = await original_execute(tool_name, arguments)
        if tool_name == "fireflies_get_transcript":
            transcript = _transcript(str(arguments["transcriptId"]))
            structured = {"transcript": transcript}
            return execution.model_copy(
                update={
                    "result": {**execution.result, "structuredContent": structured},
                    "derived_structured_content": structured,
                }
            )
        if tool_name == "fireflies_get_summary":
            structured = {"summary": {"transcript_id": arguments["transcriptId"]}}
            return execution.model_copy(
                update={
                    "result": {**execution.result, "structuredContent": structured},
                    "derived_structured_content": structured,
                }
            )
        if tool_name != "fireflies_get_transcripts":
            return execution
        structured: object = (
            [_reference("meeting-synthetic-000")]
            if arguments["skip"] == 0
            else [_reference()]
            if arguments["skip"] == 1
            else []
        )
        return execution.model_copy(
            update={
                "result": {**execution.result, "structuredContent": structured},
                "derived_structured_content": structured,
            }
        )

    client.execute = paginated  # type: ignore[method-assign]
    result, _, _ = _run(_authority(catalog=catalog, page_size=1), client)

    expected = {
        "fromDate": "2026-10-01",
        "toDate": "2026-11-01",
        "limit": 1,
        "format": "json",
    }
    assert [call for call in client.calls if call[0] == "fireflies_get_transcripts"] == [
        ("fireflies_get_transcripts", {**expected, "skip": 0}),
        ("fireflies_get_transcripts", {**expected, "skip": 1}),
        ("fireflies_get_transcripts", {**expected, "skip": 2}),
    ]
    assert result.manifest.transcript_ids == (
        "meeting-synthetic-000",
        "meeting-synthetic-001",
    )


def test_fireflies_mcp_rejects_full_offset_page_without_novel_identity() -> None:
    catalog = _catalog()
    client = _Client(catalog)
    original_execute = client.execute

    async def repeated(tool_name: str, arguments: dict[str, object]) -> McpExecutionV1:
        execution = await original_execute(tool_name, arguments)
        if tool_name == "fireflies_get_transcripts":
            structured = [_reference()]
            return execution.model_copy(
                update={
                    "result": {**execution.result, "structuredContent": structured},
                    "derived_structured_content": structured,
                }
            )
        return execution

    client.execute = repeated  # type: ignore[method-assign]
    with pytest.raises(FirefliesMcpShapeError, match="no new transcript"):
        _run(_authority(catalog=catalog, page_size=1), client)


def test_fireflies_mcp_rejects_conflicting_duplicate_and_out_of_window_reference() -> None:
    catalog = _catalog()
    client = _Client(catalog)
    original_execute = client.execute

    async def conflict(tool_name: str, arguments: dict[str, object]) -> McpExecutionV1:
        execution = await original_execute(tool_name, arguments)
        if tool_name == "fireflies_get_transcripts":
            item = _reference()
            if arguments["skip"] == 1:
                item["dateString"] = "2026-10-02T00:00:01.000Z"
            structured = [item] if arguments["skip"] < 2 else []
            return execution.model_copy(
                update={
                    "result": {**execution.result, "structuredContent": structured},
                    "derived_structured_content": structured,
                }
            )
        return execution

    client.execute = conflict  # type: ignore[method-assign]
    with pytest.raises(FirefliesMcpShapeError, match="conflicting metadata"):
        _run(_authority(catalog=catalog, page_size=1), client)

    outside = _Client(catalog)
    outside_execute = outside.execute

    async def out_of_window(tool_name: str, arguments: dict[str, object]) -> McpExecutionV1:
        execution = await outside_execute(tool_name, arguments)
        if tool_name == "fireflies_get_transcripts":
            item = _reference()
            item["dateString"] = TO.isoformat()
            structured = [item]
            return execution.model_copy(
                update={
                    "result": {**execution.result, "structuredContent": structured},
                    "derived_structured_content": structured,
                }
            )
        return execution

    outside.execute = out_of_window  # type: ignore[method-assign]
    with pytest.raises(FirefliesMcpShapeError, match="outside the approved window"):
        _run(_authority(catalog=catalog), outside)


def test_fireflies_mcp_rejects_identity_conflicts_after_custody() -> None:
    catalog = _catalog()
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()

    with pytest.raises(FirefliesMcpShapeError, match="does not match discovery"):
        asyncio.run(
            FirefliesMcpIngestionV1(
                _authority(catalog=catalog),
                _Client(catalog, transcript=_transcript("meeting-different")),
                objects=objects,
                broker=broker,
            ).ingest(observed_at=NOW, from_date=FROM, to_date=TO)
        )

    assert objects.write_count == broker.publish_count == 4


def test_fireflies_mcp_selected_profile_is_current_read_only_and_pinned() -> None:
    catalog = _catalog()
    authority = _authority(catalog=catalog)

    assert FIREFLIES_MCP_TOOLS == (
        "fireflies_get_summary",
        "fireflies_get_transcript",
        "fireflies_get_transcripts",
        "fireflies_get_user",
    )
    with pytest.raises(McpIngestionError, match="tool profile changed"):
        _run(authority, _Client(_catalog(transcript_required=())))

    for forbidden in ("get_user", "fireflies_fetch", "fireflies_share_meeting"):
        with pytest.raises(ValueError, match="exact stable read-only tool set"):
            FirefliesMcpInstallationAuthorityV1(
                source=authority.source,
                mcp=McpInstallationAuthorityV1(
                    **{
                        **authority.mcp.model_dump(),
                        "allowed_tool_names": (*authority.mcp.allowed_tool_names, forbidden),
                    }
                ),
            )


def test_fireflies_mcp_rejects_missing_read_only_annotation() -> None:
    catalog = _catalog()
    unsafe = catalog.model_copy(
        update={
            "tools": tuple(
                tool.model_copy(update={"annotations": None})
                if tool.name == "fireflies_get_summary"
                else tool
                for tool in catalog.tools
            )
        }
    )
    authority = _authority(catalog=unsafe)

    with pytest.raises(McpIngestionError, match="not explicitly read-only"):
        _run(authority, _Client(unsafe))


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


def test_fireflies_mcp_comparison_is_field_by_field_and_keeps_lifecycle_unsupported() -> None:
    catalog = _catalog()
    run, _, _ = _run(_authority(catalog=catalog), _Client(catalog))
    native = FirefliesMeetingDossierV1.model_construct(
        transcript_id="meeting-synthetic-001",
        discovered_created_at_milliseconds=1790985600000,
        header=type("Header", (), {"title": "Synthetic review"})(),
        sentences=(),
        provider_analysis=None,
    )

    comparison = compare_fireflies_native_mcp_v1(native, run.transcripts[0])

    assert {row.field: row.status for row in comparison.fields} == {
        "meeting_id": "match",
        "meeting_date": "unavailable",
        "title": "match",
        "sentences": "mismatch",
        "summary": "unavailable",
        "access_lifecycle": "unsupported",
        "webhook_lifecycle": "unsupported",
        "deletion": "unsupported",
    }
    assert comparison.parity_proven is False


@pytest.mark.parametrize(
    "date_string",
    ("2026-10-02T00:00:00", "not-a-date", "2026-11-01T00:00:00Z"),
)
def test_fireflies_mcp_rejects_unqualified_inventory_date_string(date_string: str) -> None:
    catalog = _catalog()
    client = _Client(catalog)
    original_execute = client.execute

    async def changed(tool_name: str, arguments: dict[str, object]) -> McpExecutionV1:
        execution = await original_execute(tool_name, arguments)
        if tool_name != "fireflies_get_transcripts":
            return execution
        item = _reference()
        item["dateString"] = date_string
        return execution.model_copy(
            update={
                "result": {**execution.result, "structuredContent": [item]},
                "derived_structured_content": [item],
            }
        )

    client.execute = changed  # type: ignore[method-assign]
    with pytest.raises(FirefliesMcpShapeError):
        _run(_authority(catalog=catalog), client)


def test_fireflies_mcp_rejects_superseded_inventory_wrapper_shape() -> None:
    catalog = _catalog()
    client = _Client(catalog)
    original_execute = client.execute

    async def wrapped(tool_name: str, arguments: dict[str, object]) -> McpExecutionV1:
        execution = await original_execute(tool_name, arguments)
        if tool_name != "fireflies_get_transcripts":
            return execution
        value = {"transcripts": [_reference()]}
        return execution.model_copy(
            update={
                "result": {**execution.result, "structuredContent": value},
                "derived_structured_content": value,
            }
        )

    client.execute = wrapped  # type: ignore[method-assign]
    with pytest.raises(FirefliesMcpShapeError, match="top-level array"):
        _run(_authority(catalog=catalog), client)


def test_fireflies_mcp_rejects_hydrated_date_string_conflict() -> None:
    catalog = _catalog()
    transcript = _transcript()
    transcript["dateString"] = "2026-10-02T00:00:01.000Z"

    with pytest.raises(FirefliesMcpShapeError, match="dateString does not match discovery"):
        _run(_authority(catalog=catalog), _Client(catalog, transcript=transcript))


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
