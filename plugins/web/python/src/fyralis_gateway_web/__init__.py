"""Web ChannelPort over the fixed native in-process ASGI owner."""

import json
from collections.abc import Awaitable, Callable, Mapping
from contextvars import ContextVar
from datetime import UTC, datetime
from hashlib import sha256
from typing import Any
from uuid import uuid4

from fyralis.foundation import PrincipalContext
from fyralis.gateway.compatibility import verify_plugin_candidate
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
from fyralis.product.gateway_application import (
    NATIVE_WEB_AUTHORITY_HEADERS,
    NativeHttpExchange,
    NativeWebRequest,
    NativeWebResponse,
    ProductGatewayApplication,
    native_web_authority_headers,
)

ASGIReceive = Callable[[], Awaitable[dict[str, Any]]]
ASGISend = Callable[[dict[str, Any]], Awaitable[None]]
_active_delivery: ContextVar[tuple[ASGISend, NativeWebResponse, RenderPlan] | None] = ContextVar(
    "web_active_delivery", default=None
)


class WebChannelPort:
    plugin_id = "web"
    contract_version = "gateway-v1"
    capabilities = ChannelCapabilities("http", "explicit_native_review", 2**63 - 1)

    def __init__(self, principal_reference: str) -> None:
        self.principal_reference = principal_reference

    def normalize(self, inbound: object, installation: InstallationIdentity) -> ChannelInput:
        if not isinstance(inbound, (NativeWebRequest, NativeHttpExchange)):
            raise ValueError("The web channel requires a native web request")
        # Native IDs are descriptive references only. Native validation, identity,
        # body-conflict and journal ownership remain decisive after normalization.
        event = "web:" + uuid4().hex
        native_id: str | None = None
        context: tuple[str, ...] = ()
        body_digest: str | None = None
        conversation = event
        if isinstance(inbound, NativeWebRequest):
            body_digest = sha256(inbound.body).hexdigest()
            try:
                fields = json.loads(inbound.body)
            except (ValueError, UnicodeDecodeError):
                fields = None
            if isinstance(fields, dict):
                identifiers = [fields.get(key) for key in ("request_id", "command_id")]
                native_id = next(
                    (
                        item
                        for item in identifiers
                        if isinstance(item, str) and 1 <= len(item) <= 200
                    ),
                    None,
                )
                context = tuple(
                    fields[key]
                    for key in ("thread_id", "parent_request_id", "work_id")
                    if isinstance(fields.get(key), str) and 1 <= len(fields[key]) <= 200
                )
                if isinstance(fields.get("thread_id"), str) and fields["thread_id"] in context:
                    conversation = (
                        "web-thread:"
                        + sha256(
                            json.dumps(
                                [
                                    installation.tenant_id,
                                    installation.installation_id,
                                    installation.generation,
                                    self.principal_reference,
                                    fields["thread_id"],
                                ]
                            ).encode()
                        ).hexdigest()
                    )
            if native_id is not None:
                event = (
                    "web:"
                    + sha256(
                        json.dumps(
                            [
                                installation.tenant_id,
                                installation.installation_id,
                                installation.generation,
                                self.principal_reference,
                                inbound.method,
                                inbound.path,
                                native_id,
                            ]
                        ).encode()
                    ).hexdigest()
                )
                if not context:
                    conversation = event
        return ChannelInput(
            installation,
            event,
            self.principal_reference,
            conversation,
            inbound,
            "http",
            native_request_reference=native_id,
            native_context_references=context,
            body_sha256=body_digest,
            trace_reference=event,
        )

    def render(self, output: ChannelOutput, installation: InstallationIdentity) -> RenderPlan:
        response = output.native_result
        if not isinstance(response, NativeWebResponse):
            raise ValueError("Only an exact finite native response can be rendered")
        reference = "native-web:" + sha256(response.to_json().encode()).hexdigest()
        return RenderPlan(
            installation,
            reference,
            self.principal_reference,
            response.body,
            response.body_sha256,
            reference,
        )

    async def deliver(self, plan: RenderPlan) -> DeliveryEvidence:
        active = _active_delivery.get()
        if active is None:
            raise PermissionError("Web delivery requires its active transport exchange")
        send, response, expected = active
        if plan != expected or response.body != plan.payload:
            raise PermissionError("Web delivery differs from the native response")
        await send(
            {
                "type": "http.response.start",
                "status": response.status,
                "headers": list(response.headers),
            }
        )
        await send({"type": "http.response.body", "body": response.body})
        return DeliveryEvidence(
            plan.installation,
            plan.response_id,
            plan.destination,
            plan.payload_sha256,
            "http_written",
            "http_write",
            plan.native_release_reference,
            datetime.now(UTC),
        )

    def verify_delivery(
        self, plan: RenderPlan, evidence: DeliveryEvidence, cutoff: datetime
    ) -> bool:
        # An HTTP write proves neither rendered review completeness nor human observation.
        return False


class WebChannel:
    def __init__(
        self,
        installation: InstallationIdentity,
        principal: PrincipalContext,
        application: ProductGatewayApplication,
    ) -> None:
        registry = TrustedRegistry()
        self.core = GatewayCore(registry)
        self.binding = registry.channel(
            installation,
            WebChannelPort(str(principal.principal_id)),
            application,
            lambda _: principal,
        )

    @staticmethod
    def streams(method: str, path: str) -> bool:
        # Named transport exceptions only: events and existing binary custody.
        return (
            (
                method == "GET"
                and (path == "/events" or (path.startswith("/ask/") and path.endswith("/events")))
            )
            or (path == "/artifacts" and method == "POST")
            or (path.startswith("/artifacts/") and method == "GET")
            or (path.startswith("/media/") and method in {"POST", "PUT"})
            or (path.startswith("/media/uploads/") and path.endswith("/original"))
            or (path.startswith("/analytics/") and path.endswith(("/import", "/original")))
        )

    async def __call__(
        self, scope: Mapping[str, Any], receive: ASGIReceive, send: ASGISend
    ) -> None:
        if self.streams(scope["method"], scope["path"]):
            await self.core.invoke_async(self.binding, NativeHttpExchange(scope, receive, send))
            return
        body = bytearray()
        complete = True
        while True:
            message = await receive()
            if message.get("type") == "http.disconnect":
                # A partial disconnected request cannot become a completed command.
                return
            body.extend(message.get("body", b""))
            # Largest existing finite native reader is the 24MiB invoice/export
            # envelope. An overflow remains explicitly incomplete, never valid JSON.
            if len(body) > 24 * 1024 * 1024:
                complete = not message.get("more_body", False)
                break
            if not message.get("more_body", False):
                break
        headers = tuple(scope.get("headers", ()))
        authority = tuple(
            (key, value) for key, value in headers if key.lower() in NATIVE_WEB_AUTHORITY_HEADERS
        )
        public_headers = tuple(
            (key, value)
            for key, value in headers
            if key.lower() not in NATIVE_WEB_AUTHORITY_HEADERS
        )
        token = native_web_authority_headers.set(authority)
        try:
            result = await self.core.invoke_async(
                self.binding,
                NativeWebRequest(
                    scope["method"],
                    scope["path"],
                    scope.get("query_string", b""),
                    public_headers,
                    bytes(body),
                    complete,
                ),
            )
        finally:
            native_web_authority_headers.reset(token)
        response = result.native_result
        if not isinstance(response, NativeWebResponse):
            raise RuntimeError("The finite web application returned no native response")
        plan = self.core.render(self.binding, result)
        delivery_token = _active_delivery.set((send, response, plan))
        try:
            await self.core.deliver(self.binding, plan)
        finally:
            _active_delivery.reset(delivery_token)


verify_plugin_candidate(__file__)
