"""Approved MCP operations share the native tool dispatcher and action journal.

Server annotations do not grant authority or establish whether an operation writes.
A host installer pins schemas, types, resource resolution and write confirmation.
"""

import asyncio
import hashlib
from collections.abc import Callable, Coroutine, Mapping
from dataclasses import dataclass, replace
from typing import Any, Literal, Protocol, TypeVar

from fyralis.foundation import Contract
from fyralis.tools import ToolBinding, ToolContext, ToolRef, ToolResource, canonical_json

T = TypeVar("T")


class McpTransport(Protocol):
    def list_tools(self) -> tuple[dict[str, Any], ...]: ...
    def call(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]: ...


class McpSessionTransport:
    """Use an initialized SDK ClientSession on its owning event loop from a work thread.

    Session/transport credentials and lifecycle belong to trusted host composition.
    No endpoint, command, environment or credential comes from a work request.
    """

    def __init__(self, session: Any, loop: asyncio.AbstractEventLoop, *, timeout: float = 30):
        self.session, self.loop, self.timeout = session, loop, timeout

    def _run(self, factory: Callable[[], Coroutine[Any, Any, T]]) -> T:
        try:
            if asyncio.get_running_loop() is self.loop:
                raise RuntimeError("MCP work dispatch must run outside the session event loop")
        except RuntimeError as error:
            if str(error) != "no running event loop":
                raise
        future = asyncio.run_coroutine_threadsafe(factory(), self.loop)
        try:
            return future.result(timeout=self.timeout)
        except TimeoutError:
            future.cancel()
            raise

    def list_tools(self) -> tuple[dict[str, Any], ...]:
        async def listing() -> tuple[dict[str, Any], ...]:
            from mcp_types import PaginatedRequestParams

            found: list[dict[str, Any]] = []
            cursors: set[str] = set()
            cursor = None
            for _ in range(20):
                params = PaginatedRequestParams(cursor=cursor) if cursor else None
                page = await self.session.list_tools(params=params)
                found.extend(t.model_dump(mode="json", by_alias=True) for t in page.tools)
                cursor = page.next_cursor
                if not cursor:
                    if len({t["name"] for t in found}) != len(found):
                        raise ValueError("MCP tool listing contains duplicate names")
                    return tuple(found)
                if cursor in cursors:
                    raise ValueError("MCP tool listing repeated a cursor")
                cursors.add(cursor)
            raise ValueError("MCP tool listing exceeded its page limit")

        return self._run(listing)

    def call(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        async def calling() -> dict[str, Any]:
            result = await self.session.call_tool(
                name, arguments, read_timeout_seconds=self.timeout
            )
            return dict(result.model_dump(mode="json", by_alias=True))

        return self._run(calling)


@dataclass(frozen=True)
class McpOperation:
    ref: ToolRef
    remote_name: str
    description: str
    effect: Literal["read", "write"]
    input_type: type[Contract]
    output_type: type[Contract]
    input_schema_sha256: str
    resolve: Callable[[ToolContext, Contract], tuple[ToolResource, ...]]
    # Persist native identity from a write acknowledgment before separate read confirmation.
    acknowledgment: Callable[[Mapping[str, Any]], str] | None = None
    confirm: Callable[[McpTransport, ToolContext, Contract], Contract | None] | None = None


def mcp_bindings(
    connection_id: str, transport: McpTransport, operations: tuple[McpOperation, ...]
) -> tuple[ToolBinding, ...]:
    offered = {t["name"]: t for t in transport.list_tools()}
    bindings = []
    for operation in operations:
        remote = offered.get(operation.remote_name)
        if (
            remote is None
            or hashlib.sha256(canonical_json(remote["inputSchema"]).encode()).hexdigest()
            != operation.input_schema_sha256
        ):
            raise ValueError(
                "Installed MCP tool schema is missing or changed; requalify its version"
            )
        if operation.effect not in {"read", "write"}:
            raise ValueError("Host must classify every installed MCP operation")
        if operation.effect == "write" and (
            operation.acknowledgment is None or operation.confirm is None
        ):
            raise ValueError(
                "MCP writes require native acknowledgment and independent confirmation"
            )

        def invoke(
            context: ToolContext, arguments: Contract, op: McpOperation = operation
        ) -> Contract:
            context.check_dispatch()
            payload = transport.call(op.remote_name, arguments.model_dump(mode="json"))
            if payload.get("isError") or "structuredContent" not in payload:
                # A tool error does not establish that an external write never happened.
                raise ValueError("MCP tool returned no qualified structured confirmation")
            structured = payload["structuredContent"]
            if not isinstance(structured, dict):
                raise ValueError("MCP tool returned nonobject structured content")
            if op.effect == "read":
                return op.output_type.model_validate_json(canonical_json(structured))
            assert op.acknowledgment is not None and op.confirm is not None
            acknowledgment = op.acknowledgment(structured)
            context.acknowledge(acknowledgment)
            confirmed = op.confirm(
                transport, replace(context, acknowledgment_json=acknowledgment), arguments
            )
            if confirmed is None:
                raise ValueError("MCP write needs independent read confirmation")
            return confirmed

        def reconcile(
            context: ToolContext, arguments: Contract, op: McpOperation = operation
        ) -> Contract | None:
            context.check_dispatch()
            return op.confirm(transport, context, arguments) if op.confirm is not None else None

        bindings.append(
            ToolBinding(
                operation.ref,
                operation.description,
                operation.effect,
                connection_id,
                operation.input_type,
                operation.output_type,
                operation.resolve,
                invoke,
                reconcile if operation.effect == "write" else None,
            )
        )
    return tuple(bindings)
