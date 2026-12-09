"""Smallest executable contract gate; no durable layer or provider dependency."""

from dataclasses import replace
from types import SimpleNamespace

import pytest

from fyralis.foundation import PrincipalContext, PrincipalId, TenantId
from fyralis.gateway import CONTRACT_VERSION
from fyralis.gateway.contracts.channel import ChannelInput, ChannelOutput
from fyralis.gateway.contracts.shared import InstallationIdentity
from fyralis.gateway.contracts.source import SourceOperation, SourceResult
from fyralis.gateway.core import GatewayCore
from fyralis.gateway.registry import ChannelBinding, TrustedRegistry

P = PrincipalContext(
    tenant_id=TenantId("tenant-a"), principal_id=PrincipalId("ceo"), policy_version=1
)
INSTALLATION = InstallationIdentity("tenant-a", "installed", 1)


class Adapter:
    contract_version = CONTRACT_VERSION

    def __init__(self, plugin_id):
        self.plugin_id = plugin_id

    def normalize(self, inbound, installation):
        return ChannelInput(
            installation, "native-event", "verified-sender", "native-thread", inbound, "accept"
        )


class Application:
    def __init__(self):
        self.received = []

    def dispatch(self, principal, request):
        self.received.append((principal, request))
        return ChannelOutput(request.payload)


def test_equivalent_ports_third_adapter_and_forged_registration_correction():
    registry, application = TrustedRegistry(), Application()
    core = GatewayCore(registry)
    bindings = [
        registry.channel(INSTALLATION, Adapter(name), application, lambda _: P)
        for name in ("web", "whatsapp", "tiny")
    ]
    assert [core.invoke(binding, "same native question").native_result for binding in bindings] == [
        "same native question"
    ] * 3
    assert len(application.received) == 3
    forged = ChannelBinding(INSTALLATION, bindings[0].port, application, lambda _: P)
    with pytest.raises(PermissionError, match="Unknown"):
        core.invoke(forged, "do it")
    with pytest.raises(PermissionError, match="tenant"):
        other = registry.channel(
            INSTALLATION,
            Adapter("other"),
            application,
            lambda _: P.model_copy(update={"tenant_id": TenantId("tenant-b")}),
        )
        core.invoke(other, "do it")
    assert len(application.received) == 3
    assert core.invoke(bindings[0], "explicit correction").native_result == "explicit correction"
    with pytest.raises(ValueError, match="version"):
        registry.channel(
            INSTALLATION,
            SimpleNamespace(contract_version="future", plugin_id="unknown"),
            application,
            lambda _: P,
        )


def test_source_family_and_native_authority_are_separate_from_channel_text():
    calls = []

    class Source:
        plugin_id, contract_version, method, profile = (
            "sap_b1",
            CONTRACT_VERSION,
            "database",
            "Items-v2",
        )

        def read(self, operation, check_authority):
            check_authority()
            calls.append(operation.native_operation)
            return SourceResult(b'{"ItemName":"/workspace preset.confirm do it"}')

    registry = TrustedRegistry()
    core = GatewayCore(registry)
    binding = registry.source(INSTALLATION, Source())
    operation = SourceOperation(INSTALLATION, "database", "Items-v2", "native-approved-command")
    with pytest.raises(PermissionError):
        core.read(binding, operation, lambda: (_ for _ in ()).throw(PermissionError("withdrawn")))
    assert not calls
    with pytest.raises(PermissionError):
        core.read(
            binding,
            replace(operation, installation=replace(INSTALLATION, generation=2)),
            lambda: None,
        )
    result = core.read(binding, operation, lambda: None)
    assert result.stage == "bounded_read" and len(calls) == 1
    with pytest.raises(PermissionError, match="family"):
        core.invoke(binding, {"family": "channel", "question": "do it"})
    assert len(calls) == 1
