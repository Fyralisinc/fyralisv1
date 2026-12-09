"""Minimal typed handoff. Native owners alone authorize, journal and execute business work."""

import hashlib
import inspect
from collections.abc import Callable
from datetime import datetime

from fyralis.foundation import PrincipalContext
from fyralis.gateway.contracts.channel import (
    ChannelInput,
    ChannelOutput,
    DeliveryEvidence,
    RenderPlan,
)
from fyralis.gateway.contracts.source import SourceOperation, SourceResult
from fyralis.gateway.registry import ChannelBinding, SourceBinding, TrustedRegistry
from fyralis.gateway.store import NativeChannelStore


class GatewayCore:
    def __init__(self, registry: TrustedRegistry) -> None:
        self.registry = registry

    def _channel(
        self, binding: ChannelBinding, inbound: object
    ) -> tuple[PrincipalContext, ChannelInput]:
        self.registry.require(binding, "channel")
        request = binding.port.normalize(inbound, binding.installation)
        if not isinstance(request, ChannelInput) or request.installation != binding.installation:
            raise PermissionError("Channel installation differs from trusted registration")
        if request.schema_version != "gateway-channel-input-v1":
            raise ValueError("Unsupported channel input version")
        if request.authority_cutoff_at is not None and (
            request.original_received_at is None
            or request.original_received_at.utcoffset() is None
            or request.authority_cutoff_at.utcoffset() is None
            or request.authority_cutoff_at > request.original_received_at
        ):
            raise PermissionError("Channel authority cutoff differs from its original ingress")
        principal = binding.resolve_principal(request)
        if str(principal.tenant_id) != binding.installation.tenant_id:
            raise PermissionError("Resolved principal differs from the installation tenant")
        return principal, request

    def invoke(self, binding: ChannelBinding, inbound: object) -> ChannelOutput:
        principal, request = self._channel(binding, inbound)
        return NativeChannelStore(binding.application).handoff(principal, request)

    async def invoke_async(self, binding: ChannelBinding, inbound: object) -> ChannelOutput:
        principal, request = self._channel(binding, inbound)
        return await NativeChannelStore(binding.application).handoff_async(principal, request)

    def read(
        self,
        binding: SourceBinding,
        operation: SourceOperation,
        check_authority: Callable[[], None],
    ) -> SourceResult:
        self.registry.require(binding, "source")
        if not isinstance(operation, SourceOperation) or (
            operation.schema_version != "gateway-source-operation-v1"
            or operation.installation != binding.installation
            or operation.method != binding.port.method
            or operation.profile != binding.port.profile
        ):
            raise PermissionError("Source operation differs from its registered native profile")
        check_authority()
        return binding.port.read(operation, check_authority)

    def render(self, binding: ChannelBinding, output: ChannelOutput) -> RenderPlan:
        self.registry.require(binding, "channel")
        plan = binding.port.render(output, binding.installation)
        if (
            plan.installation != binding.installation
            or hashlib.sha256(plan.payload).hexdigest() != plan.payload_sha256
            or len(plan.payload) > binding.port.capabilities.max_render_bytes
        ):
            raise ValueError("Rendered bytes differ from their registered response")
        return plan

    async def deliver(self, binding: ChannelBinding, plan: RenderPlan) -> DeliveryEvidence:
        self.registry.require(binding, "channel")
        if (
            plan.installation != binding.installation
            or hashlib.sha256(plan.payload).hexdigest() != plan.payload_sha256
        ):
            raise PermissionError("Delivery plan differs from its registered installation or bytes")
        delivery = binding.port.deliver(plan)
        return await delivery if inspect.isawaitable(delivery) else delivery

    def deliver_now(self, binding: ChannelBinding, plan: RenderPlan) -> DeliveryEvidence:
        self.registry.require(binding, "channel")
        if (
            plan.installation != binding.installation
            or hashlib.sha256(plan.payload).hexdigest() != plan.payload_sha256
        ):
            raise PermissionError("Delivery plan differs from its registered installation or bytes")
        delivery = binding.port.deliver(plan)
        if inspect.isawaitable(delivery):
            raise ValueError("This channel requires asynchronous transport delivery")
        return delivery

    def presented(
        self,
        binding: ChannelBinding,
        plan: RenderPlan,
        evidence: DeliveryEvidence,
        cutoff: datetime,
    ) -> bool:
        self.registry.require(binding, "channel")
        if (
            plan.installation != binding.installation
            or evidence.installation != plan.installation
            or evidence.response_id != plan.response_id
            or evidence.destination != plan.destination
            or evidence.payload_sha256 != plan.payload_sha256
            or evidence.state != "sent"
            or evidence.assurance != binding.port.capabilities.presentation_assurance
            or evidence.confirmed_at is None
            or evidence.confirmed_at.utcoffset() is None
            or cutoff.utcoffset() is None
            or evidence.confirmed_at > cutoff
        ):
            return False
        return binding.port.verify_delivery(plan, evidence, cutoff)
