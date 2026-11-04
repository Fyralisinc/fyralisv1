from __future__ import annotations

import hashlib
import json
from datetime import datetime
from typing import cast

from pydantic import JsonValue

from fyralis.connectors.mcp import (
    McpCapturedExchangeV1,
    McpIngestionError,
    McpIngestionReceiptV1,
    McpProtocolClient,
    McpToolCallPlanV1,
    McpToolCatalogV1,
    capture_mcp_exchange_v1,
    execute_mcp_tool_call_v1,
    mcp_capture_id_v1,
)
from fyralis.connectors.runtime import RawBroker, RawObjectStore

from .client import fireflies_transcript_query_digest_v1
from .custody import fireflies_transcript_capture_bytes_v1
from .mcp_types import (
    FirefliesMcpCycleManifestV1,
    FirefliesMcpInstallationAuthorityV1,
    FirefliesMcpRunResultV1,
    FirefliesMcpTranscriptV1,
    fireflies_mcp_exchange_digest_v1,
)
from .normalization import normalize_fireflies_transcript_capture_v1
from .types import (
    FirefliesPrincipalV1,
    FirefliesTranscriptHydrationV1,
    FirefliesTranscriptReferenceV1,
)


class FirefliesMcpShapeError(McpIngestionError):
    """The custodied Fireflies MCP result is not a qualified machine-readable shape."""


class FirefliesMcpIngestionV1:
    def __init__(
        self,
        authority: FirefliesMcpInstallationAuthorityV1,
        client: McpProtocolClient,
        *,
        objects: RawObjectStore,
        broker: RawBroker,
    ) -> None:
        if not authority.source.enabled:
            raise ValueError("Fireflies MCP ingestion requires enabled authority")
        self._authority = authority
        self._client = client
        self._objects = objects
        self._broker = broker
        self._exchanges: list[McpCapturedExchangeV1] = []
        self._receipts: list[tuple[str, McpIngestionReceiptV1]] = []
        self._calls = 0

    async def ingest(self, *, observed_at: datetime) -> FirefliesMcpRunResultV1:
        if observed_at.tzinfo is None or observed_at.utcoffset() is None:
            raise ValueError("Fireflies MCP observation time must be timezone-aware")
        catalog = await self._client.discover()
        self._validate_catalog(catalog)

        principal = _principal(
            await self._call(
                "get_user",
                {},
                resource_kind="fireflies_mcp_principal",
                resource_id="current",
                observed_at=observed_at,
            )
        )
        if principal.user_id != self._authority.source.expected_user_id:
            raise McpIngestionError("Fireflies MCP authorized an unexpected principal")

        references = await self._discover(observed_at)
        transcripts: list[FirefliesMcpTranscriptV1] = []
        for reference in references:
            exchange = await self._call(
                "get_transcript",
                {"transcriptId": reference.transcript_id},
                resource_kind="fireflies_mcp_transcript",
                resource_id=reference.transcript_id,
                observed_at=observed_at,
            )
            native_capture = fireflies_mcp_native_capture_v1(exchange, reference, self._authority)
            transcripts.append(
                FirefliesMcpTranscriptV1(
                    reference=reference,
                    native_capture=native_capture,
                    dossier=normalize_fireflies_transcript_capture_v1(native_capture),
                )
            )

        profile_digest = catalog.profile_digest(self._authority.mcp.allowed_tool_names)
        manifest = FirefliesMcpCycleManifestV1(
            installation_generation=self._authority.source.installation_generation,
            principal_user_id=principal.user_id,
            tool_catalog_digest=catalog.digest,
            tool_profile_digest=profile_digest,
            exchange_digests=tuple(
                fireflies_mcp_exchange_digest_v1(exchange) for exchange in self._exchanges
            ),
            transcript_ids=tuple(item.reference.transcript_id for item in transcripts),
            complete=True,
        )
        return FirefliesMcpRunResultV1(
            catalog=catalog,
            principal=principal,
            manifest=manifest,
            transcripts=tuple(transcripts),
            exchanges=tuple(self._exchanges),
            call_receipts=tuple(self._receipts),
        )

    def _validate_catalog(self, catalog: McpToolCatalogV1) -> None:
        try:
            profile = catalog.profile_digest(self._authority.mcp.allowed_tool_names)
        except ValueError as error:
            raise McpIngestionError("Fireflies MCP catalog omitted a required tool") from error
        expected = self._authority.mcp.expected_tool_profile_digest
        if expected is not None and profile != expected:
            raise McpIngestionError("Fireflies MCP selected tool profile changed")

    async def _discover(self, observed_at: datetime) -> tuple[FirefliesTranscriptReferenceV1, ...]:
        cursor: str | None = None
        seen_cursors: set[str] = set()
        references: dict[str, FirefliesTranscriptReferenceV1] = {}
        pages = 0
        while True:
            pages += 1
            if pages > self._authority.source.limits.max_pages:
                raise McpIngestionError("Fireflies MCP page bound exceeded")
            arguments: dict[str, JsonValue] = {"limit": self._authority.source.limits.page_size}
            if cursor is not None:
                arguments["cursor"] = cursor
            exchange = await self._call(
                "get_transcripts",
                arguments,
                resource_kind="fireflies_mcp_transcript_page",
                resource_id=f"cursor/{cursor or 'first'}",
                observed_at=observed_at,
            )
            page, next_cursor = _transcript_page(exchange)
            for reference in page:
                previous = references.get(reference.transcript_id)
                if previous is not None and previous != reference:
                    raise FirefliesMcpShapeError(
                        "Fireflies MCP discovery repeated a transcript with conflicting metadata"
                    )
                references[reference.transcript_id] = reference
                if len(references) > self._authority.source.limits.max_transcripts:
                    raise McpIngestionError("Fireflies MCP transcript bound exceeded")
            if next_cursor is None:
                return tuple(references.values())
            if next_cursor in seen_cursors:
                raise FirefliesMcpShapeError("Fireflies MCP repeated a discovery cursor")
            seen_cursors.add(next_cursor)
            cursor = next_cursor

    async def _call(
        self,
        tool_name: str,
        arguments: dict[str, JsonValue],
        *,
        resource_kind: str,
        resource_id: str,
        observed_at: datetime,
    ) -> McpCapturedExchangeV1:
        self._calls += 1
        if self._calls > self._authority.source.limits.max_requests:
            raise McpIngestionError("Fireflies MCP request bound exceeded")
        plan = McpToolCallPlanV1(
            capture_id=mcp_capture_id_v1(
                self._authority.mcp,
                resource_kind=resource_kind,
                resource_id=resource_id,
                tool_name=tool_name,
                arguments=arguments,
                observed_at=observed_at,
            ),
            resource_kind=resource_kind,
            resource_id=resource_id,
            raw_stream_name="fyralis.v1.raw.fireflies",
            tool_name=tool_name,
            arguments=arguments,
            observed_at=observed_at,
        )
        exchange = await execute_mcp_tool_call_v1(self._authority.mcp, plan, self._client)
        receipt = capture_mcp_exchange_v1(
            self._authority.mcp,
            plan,
            exchange,
            objects=self._objects,
            broker=self._broker,
        )
        self._exchanges.append(exchange)
        self._receipts.append((tool_name, receipt))
        return exchange


def _structured(exchange: McpCapturedExchangeV1, *, label: str) -> dict[str, object]:
    value = exchange.derived_structured_content
    if type(value) is not dict:
        raise FirefliesMcpShapeError(f"Fireflies MCP {label} is not a qualified object")
    exact = exchange.result.get("structuredContent")
    if exact is not None and exact != value:
        raise FirefliesMcpShapeError(f"Fireflies MCP {label} derived content disagrees with result")
    return cast(dict[str, object], value)


def _principal(exchange: McpCapturedExchangeV1) -> FirefliesPrincipalV1:
    value = _structured(exchange, label="principal")
    if set(value) != {"user"} or type(value["user"]) is not dict:
        raise FirefliesMcpShapeError("Fireflies MCP principal has invalid fields")
    user = cast(dict[str, object], value["user"])
    if set(user) != {"user_id", "name", "email", "is_admin"}:
        raise FirefliesMcpShapeError("Fireflies MCP principal has invalid fields")
    try:
        return FirefliesPrincipalV1.model_validate(user, strict=True)
    except ValueError as error:
        raise FirefliesMcpShapeError("Fireflies MCP principal has invalid values") from error


def _transcript_page(
    exchange: McpCapturedExchangeV1,
) -> tuple[tuple[FirefliesTranscriptReferenceV1, ...], str | None]:
    value = _structured(exchange, label="transcript list")
    if set(value) != {"transcripts", "nextCursor"} or type(value["transcripts"]) is not list:
        raise FirefliesMcpShapeError("Fireflies MCP transcript list has invalid fields")
    cursor = value["nextCursor"]
    if cursor is not None and (type(cursor) is not str or not cursor):
        raise FirefliesMcpShapeError("Fireflies MCP transcript list has invalid cursor")
    references: list[FirefliesTranscriptReferenceV1] = []
    for raw in cast(list[object], value["transcripts"]):
        if type(raw) is not dict or set(raw) != {"id", "date"}:
            raise FirefliesMcpShapeError("Fireflies MCP transcript list has invalid item")
        item = cast(dict[str, object], raw)
        try:
            references.append(
                FirefliesTranscriptReferenceV1.model_validate(
                    {
                        "transcript_id": item["id"],
                        "created_at_milliseconds": item["date"],
                    },
                    strict=True,
                )
            )
        except ValueError as error:
            raise FirefliesMcpShapeError(
                "Fireflies MCP transcript list has invalid item"
            ) from error
    return tuple(references), cursor


def fireflies_mcp_native_capture_v1(
    exchange: McpCapturedExchangeV1,
    reference: FirefliesTranscriptReferenceV1,
    authority: FirefliesMcpInstallationAuthorityV1,
) -> bytes:
    value = _structured(exchange, label="transcript")
    if set(value) != {"transcript"} or type(value["transcript"]) is not dict:
        raise FirefliesMcpShapeError("Fireflies MCP transcript has invalid fields")
    transcript = cast(dict[str, object], value["transcript"])
    if (
        transcript.get("id") != reference.transcript_id
        or transcript.get("date") != reference.created_at_milliseconds
    ):
        raise FirefliesMcpShapeError("Fireflies MCP transcript does not match discovery")
    provider_response = json.dumps(
        {"data": {"transcript": transcript}},
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    hydration = FirefliesTranscriptHydrationV1(
        installation_generation=authority.source.installation_generation,
        transcript_id=reference.transcript_id,
        discovered_created_at_milliseconds=reference.created_at_milliseconds,
        query_digest=fireflies_transcript_query_digest_v1(),
        variables={"transcriptId": reference.transcript_id},
        provider_response=provider_response,
        provider_response_digest=hashlib.sha256(provider_response).hexdigest(),
    )
    return fireflies_transcript_capture_bytes_v1(hydration, authority.source)


__all__ = [
    "FirefliesMcpIngestionV1",
    "FirefliesMcpShapeError",
    "fireflies_mcp_native_capture_v1",
]
