"""Application-side gateway port over the configured native owners, without HTTP loopback."""

import json
from base64 import b64decode, b64encode
from collections.abc import Awaitable, Callable, Mapping
from contextvars import ContextVar
from dataclasses import dataclass
from hashlib import sha256
from typing import Any

from fyralis.foundation import PrincipalContext
from fyralis.gateway.contracts.channel import ChannelInput, ChannelOutput
from fyralis.product.ask import ProductAskApplication, ProductAskRequest

ASGIReceive = Callable[[], Awaitable[dict[str, Any]]]
ASGISend = Callable[[dict[str, Any]], Awaitable[None]]
NativeHttpHandler = Callable[[Mapping[str, Any], ASGIReceive, ASGISend], Awaitable[None]]


@dataclass(frozen=True)
class WorkspaceCommand:
    operation: str
    arguments: dict[str, Any]
    request_id: str


@dataclass(frozen=True)
class NativeHttpExchange:
    scope: Mapping[str, Any]
    receive: ASGIReceive
    send: ASGISend


NATIVE_WEB_AUTHORITY_HEADERS = frozenset(
    {b"authorization", b"cookie", b"x-fyralis-csrf", b"x-fyralis-session-context"}
)

# Active transport authority is ephemeral and never part of serializable replay data.
native_web_authority_headers: ContextVar[tuple[tuple[bytes, bytes], ...]] = ContextVar(
    "native_web_authority_headers", default=()
)


@dataclass(frozen=True)
class NativeWebRequest:
    """Finite wire data only; handlers and authority come from composition."""

    method: str
    path: str
    query_string: bytes
    headers: tuple[tuple[bytes, bytes], ...]
    body: bytes
    body_complete: bool = True

    def __post_init__(self) -> None:
        if any(key.lower() in NATIVE_WEB_AUTHORITY_HEADERS for key, _ in self.headers):
            raise ValueError("Live web credentials are not serializable request data")
        if type(self.body_complete) is not bool:
            raise ValueError("Request body completeness must be explicit")

    def to_json(self) -> str:
        return json.dumps(
            {
                "method": self.method,
                "path": self.path,
                "query_string": b64encode(self.query_string).decode("ascii"),
                "headers": [
                    [b64encode(k).decode("ascii"), b64encode(v).decode("ascii")]
                    for k, v in self.headers
                ],
                "body": b64encode(self.body).decode("ascii"),
                "body_complete": self.body_complete,
            },
            sort_keys=True,
            separators=(",", ":"),
        )

    @classmethod
    def from_json(cls, raw: str) -> "NativeWebRequest":
        value = json.loads(raw)
        if not isinstance(value, dict) or set(value) != {
            "method",
            "path",
            "query_string",
            "headers",
            "body",
            "body_complete",
        }:
            raise ValueError("Use the closed native web request fields")
        if not isinstance(value["method"], str) or not isinstance(value["path"], str):
            raise ValueError("Use text method and path")
        return cls(
            value["method"],
            value["path"],
            b64decode(value["query_string"], validate=True),
            tuple(
                (b64decode(k, validate=True), b64decode(v, validate=True))
                for k, v in value["headers"]
            ),
            b64decode(value["body"], validate=True),
            value["body_complete"],
        )


@dataclass(frozen=True)
class NativeWebResponse:
    status: int
    headers: tuple[tuple[bytes, bytes], ...]
    body: bytes

    def to_json(self) -> str:
        return json.dumps(
            {
                "status": self.status,
                "headers": [
                    [b64encode(k).decode("ascii"), b64encode(v).decode("ascii")]
                    for k, v in self.headers
                ],
                "body": b64encode(self.body).decode("ascii"),
                "body_sha256": self.body_sha256,
            },
            sort_keys=True,
            separators=(",", ":"),
        )

    @property
    def body_sha256(self) -> str:
        return sha256(self.body).hexdigest()


class ProductGatewayApplication:
    """A closed bridge; no operation-name to arbitrary callable/tool dispatch."""

    def __init__(
        self,
        application: ProductAskApplication,
        *,
        workspace_actions: Any = None,
        native_http: NativeHttpHandler | None = None,
    ) -> None:
        self.application = application
        self.workspace_actions = workspace_actions
        self.native_http = native_http

    def dispatch(self, principal: PrincipalContext, request: ChannelInput) -> ChannelOutput:
        payload = request.payload
        if request.operation == "accept" and isinstance(payload, ProductAskRequest):
            result = self.application.accept(principal, payload)
        elif request.operation == "read" and isinstance(payload, str):
            result = self.application.read(principal, payload)
        elif request.operation == "run" and isinstance(payload, str):
            result = self.application.run(principal, payload)
        elif request.operation == "cancel" and isinstance(payload, str):
            result = self.application.cancel(principal, payload)
        elif request.operation == "workspace" and isinstance(payload, WorkspaceCommand):
            if self.workspace_actions is None:
                raise PermissionError("Workspace controls are unavailable in this configured host")
            result = self.workspace_actions.execute(
                principal, payload.operation, payload.arguments, request_id=payload.request_id
            )
        else:
            raise ValueError("Unsupported channel request; use the configured native operation")
        return ChannelOutput(result)

    async def dispatch_async(
        self, principal: PrincipalContext, request: ChannelInput
    ) -> ChannelOutput:
        if request.operation != "http":
            raise ValueError("An asynchronous channel requires a native web request")
        if self.native_http is None:
            raise PermissionError("The native web host is unavailable")
        if isinstance(request.payload, NativeHttpExchange):
            # Explicit streaming/upload compatibility. Native custody and release stay decisive.
            exchange = request.payload
            await self.native_http(exchange.scope, exchange.receive, exchange.send)
            return ChannelOutput(None)
        if not isinstance(request.payload, NativeWebRequest):
            raise ValueError("Unsupported native web request")
        wire = request.payload
        messages: list[dict[str, Any]] = []
        consumed = False

        async def receive() -> dict[str, Any]:
            nonlocal consumed
            if consumed:
                return {"type": "http.disconnect"}
            consumed = True
            return {"type": "http.request", "body": wire.body, "more_body": not wire.body_complete}

        async def capture(message: dict[str, Any]) -> None:
            messages.append(message)

        # Native authentication, JSON validation, command journals and fresh release
        # execute here, through the fixed owner. Cold retries reuse their native IDs.
        await self.native_http(
            {
                "type": "http",
                "method": wire.method,
                "path": wire.path,
                "query_string": wire.query_string,
                "headers": [*wire.headers, *native_web_authority_headers.get()],
            },
            receive,
            capture,
        )
        if not messages or messages[0].get("type") != "http.response.start":
            raise RuntimeError("The native finite response did not start")
        if any(item.get("more_body") for item in messages[1:]):
            raise RuntimeError("A streaming response requires its explicit transport binding")
        return ChannelOutput(
            NativeWebResponse(
                messages[0]["status"],
                tuple(messages[0].get("headers", ())),
                b"".join(item.get("body", b"") for item in messages[1:]),
            )
        )
