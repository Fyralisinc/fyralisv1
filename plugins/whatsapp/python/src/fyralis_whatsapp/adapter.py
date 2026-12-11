"""Native worker binding. Sender/context/receipt checks remain with their existing owners."""

import hashlib
import json
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal

from fyralis.foundation import PrincipalContext
from fyralis.gateway import CONTRACT_VERSION
from fyralis.gateway.contracts.channel import (
    ChannelCapabilities,
    ChannelInput,
    ChannelOutput,
    DeliveryEvidence,
    RenderPlan,
)
from fyralis.gateway.contracts.shared import InstallationIdentity
from fyralis.gateway.core import GatewayCore
from fyralis.gateway.registry import TrustedRegistry
from fyralis.product.ask import ProductAskRequest
from fyralis.product.gateway_application import ProductGatewayApplication, WorkspaceCommand


@dataclass(frozen=True)
class NativeWhatsAppCall:
    operation: Literal["accept", "read", "run", "cancel", "workspace"]
    payload: ProductAskRequest | WorkspaceCommand | str
    ingress: Any = None
    authority_cutoff_at: datetime | None = None
    conversation_reference: str | None = None


class WhatsAppChannelPort:
    plugin_id = "whatsapp"
    contract_version = CONTRACT_VERSION
    capabilities = ChannelCapabilities("whatsapp", "native_edge_sent", 65_536)

    def __init__(self, sender_reference: str) -> None:
        self.sender_reference = sender_reference
        self.transport: Any = None

    def render(self, output: ChannelOutput, installation: InstallationIdentity) -> RenderPlan:
        from fyralis.app.whatsapp_gateway import WhatsAppGatewayReplyV1
        from fyralis.app.whatsapp_workspace_outcomes import WhatsAppWorkOutcomeV1
        from fyralis_whatsapp.rendering import render_reply

        if not isinstance(output.native_result, (WhatsAppGatewayReplyV1, WhatsAppWorkOutcomeV1)):
            raise ValueError("WhatsApp rendering requires exact retained native reply bytes")
        return render_reply(output.native_result, installation)

    def deliver(self, plan: RenderPlan) -> DeliveryEvidence:
        if self.transport is None:
            raise PermissionError("WhatsApp delivery requires the native store and publisher")
        delivery: DeliveryEvidence = self.transport.deliver(plan)
        return delivery

    def verify_delivery(
        self, plan: RenderPlan, evidence: DeliveryEvidence, cutoff: datetime
    ) -> bool:
        return bool(
            self.transport is not None and self.transport.verify_delivery(plan, evidence, cutoff)
        )

    def normalize(self, inbound: object, installation: InstallationIdentity) -> ChannelInput:
        if not isinstance(inbound, NativeWhatsAppCall):
            raise ValueError("WhatsApp application input must come from the verified native worker")
        payload = inbound.payload
        if not isinstance(payload, (ProductAskRequest, WorkspaceCommand, str)):
            raise ValueError(
                "Use a native Ask request, request reference or closed workspace command"
            )
        reference = (
            payload.request_id
            if isinstance(payload, (ProductAskRequest, WorkspaceCommand))
            else payload
        )
        thread = (
            payload.thread_id
            if isinstance(payload, ProductAskRequest)
            else inbound.conversation_reference
        )
        encoded = (
            payload.model_dump_json().encode()
            if isinstance(payload, ProductAskRequest)
            else json.dumps(
                {
                    "operation": payload.operation,
                    "arguments": payload.arguments,
                    "request_id": payload.request_id,
                },
                sort_keys=True,
                separators=(",", ":"),
            ).encode()
            if isinstance(payload, WorkspaceCommand)
            else payload.encode()
        )
        return ChannelInput(
            installation,
            inbound.ingress.event_id if inbound.ingress is not None else reference or "native",
            self.sender_reference,
            thread or reference or "native",
            payload,
            inbound.operation,
            original_received_at=inbound.ingress.received_at
            if inbound.ingress is not None
            else None,
            authority_cutoff_at=inbound.authority_cutoff_at,
            native_request_reference=reference,
            native_context_references=(
                ("whatsapp-event:" + inbound.ingress.event_id,)
                if inbound.ingress is not None
                else ()
            )
            + (("native-thread:" + thread,) if thread is not None else ()),
            body_sha256=hashlib.sha256(encoded).hexdigest(),
            trace_reference=reference,
        )


class WhatsAppApplicationBinding:
    """One installed application and native durable store, reused by text/voice/uploads."""

    def __init__(
        self,
        application: Any,
        principal: PrincipalContext,
        installation: InstallationIdentity,
        *,
        workspace_actions: Any = None,
        sender_reference: str,
    ) -> None:
        self.native_application = application
        self.principal = principal
        self.native_workspace_actions = workspace_actions
        self._ingress: ContextVar[Any] = ContextVar("whatsapp-native-ingress", default=None)
        registry = TrustedRegistry()
        self.port = WhatsAppChannelPort(sender_reference)
        self.binding = registry.channel(
            installation,
            self.port,
            ProductGatewayApplication(application, workspace_actions=workspace_actions),
            lambda _: principal,
        )
        self.core = GatewayCore(registry)
        self.workspace_actions = (
            WhatsAppWorkspaceBinding(self) if workspace_actions is not None else None
        )

    def bind_delivery(self, store: Any, publisher: Any) -> None:
        from fyralis_whatsapp.transport import WhatsAppTransport

        self.port.transport = WhatsAppTransport(store, publisher)

    def publish_reply(self, reply: Any) -> Any:
        from fyralis.connectors import NormalizationPublishReceiptV1

        plan = self.core.render(self.binding, ChannelOutput(reply))
        evidence = self.core.deliver_now(self.binding, plan)
        return NormalizationPublishReceiptV1.model_validate_json(
            evidence.native_receipt_reference, strict=True
        )

    def _invoke(self, principal: PrincipalContext, operation: Any, payload: Any) -> Any:
        if principal != self.principal:
            raise PermissionError("WhatsApp application principal differs from its trusted binding")
        ingress = self._ingress.get()
        return self.core.invoke(
            self.binding,
            NativeWhatsAppCall(
                operation,
                payload,
                ingress[0] if ingress else None,
                ingress[1] if ingress else None,
                ingress[2] if ingress else None,
            ),
        ).native_result

    @contextmanager
    def admitted_ingress(self, message: Any, row: dict[str, Any]) -> Iterator[None]:
        token = self._ingress.set(
            (
                message,
                row["authority_cutoff_at"],
                (row.get("workspace_context") or {}).get("thread_id"),
            )
        )
        try:
            yield
        finally:
            self._ingress.reset(token)

    def accept(self, principal: PrincipalContext, request: ProductAskRequest) -> Any:
        return self._invoke(principal, "accept", request)

    def read(self, principal: PrincipalContext, request_id: str) -> Any:
        return self._invoke(principal, "read", request_id)

    def run(self, principal: PrincipalContext, request_id: str) -> Any:
        return self._invoke(principal, "run", request_id)

    def cancel(self, principal: PrincipalContext, request_id: str) -> Any:
        return self._invoke(principal, "cancel", request_id)

    @property
    def answering(self) -> Any:
        return self.native_application.answering

    @property
    def questions(self) -> Any:
        return self.native_application.questions

    @property
    def work(self) -> Any:
        return self.native_application.work


class WhatsAppWorkspaceBinding:
    def __init__(self, application: WhatsAppApplicationBinding) -> None:
        self.application = application

    def execute(
        self,
        principal: PrincipalContext,
        operation: str,
        arguments: dict[str, Any],
        *,
        request_id: str,
    ) -> Any:
        return self.application._invoke(
            principal, "workspace", WorkspaceCommand(operation, arguments, request_id)
        )

    def authorize(
        self, principal: PrincipalContext, operation: str, arguments: dict[str, Any], result: Any
    ) -> None:
        self.application.native_workspace_actions.authorize(principal, operation, arguments, result)

    @property
    def work(self) -> Any:
        return self.application.native_workspace_actions.work

    @property
    def presets(self) -> Any:
        return self.application.native_workspace_actions.presets
