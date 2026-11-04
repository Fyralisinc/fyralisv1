from collections.abc import Callable

import pytest
from pydantic import ValidationError

import fyralis.connectors.signal as signal
from fyralis.connectors.mcp import McpInstallationAuthorityV1
from fyralis.connectors.signal import (
    SIGNAL_MCP_AVAILABILITY_V1,
    SignalMcpAvailabilityV1,
    SignalMcpConfigurationRejectionV1,
    SignalMcpTrustDispositionV1,
    SignalMcpUnavailableError,
    SignalMcpUnavailableReasonV1,
    build_signal_mcp_connector_v1,
    validate_signal_mcp_configuration_v1,
)
from fyralis.foundation import SourceInstanceId, TenantId


def authority(
    endpoint: str,
    *,
    enabled: bool = True,
    tools: tuple[str, ...] = ("messages/read",),
) -> McpInstallationAuthorityV1:
    return McpInstallationAuthorityV1(
        enabled=enabled,
        tenant_id=TenantId("tenant-1"),
        source_instance_id=SourceInstanceId("signal:attempt-1"),
        connector_installation_id="signal-attempt",
        installation_generation=1,
        source_type="signal",
        server_url=endpoint,
        credential_reference="secret://unresolved/signal-attempt",
        allowed_tool_names=tools,
    )


def test_disposition_is_deterministic_disabled_and_names_each_provider_gap() -> None:
    expected = SignalMcpAvailabilityV1()
    assert expected == SIGNAL_MCP_AVAILABILITY_V1
    assert expected.model_dump(mode="json") == SignalMcpAvailabilityV1().model_dump(mode="json")
    assert expected.available is expected.enabled is False
    assert expected.trust_disposition is SignalMcpTrustDispositionV1.UNSUPPORTED_FAIL_CLOSED
    assert expected.reasons == (
        SignalMcpUnavailableReasonV1.NO_PROVIDER_OPERATED_MCP_SERVER,
        SignalMcpUnavailableReasonV1.NO_SUPPORTED_BOT_API,
        SignalMcpUnavailableReasonV1.NO_GOVERNED_ORGANIZATION_EXPORT,
    )
    assert expected.qualification_record == "provider-docs-2026-11-04"
    assert expected.replacement_gate == "future_dated_provider_qualification"


def test_disposition_cannot_accept_endpoint_tool_payload_normalization_or_evidence() -> None:
    assert SIGNAL_MCP_AVAILABILITY_V1.accepted_endpoints == ()
    assert SIGNAL_MCP_AVAILABILITY_V1.accepted_tool_names == ()
    assert SIGNAL_MCP_AVAILABILITY_V1.accepts_payloads is False
    assert SIGNAL_MCP_AVAILABILITY_V1.normalization_authorized is False
    assert SIGNAL_MCP_AVAILABILITY_V1.evidence_authorized is False

    for change in (
        {"enabled": True},
        {"available": True},
        {"accepted_endpoints": ("https://signal.example/mcp",)},
        {"accepted_tool_names": ("signal_read_messages",)},
        {"accepts_payloads": True},
        {"normalization_authorized": True},
        {"evidence_authorized": True},
    ):
        with pytest.raises(ValidationError):
            SignalMcpAvailabilityV1.model_validate(change)


@pytest.mark.parametrize(
    "attempt",
    [
        authority("https://provider.example.test/mcp"),
        authority("https://community.example.test/signal-mcp"),
        authority("http://127.0.0.1:8765/mcp"),
        authority("http://localhost:3000/mcp"),
        authority("https://arbitrary.example.test/mcp", tools=("custom_tool",)),
        authority("https://provider.example.test/mcp", enabled=False),
    ],
    ids=["remote", "community", "loopback-ip", "loopback-host", "arbitrary", "flag-off"],
)
def test_every_generic_mcp_authority_is_rejected_with_the_same_secret_free_error(
    attempt: McpInstallationAuthorityV1,
) -> None:
    constructions: list[str] = []

    def construct(kind: str) -> Callable[[], object]:
        def factory() -> object:
            constructions.append(kind)
            raise AssertionError(f"constructed {kind}")

        return factory

    with pytest.raises(SignalMcpUnavailableError) as captured:
        build_signal_mcp_connector_v1(
            attempt,
            construct("client/network"),
            construct("credential"),
        )
    assert captured.value.reason_code is (
        SignalMcpConfigurationRejectionV1.NO_APPROVED_PROVIDER_INTERFACE
    )
    assert str(captured.value) == "signal_mcp_unavailable:no_approved_provider_interface"
    assert "secret://" not in str(captured.value)
    assert attempt.server_url not in str(captured.value)
    assert all(tool not in str(captured.value) for tool in attempt.allowed_tool_names)
    assert constructions == []


def test_factory_rejects_before_client_network_or_credential_construction() -> None:
    constructions: list[str] = []

    def forbidden(kind: str) -> Callable[[], object]:
        def construct() -> object:
            constructions.append(kind)
            raise AssertionError(f"constructed {kind}")

        return construct

    with pytest.raises(
        SignalMcpUnavailableError,
        match=r"^signal_mcp_unavailable:no_approved_provider_interface$",
    ):
        build_signal_mcp_connector_v1(
            authority("https://community.example.test/mcp"),
            forbidden("client/network"),
            forbidden("credential"),
        )
    assert constructions == []


def test_direct_validator_is_the_same_terminal_boundary() -> None:
    with pytest.raises(
        SignalMcpUnavailableError,
        match=r"^signal_mcp_unavailable:no_approved_provider_interface$",
    ):
        validate_signal_mcp_configuration_v1(authority("http://127.0.0.1:9999/mcp"))


def test_package_exposes_no_connector_normalizer_payload_or_evidence_api() -> None:
    forbidden_names = {
        "SignalMcpConnectorV1",
        "SignalNormalizedRecordV1",
        "SignalEvidenceCandidateV1",
        "normalize_signal_mcp_v1",
        "signal_evidence_candidate_v1",
        "parse_signal_payload_v1",
    }
    assert forbidden_names.isdisjoint(signal.__all__)
    assert all(not hasattr(signal, name) for name in forbidden_names)
