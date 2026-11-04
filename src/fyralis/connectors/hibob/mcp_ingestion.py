from __future__ import annotations

import hashlib
from datetime import datetime

from fyralis.connectors.mcp import (
    McpCapturedExchangeV1,
    McpIngestionError,
    McpProtocolClient,
    McpToolCallPlanV1,
    capture_mcp_exchange_v1,
    deserialize_mcp_exchange_v1,
    execute_mcp_tool_call_v1,
    mcp_capture_id_v1,
)
from fyralis.connectors.runtime import RawBroker, RawObjectStore

from .mcp_types import (
    HiBobMcpApprovedCallV1,
    HiBobMcpInstallationAuthorityV1,
    HiBobMcpQualificationManifestV1,
    HiBobMcpQualificationResultV1,
    HiBobMcpQualifiedCaptureV1,
    HiBobMcpReplayedCaptureV1,
    HiBobMcpReplayResultV1,
    hibob_mcp_exchange_digest_v1,
)


class HiBobMcpQualifierV1:
    """Custody-only qualification for a separately reviewed exact HiBob read profile."""

    def __init__(
        self,
        authority: HiBobMcpInstallationAuthorityV1,
        client: McpProtocolClient,
        *,
        objects: RawObjectStore,
        broker: RawBroker,
    ) -> None:
        if not authority.mcp.enabled:
            raise ValueError("HiBob MCP qualification requires enabled authority")
        if len(authority.approved_calls) > authority.limits.max_requests:
            raise ValueError("HiBob approved call count exceeds the configured request bound")
        self._authority = authority
        self._client = client
        self._objects = objects
        self._broker = broker

    async def capture(self, *, observed_at: datetime) -> HiBobMcpQualificationResultV1:
        if observed_at.utcoffset() is None:
            raise ValueError("HiBob MCP observation time must be timezone-aware")
        await self._qualified_catalog()
        captures: list[HiBobMcpQualifiedCaptureV1] = []
        exchanges: list[McpCapturedExchangeV1] = []
        for approved in self._authority.approved_calls:
            plan = _call_plan(self._authority, approved, observed_at=observed_at)
            exchange = await execute_mcp_tool_call_v1(
                self._authority.mcp,
                plan,
                self._client,
            )
            receipt = capture_mcp_exchange_v1(
                self._authority.mcp,
                plan,
                exchange,
                objects=self._objects,
                broker=self._broker,
            )
            exchanges.append(exchange)
            captures.append(
                HiBobMcpQualifiedCaptureV1(
                    call_id=approved.call_id,
                    exchange=exchange,
                    receipt=receipt,
                )
            )
        manifest = _manifest(self._authority, tuple(exchanges))
        return HiBobMcpQualificationResultV1(
            manifest=manifest,
            captures=tuple(captures),
        )

    async def _qualified_catalog(self) -> None:
        catalog = await self._client.discover()
        try:
            profile_digest = catalog.profile_digest(self._authority.approved_read_tool_names)
        except ValueError as error:
            raise McpIngestionError("HiBob MCP catalog omitted an approved read tool") from error
        if profile_digest != self._authority.mcp.expected_tool_profile_digest:
            raise McpIngestionError("HiBob MCP selected tool profile changed")


def replay_hibob_mcp_qualification_v1(
    authority: HiBobMcpInstallationAuthorityV1,
    raw_exchanges: tuple[bytes, ...],
    *,
    expected_exchange_digests: tuple[str, ...],
) -> HiBobMcpReplayResultV1:
    """Rebuild the custody-only result without a provider or transport call."""

    if len(raw_exchanges) != len(authority.approved_calls) or len(expected_exchange_digests) != len(
        raw_exchanges
    ):
        raise McpIngestionError("HiBob MCP replay exchange count does not match authority")
    if any(
        hashlib.sha256(raw).hexdigest() != expected
        for raw, expected in zip(raw_exchanges, expected_exchange_digests, strict=True)
    ):
        raise McpIngestionError("HiBob MCP replay custody digest changed")
    try:
        exchanges = tuple(deserialize_mcp_exchange_v1(raw) for raw in raw_exchanges)
    except ValueError as error:
        raise McpIngestionError("HiBob MCP replay exchange bytes are invalid") from error
    for approved, exchange in zip(authority.approved_calls, exchanges, strict=True):
        _validate_replayed_exchange(authority, approved, exchange)
    manifest = _manifest(authority, exchanges)
    return HiBobMcpReplayResultV1(
        manifest=manifest,
        captures=tuple(
            HiBobMcpReplayedCaptureV1(call_id=approved.call_id, exchange=exchange)
            for approved, exchange in zip(authority.approved_calls, exchanges, strict=True)
        ),
    )


def _call_plan(
    authority: HiBobMcpInstallationAuthorityV1,
    approved: HiBobMcpApprovedCallV1,
    *,
    observed_at: datetime,
) -> McpToolCallPlanV1:
    return McpToolCallPlanV1(
        capture_id=mcp_capture_id_v1(
            authority.mcp,
            resource_kind=approved.resource_kind,
            resource_id=approved.resource_id,
            tool_name=approved.tool_name,
            arguments=approved.arguments,
            observed_at=observed_at,
        ),
        resource_kind=approved.resource_kind,
        resource_id=approved.resource_id,
        raw_stream_name="fyralis.v1.raw.hibob",
        tool_name=approved.tool_name,
        arguments=approved.arguments,
        observed_at=observed_at,
    )


def _validate_replayed_exchange(
    authority: HiBobMcpInstallationAuthorityV1,
    approved: HiBobMcpApprovedCallV1,
    exchange: McpCapturedExchangeV1,
) -> None:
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
        raise McpIngestionError("HiBob MCP replay authority changed")
    if (
        exchange.tool_profile_digest != authority.mcp.expected_tool_profile_digest
        or exchange.tool_definition.name != approved.tool_name
        or exchange.arguments != approved.arguments
        or exchange.resource_kind != approved.resource_kind
        or exchange.resource_id != approved.resource_id
    ):
        raise McpIngestionError("HiBob MCP replay does not match the approved call profile")


def _manifest(
    authority: HiBobMcpInstallationAuthorityV1,
    exchanges: tuple[McpCapturedExchangeV1, ...],
) -> HiBobMcpQualificationManifestV1:
    if not exchanges:
        raise McpIngestionError("HiBob MCP qualification requires at least one exchange")
    profile_digest = authority.mcp.expected_tool_profile_digest
    assert profile_digest is not None
    first = exchanges[0]
    catalog_identity = (
        first.protocol_version,
        first.server_name,
        first.server_version,
        first.tool_catalog_digest,
        first.tool_profile_digest,
        first.observed_at,
    )
    if first.tool_profile_digest != profile_digest or any(
        (
            exchange.protocol_version,
            exchange.server_name,
            exchange.server_version,
            exchange.tool_catalog_digest,
            exchange.tool_profile_digest,
            exchange.observed_at,
        )
        != catalog_identity
        for exchange in exchanges
    ):
        raise McpIngestionError(
            "HiBob MCP qualification exchanges used inconsistent catalog identity"
        )
    return HiBobMcpQualificationManifestV1(
        installation_generation=authority.mcp.installation_generation,
        company_id=authority.expected_company_id,
        principal_id=authority.verified_oauth_principal.principal_id,
        principal_email=authority.verified_oauth_principal.email,
        tool_catalog_digest=first.tool_catalog_digest,
        tool_profile_digest=profile_digest,
        call_ids=tuple(call.call_id for call in authority.approved_calls),
        exchange_digests=tuple(hibob_mcp_exchange_digest_v1(exchange) for exchange in exchanges),
    )


__all__ = [
    "HiBobMcpQualifierV1",
    "replay_hibob_mcp_qualification_v1",
]
