from collections.abc import Awaitable
from datetime import datetime
from typing import Protocol

from fyralis.gateway.contracts.channel import (
    ChannelCapabilities,
    ChannelInput,
    ChannelOutput,
    DeliveryEvidence,
    RenderPlan,
)
from fyralis.gateway.contracts.shared import InstallationIdentity


class ChannelPort(Protocol):
    plugin_id: str
    contract_version: str
    capabilities: ChannelCapabilities

    def normalize(self, inbound: object, installation: InstallationIdentity) -> ChannelInput: ...

    def render(self, output: ChannelOutput, installation: InstallationIdentity) -> RenderPlan: ...

    def deliver(self, plan: RenderPlan) -> DeliveryEvidence | Awaitable[DeliveryEvidence]: ...

    def verify_delivery(
        self, plan: RenderPlan, evidence: DeliveryEvidence, cutoff: datetime
    ) -> bool: ...
