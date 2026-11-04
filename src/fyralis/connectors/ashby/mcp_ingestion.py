from __future__ import annotations

import hashlib
from datetime import datetime

from fyralis.connectors.mcp import (
    McpCapturedExchangeV1,
    McpIngestionError,
    McpIngestionReceiptV1,
    McpProtocolClient,
    McpToolCallPlanV1,
    McpToolCatalogV1,
    capture_mcp_exchange_v1,
    deserialize_mcp_exchange_v1,
    execute_mcp_tool_call_v1,
    mcp_capture_id_v1,
)
from fyralis.connectors.runtime import RawBroker, RawObjectStore

from .mcp_types import (
    AshbyMcpApprovedReadV1,
    AshbyMcpInstallationAuthorityV1,
    AshbyMcpReadDispositionV1,
    AshbyMcpReplayResultV1,
    AshbyMcpRunResultV1,
    AshbyMcpSnapshotManifestV1,
    ashby_mcp_exchange_digest_v1,
)


class AshbyMcpIngestionV1:
    """Custody preapproved Ashby reads without assigning unstable Open Beta semantics."""

    def __init__(
        self,
        authority: AshbyMcpInstallationAuthorityV1,
        client: McpProtocolClient,
        *,
        objects: RawObjectStore,
        broker: RawBroker,
    ) -> None:
        if not authority.mcp.enabled:
            raise ValueError("Ashby MCP ingestion requires enabled authority")
        self._authority = authority
        self._client = client
        self._objects = objects
        self._broker = broker
        self._exchanges: list[McpCapturedExchangeV1] = []
        self._receipts: list[tuple[str, McpIngestionReceiptV1]] = []
        self._exchange_identity: tuple[str, str, str, str, str, datetime] | None = None

    async def ingest(self, *, observed_at: datetime) -> AshbyMcpRunResultV1:
        if observed_at.tzinfo is None or observed_at.utcoffset() is None:
            raise ValueError("Ashby MCP observation time must be timezone-aware")
        catalog = await self._client.discover()
        self._validate_catalog(catalog)
        dispositions: list[AshbyMcpReadDispositionV1] = []
        for call_number, approved in enumerate(self._authority.approved_reads, start=1):
            if call_number > self._authority.max_requests:
                raise McpIngestionError("Ashby MCP request bound exceeded")
            exchange = await self._call(approved, observed_at=observed_at)
            dispositions.append(
                AshbyMcpReadDispositionV1(
                    approved_read=approved,
                    surface=approved.surface,
                    exchange_digest=ashby_mcp_exchange_digest_v1(exchange),
                )
            )

        if self._exchange_identity is None:  # authority rejects an empty approved-read tuple
            raise McpIngestionError("Ashby MCP run has no captured exchanges")
        manifest = _snapshot_manifest(
            self._authority,
            self._exchange_identity[3],
            self._exchange_identity[4],
            dispositions,
        )
        return AshbyMcpRunResultV1(
            catalog=catalog,
            manifest=manifest,
            dispositions=tuple(dispositions),
            exchanges=tuple(self._exchanges),
            call_receipts=tuple(self._receipts),
        )

    def _validate_catalog(self, catalog: McpToolCatalogV1) -> str:
        try:
            profile = catalog.profile_digest(self._authority.mcp.allowed_tool_names)
        except ValueError as error:
            raise McpIngestionError("Ashby MCP catalog omitted an approved read tool") from error
        if profile != self._authority.mcp.expected_tool_profile_digest:
            raise McpIngestionError("Ashby MCP selected tool profile changed")
        selected = {
            item.name: item
            for item in catalog.tools
            if item.name in self._authority.mcp.allowed_tool_names
        }
        if any(
            item.annotations is None or item.annotations.get("readOnlyHint") is not True
            for item in selected.values()
        ):
            raise McpIngestionError(
                "Ashby MCP selected tool lacks the read-only defense-in-depth hint"
            )
        return profile

    async def _call(
        self,
        approved: AshbyMcpApprovedReadV1,
        *,
        observed_at: datetime,
    ) -> McpCapturedExchangeV1:
        plan = McpToolCallPlanV1(
            capture_id=mcp_capture_id_v1(
                self._authority.mcp,
                resource_kind=f"ashby_mcp_{approved.surface}",
                resource_id=approved.resource_id,
                tool_name=approved.tool_name,
                arguments=approved.arguments,
                observed_at=observed_at,
            ),
            resource_kind=f"ashby_mcp_{approved.surface}",
            resource_id=approved.resource_id,
            raw_stream_name="fyralis.v1.raw.ashby",
            tool_name=approved.tool_name,
            arguments=approved.arguments,
            observed_at=observed_at,
        )
        exchange = await execute_mcp_tool_call_v1(self._authority.mcp, plan, self._client)
        identity = _exchange_identity(exchange)
        if self._exchange_identity is None:
            self._exchange_identity = identity
        elif self._exchange_identity != identity:
            raise McpIngestionError(
                "Ashby MCP call exchanges changed catalog or observation identity"
            )
        receipt = capture_mcp_exchange_v1(
            self._authority.mcp,
            plan,
            exchange,
            objects=self._objects,
            broker=self._broker,
        )
        self._exchanges.append(exchange)
        self._receipts.append((approved.call_id, receipt))
        return exchange


def replay_ashby_mcp_exchanges_v1(
    authority: AshbyMcpInstallationAuthorityV1,
    exchange_bytes: tuple[bytes, ...],
    *,
    expected_exchange_digests: tuple[str, ...],
) -> AshbyMcpReplayResultV1:
    """Rebuild the opaque snapshot from exact custody without provider access."""
    if len(exchange_bytes) != len(authority.approved_reads) or len(
        expected_exchange_digests
    ) != len(exchange_bytes):
        raise McpIngestionError("Ashby MCP replay exchange count changed")
    if any(
        hashlib.sha256(raw).hexdigest() != expected
        for raw, expected in zip(exchange_bytes, expected_exchange_digests, strict=True)
    ):
        raise McpIngestionError("Ashby MCP replay custody digest changed")
    try:
        exchanges = tuple(deserialize_mcp_exchange_v1(raw) for raw in exchange_bytes)
    except ValueError as error:
        raise McpIngestionError("Ashby MCP replay exchange bytes are invalid") from error

    dispositions: list[AshbyMcpReadDispositionV1] = []
    catalog_identity: tuple[str, str, str, str, str, datetime] | None = None
    for approved, exchange in zip(authority.approved_reads, exchanges, strict=True):
        expected_authority = (
            authority.mcp.tenant_id,
            authority.mcp.source_instance_id,
            authority.mcp.connector_installation_id,
            authority.mcp.installation_generation,
            authority.mcp.source_type,
            authority.mcp.server_url,
        )
        actual_authority = (
            exchange.tenant_id,
            exchange.source_instance_id,
            exchange.connector_installation_id,
            exchange.installation_generation,
            exchange.source_type,
            exchange.server_url,
        )
        if actual_authority != expected_authority:
            raise McpIngestionError("Ashby MCP replay authority changed")
        expected_resource_kind = f"ashby_mcp_{approved.surface}"
        if (
            exchange.resource_kind != expected_resource_kind
            or exchange.resource_id != approved.resource_id
            or exchange.tool_definition.name != approved.tool_name
            or exchange.arguments != approved.arguments
        ):
            raise McpIngestionError("Ashby MCP replay approved call or order changed")
        if exchange.tool_profile_digest != authority.mcp.expected_tool_profile_digest:
            raise McpIngestionError("Ashby MCP replay selected tool profile changed")
        annotations = exchange.tool_definition.annotations
        if annotations is None or annotations.get("readOnlyHint") is not True:
            raise McpIngestionError(
                "Ashby MCP replay tool lacks the read-only defense-in-depth hint"
            )
        current_catalog = _exchange_identity(exchange)
        if catalog_identity is None:
            catalog_identity = current_catalog
        elif catalog_identity != current_catalog:
            raise McpIngestionError("Ashby MCP replay catalog or observation is inconsistent")
        dispositions.append(
            AshbyMcpReadDispositionV1(
                approved_read=approved,
                surface=approved.surface,
                exchange_digest=ashby_mcp_exchange_digest_v1(exchange),
            )
        )

    if catalog_identity is None:  # authority rejects an empty approved-read tuple
        raise McpIngestionError("Ashby MCP replay has no exchanges")
    manifest = _snapshot_manifest(authority, catalog_identity[3], catalog_identity[4], dispositions)
    return AshbyMcpReplayResultV1(
        manifest=manifest,
        dispositions=tuple(dispositions),
        exchanges=exchanges,
    )


def _exchange_identity(
    exchange: McpCapturedExchangeV1,
) -> tuple[str, str, str, str, str, datetime]:
    return (
        exchange.protocol_version,
        exchange.server_name,
        exchange.server_version,
        exchange.tool_catalog_digest,
        exchange.tool_profile_digest,
        exchange.observed_at,
    )


def _snapshot_manifest(
    authority: AshbyMcpInstallationAuthorityV1,
    catalog_digest: str,
    profile_digest: str,
    dispositions: list[AshbyMcpReadDispositionV1],
) -> AshbyMcpSnapshotManifestV1:
    return AshbyMcpSnapshotManifestV1(
        installation_generation=authority.mcp.installation_generation,
        expected_organization_id=authority.expected_organization_id,
        expected_principal_id=authority.expected_principal_id,
        verified_organization_id=authority.verified_organization_id,
        verified_principal_id=authority.verified_principal_id,
        tool_catalog_digest=catalog_digest,
        tool_profile_digest=profile_digest,
        exchange_digests=tuple(item.exchange_digest for item in dispositions),
        surfaces=tuple(item.surface for item in dispositions),
    )


__all__ = ["AshbyMcpIngestionV1", "replay_ashby_mcp_exchanges_v1"]
