from __future__ import annotations

from collections.abc import Callable
from enum import StrEnum
from typing import Literal, NoReturn

from pydantic import model_validator

from fyralis.connectors.mcp import McpInstallationAuthorityV1
from fyralis.foundation import Contract


class SignalMcpUnavailableReasonV1(StrEnum):
    NO_PROVIDER_OPERATED_MCP_SERVER = "no_provider_operated_mcp_server"
    NO_SUPPORTED_BOT_API = "no_supported_bot_api"
    NO_GOVERNED_ORGANIZATION_EXPORT = "no_governed_organization_export"


class SignalMcpTrustDispositionV1(StrEnum):
    UNSUPPORTED_FAIL_CLOSED = "unsupported_fail_closed"


class SignalMcpConfigurationRejectionV1(StrEnum):
    NO_APPROVED_PROVIDER_INTERFACE = "no_approved_provider_interface"


_UNAVAILABLE_REASONS = (
    SignalMcpUnavailableReasonV1.NO_PROVIDER_OPERATED_MCP_SERVER,
    SignalMcpUnavailableReasonV1.NO_SUPPORTED_BOT_API,
    SignalMcpUnavailableReasonV1.NO_GOVERNED_ORGANIZATION_EXPORT,
)


class SignalMcpAvailabilityV1(Contract):
    """Dated negative qualification; it grants no Signal acquisition authority."""

    schema_version: Literal["signal-mcp-availability-v1"] = "signal-mcp-availability-v1"
    source_type: Literal["signal"] = "signal"
    qualification_record: Literal["provider-docs-2026-11-04"] = "provider-docs-2026-11-04"
    available: Literal[False] = False
    enabled: Literal[False] = False
    trust_disposition: SignalMcpTrustDispositionV1 = (
        SignalMcpTrustDispositionV1.UNSUPPORTED_FAIL_CLOSED
    )
    reasons: tuple[SignalMcpUnavailableReasonV1, ...] = _UNAVAILABLE_REASONS
    accepted_endpoints: tuple[()] = ()
    accepted_tool_names: tuple[()] = ()
    accepts_payloads: Literal[False] = False
    normalization_authorized: Literal[False] = False
    evidence_authorized: Literal[False] = False
    replacement_gate: Literal["future_dated_provider_qualification"] = (
        "future_dated_provider_qualification"
    )

    @model_validator(mode="after")
    def disposition_is_complete_and_deterministic(self) -> SignalMcpAvailabilityV1:
        if self.reasons != _UNAVAILABLE_REASONS:
            raise ValueError(
                "Signal MCP unavailability reasons are fixed by the dated qualification"
            )
        if self.trust_disposition is not SignalMcpTrustDispositionV1.UNSUPPORTED_FAIL_CLOSED:
            raise ValueError("Signal MCP trust disposition must fail closed")
        return self


SIGNAL_MCP_AVAILABILITY_V1 = SignalMcpAvailabilityV1()


class SignalMcpUnavailableError(RuntimeError):
    """Stable, credential-free rejection raised for every Signal MCP attempt."""

    reason_code = SignalMcpConfigurationRejectionV1.NO_APPROVED_PROVIDER_INTERFACE

    def __init__(self) -> None:
        super().__init__(f"signal_mcp_unavailable:{self.reason_code.value}")


def validate_signal_mcp_configuration_v1(
    authority: McpInstallationAuthorityV1,
) -> NoReturn:
    """Reject every generic MCP authority without inspecting or exposing its values."""

    del authority
    raise SignalMcpUnavailableError


def build_signal_mcp_connector_v1(
    authority: McpInstallationAuthorityV1,
    client_factory: Callable[[], object],
    credential_factory: Callable[[], object],
) -> NoReturn:
    """Terminal factory that rejects before client or credential construction."""

    del client_factory, credential_factory
    validate_signal_mcp_configuration_v1(authority)
