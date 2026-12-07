"""Registration is explicit code composition, never discovery or authority from a body field."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

from fyralis.foundation import PrincipalContext
from fyralis.gateway import CONTRACT_VERSION
from fyralis.gateway.contracts.channel import ChannelInput
from fyralis.gateway.contracts.shared import InstallationIdentity
from fyralis.gateway.ports.application import ChannelApplicationPort
from fyralis.gateway.ports.channel import ChannelPort
from fyralis.gateway.ports.source import SourcePort


@dataclass(frozen=True, eq=False)
class ChannelBinding:
    installation: InstallationIdentity
    port: ChannelPort
    application: ChannelApplicationPort
    resolve_principal: Callable[[ChannelInput], PrincipalContext]
    family: Literal["channel"] = "channel"


@dataclass(frozen=True, eq=False)
class SourceBinding:
    installation: InstallationIdentity
    port: SourcePort
    family: Literal["source"] = "source"


class TrustedRegistry:
    def __init__(self) -> None:
        self._bindings: list[ChannelBinding | SourceBinding] = []

    def channel(
        self,
        installation: InstallationIdentity,
        port: ChannelPort,
        application: ChannelApplicationPort,
        resolve_principal: Callable[[ChannelInput], PrincipalContext],
    ) -> ChannelBinding:
        self._validate(port, installation, "channel")
        binding = ChannelBinding(installation, port, application, resolve_principal)
        self._bindings.append(binding)
        return binding

    def source(self, installation: InstallationIdentity, port: SourcePort) -> SourceBinding:
        self._validate(port, installation, "source")
        binding = SourceBinding(installation, port)
        self._bindings.append(binding)
        return binding

    def _validate(
        self, port: ChannelPort | SourcePort, installation: InstallationIdentity, family: str
    ) -> None:
        if port.contract_version != CONTRACT_VERSION or not port.plugin_id.strip():
            raise ValueError("Unsupported gateway plugin/version")
        if any(
            item.family == family
            and item.installation == installation
            and item.port.plugin_id == port.plugin_id
            for item in self._bindings
        ):
            raise ValueError("This plugin installation already has an active binding")

    def require(self, binding: ChannelBinding | SourceBinding, family: str) -> None:
        if binding.family != family or not any(binding is item for item in self._bindings):
            raise PermissionError("Unknown gateway binding or port family")
