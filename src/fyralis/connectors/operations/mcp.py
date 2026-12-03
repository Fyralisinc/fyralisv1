"""Approved MCP operations share the native tool dispatcher and action journal.

Server annotations do not grant authority or establish whether an operation writes.
A host installer pins schemas, types, resource resolution and write confirmation.
"""

import asyncio
import hashlib
from collections.abc import Callable, Coroutine, Mapping
from copy import deepcopy
from dataclasses import dataclass, replace
from typing import Annotated, Any, Literal, Protocol, TypeVar

from jsonschema import Draft202012Validator  # type: ignore[import-untyped]
from pydantic import ConfigDict, Field, model_validator
from referencing import Registry

from fyralis.foundation import AccessLabel, Contract
from fyralis.tools import (
    ToolBinding,
    ToolConnection,
    ToolContext,
    ToolRef,
    ToolRejected,
    ToolResource,
    canonical_json,
)
from fyralis.tools.reconciliation import confirmed_readback

T = TypeVar("T")
Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
RecordId = Annotated[str, Field(min_length=1, max_length=200)]


def _digest(value: object) -> str:
    return hashlib.sha256(canonical_json(value).encode()).hexdigest()


def mcp_installation_ref(connection_id: str, definition: ToolRef) -> ToolRef:
    """Use one existing journal/ref slot for an exact account-bound installation."""
    identifier = _digest([connection_id, definition.tool_id])
    return ToolRef(
        tool_id=f"mcp.{definition.tool_id[:100]}.{identifier}", version=definition.version
    )


def mcp_resource_id(connection_id: str, native_id: str) -> str:
    return "mcp-resource:" + _digest([connection_id, native_id])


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


class McpReadInstallation(Contract):
    """Host-approved configuration for one structured, record-scoped read."""

    definition: ToolRef
    remote_name: Annotated[str, Field(min_length=1, max_length=128)]
    description: Annotated[str, Field(min_length=1, max_length=200)]
    input_schema_sha256: Digest
    output_schema_sha256: Digest
    resource_argument: Annotated[str, Field(min_length=1, max_length=128)]
    resource_labels: Annotated[dict[RecordId, frozenset[str]], Field(min_length=1, max_length=256)]


def _schema_validator(schema: dict[str, Any]) -> Draft202012Validator:
    if schema.get("type") != "object" or len(canonical_json(schema).encode()) > 64_000:
        raise ValueError("A configured MCP read needs a bounded structured object schema")
    if schema.get("$schema", "https://json-schema.org/draft/2020-12/schema") != (
        "https://json-schema.org/draft/2020-12/schema"
    ):
        raise ValueError("Use a JSON Schema 2020-12 contract for a configured MCP read")
    Draft202012Validator.check_schema(schema)
    # Schema references resolve only against the pinned document, with no network retrieval.
    return Draft202012Validator(schema, registry=Registry())


def _structured_contract(schema: dict[str, Any]) -> type[Contract]:
    validator = _schema_validator(schema)

    class McpRecord(Contract):
        model_config = ConfigDict(extra="allow", frozen=True, strict=True)

        @model_validator(mode="before")
        @classmethod
        def check_schema(cls, value: Any) -> Any:
            if not validator.is_valid(value):
                raise ValueError("Record does not match the approved MCP schema")
            return value

        @classmethod
        def model_json_schema(cls, *args: Any, **kwargs: Any) -> dict[str, Any]:
            return deepcopy(schema)

    return McpRecord


def mcp_read_bindings(
    connection: ToolConnection,
    transport: McpTransport,
    installations: tuple[McpReadInstallation, ...],
) -> tuple[ToolBinding, ...]:
    """Install reviewed reads from MCP schemas with account-specific record identities."""
    if not connection.active:
        raise ValueError("Install an active MCP account")
    offered = {tool["name"]: tool for tool in transport.list_tools()}
    return tuple(
        _mcp_read_binding(connection, transport, spec, offered.get(spec.remote_name))
        for spec in installations
    )


def _mcp_read_binding(
    connection: ToolConnection,
    transport: McpTransport,
    spec: McpReadInstallation,
    remote: dict[str, Any] | None,
) -> ToolBinding:
    input_schema, output_schema = (
        (remote or {}).get("inputSchema"),
        (remote or {}).get("outputSchema"),
    )
    if (
        not isinstance(input_schema, dict)
        or not isinstance(output_schema, dict)
        or _digest(input_schema) != spec.input_schema_sha256
        or _digest(output_schema) != spec.output_schema_sha256
    ):
        raise ValueError("Installed MCP read schema is missing or changed; requalify its version")
    field = spec.resource_argument
    if (
        field not in input_schema.get("required", ())
        or input_schema.get("properties", {}).get(field, {}).get("type") != "string"
    ):
        raise ValueError("A configured MCP read must require its declared string resource argument")
    remote_input = _schema_validator(input_schema)
    ids = {mcp_resource_id(connection.connection_id, key): key for key in spec.resource_labels}
    labels = dict(spec.resource_labels)
    local_input = deepcopy(input_schema)
    local_input["properties"][field] = {
        "type": "string",
        "pattern": "^mcp-resource:[0-9a-f]{64}$",
        "description": "Account-scoped record reference issued for this tool",
    }
    output_type = _structured_contract(output_schema)

    def resolve(context: ToolContext, arguments: Contract) -> tuple[ToolResource, ...]:
        resource = arguments.model_dump(mode="json")[field]
        if resource not in ids:
            raise ToolRejected(
                "resource_denied", "Choose a record from this connected MCP account."
            )
        return (
            ToolResource(
                connection_id=context.connection.connection_id,
                resource_id=resource,
                role="input",
                label=AccessLabel(
                    tenant_id=connection.tenant_id, required_compartments=labels[ids[resource]]
                ),
            ),
        )

    def invoke(context: ToolContext, arguments: Contract) -> Contract:
        payload = arguments.model_dump(mode="json")
        payload[field] = ids[payload[field]]
        if not remote_input.is_valid(payload):
            raise ToolRejected("invalid_arguments", "Use the approved MCP input contract.")
        context.check_dispatch()
        result = transport.call(spec.remote_name, payload)
        if result.get("isError") or not isinstance(result.get("structuredContent"), dict):
            raise ToolRejected(
                "mcp_read_failed", "The connected account returned no verified read result."
            )
        return output_type.model_validate_json(canonical_json(result["structuredContent"]))

    return ToolBinding(
        ref=mcp_installation_ref(connection.connection_id, spec.definition),
        description=spec.description,
        effect="read",
        connection_id=connection.connection_id,
        input_type=_structured_contract(local_input),
        output_type=output_type,
        resolve=resolve,
        invoke=invoke,
        expected_connection=connection,
    )


def mcp_bindings(
    connection_id: str,
    transport: McpTransport,
    operations: tuple[McpOperation, ...],
    *,
    account: ToolConnection | None = None,
) -> tuple[ToolBinding, ...]:
    if account is not None and (account.connection_id != connection_id or not account.active):
        raise ValueError("Use the exact active MCP account for scoped tool installation")
    offered = {t["name"]: t for t in transport.list_tools()}
    bindings = []
    for operation in operations:
        remote = offered.get(operation.remote_name)
        if remote is None or _digest(remote["inputSchema"]) != operation.input_schema_sha256:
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
                mcp_installation_ref(connection_id, operation.ref)
                if account is not None
                else operation.ref,
                operation.description,
                operation.effect,
                connection_id,
                operation.input_type,
                operation.output_type,
                operation.resolve,
                invoke,
                confirmed_readback(reconcile) if operation.effect == "write" else None,
                expected_connection=account,
            )
        )
    return tuple(bindings)
