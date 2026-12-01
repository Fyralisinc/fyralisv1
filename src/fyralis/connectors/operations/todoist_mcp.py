"""An account-scoped Todoist task reader and exact description update."""

from collections.abc import Callable, Mapping
from hashlib import sha256
from typing import Annotated, Any, Literal

from pydantic import Field

from fyralis.connectors.operations.mcp import (
    McpOperation,
    McpTransport,
    mcp_bindings,
    mcp_installation_ref,
    mcp_resource_id,
)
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

READ = ToolRef(tool_id="todoist.task.read", version=1)
UPDATE = ToolRef(tool_id="todoist.task.update_description", version=1)
VERIFY = ToolRef(tool_id="todoist.task.verify_description", version=1)
FIND, EDIT = "find-tasks", "update-tasks"
Description = Annotated[str, Field(min_length=1, max_length=4096)]


class TodoistTask(Contract):
    resource_id: str


class TodoistDescription(TodoistTask):
    description: Description


class TodoistVerification(TodoistTask):
    expected_description: Description


class TodoistTaskSnapshot(TodoistTask):
    task_id: str
    title: str
    description: str
    present: bool = True
    verified: bool = False


def todoist_mcp_bindings(
    connection: ToolConnection,
    transport: McpTransport,
    *,
    project_id: str,
    task_id: str,
    label: AccessLabel,
    schema_digests: Mapping[str, Mapping[str, str]],
) -> tuple[ToolBinding, ...]:
    """Install the reviewed Todoist methods for a task in an allowed project."""
    if connection.provider != "todoist" or label.tenant_id != connection.tenant_id:
        raise ValueError("Use the installed Todoist account and its data label")
    listing = tuple(tool for tool in transport.list_tools() if tool["name"] in {FIND, EDIT})
    observed = {
        tool["name"]: {
            name: sha256(canonical_json(tool[name]).encode()).hexdigest()
            for name in ("inputSchema", "outputSchema")
        }
        for tool in listing
        if tool.get("inputSchema") and tool.get("outputSchema")
    }
    if set(observed) != {FIND, EDIT} or observed != schema_digests or len(listing) != 2:
        raise ValueError("Todoist MCP schemas changed or are incomplete")

    resource = mcp_resource_id(connection.connection_id, task_id)

    def result(name: str, args: dict[str, Any]) -> dict[str, Any]:
        response = transport.call(name, args)
        data = response.get("structuredContent")
        if response.get("isError") or not isinstance(data, dict):
            raise ValueError("Todoist returned no qualified structured result")
        return data

    def snapshot(row: dict[str, Any], expected: str | None) -> TodoistTaskSnapshot:
        if row["id"] != task_id or row["projectId"] != project_id:
            raise ValueError("Todoist returned a task outside the configured project")
        return TodoistTaskSnapshot(
            resource_id=resource,
            task_id=row["id"],
            title=row["content"],
            description=row["description"],
            verified=expected is not None and expected == row["description"],
        )

    def read(expected: str | None) -> TodoistTaskSnapshot:
        data = result(
            FIND, {"projectId": project_id, "limit": 50, "responsibleUserFiltering": "all"}
        )
        matches = [row for row in data["tasks"] if row["id"] == task_id]
        if len(matches) != 1:
            raise ToolRejected(
                "todoist_task_unavailable",
                "The exact task was not found in the authorized Todoist project page.",
            )
        return snapshot(matches[0], expected)

    class ScopedTransport:
        def list_tools(self) -> tuple[dict[str, Any], ...]:
            return listing

        def call(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
            if name == FIND:
                payload = read(args.get("expected_description"))
            elif name == EDIT:
                desc = args["description"]
                data = result(EDIT, {"tasks": [{"id": task_id, "description": desc}]})
                if (
                    data["updatedTaskIds"] != [task_id]
                    or data["failures"]
                    or len(data["tasks"]) != 1
                ):
                    raise ValueError("Todoist did not acknowledge exactly one task update")
                payload = snapshot(data["tasks"][0], None)
            else:
                raise ValueError("Unknown Todoist operation")
            return {"structuredContent": payload.model_dump(mode="json")}

    def resolve(
        role: Literal["input", "target"],
    ) -> Callable[[ToolContext, Contract], tuple[ToolResource, ...]]:
        def exact(context: ToolContext, raw: Contract) -> tuple[ToolResource, ...]:
            args = TodoistTask.model_validate(raw)
            if args.resource_id != resource:
                raise ToolRejected(
                    "resource_denied", "Choose the exact task in the connected Todoist account."
                )
            return (
                ToolResource(
                    connection_id=context.connection.connection_id,
                    resource_id=resource,
                    role=role,
                    label=label,
                ),
            )

        return exact

    def confirm(
        _transport: McpTransport, context: ToolContext, raw: Contract
    ) -> TodoistTaskSnapshot | None:
        args = TodoistDescription.model_validate(raw)
        if context.acknowledgment_json is None:
            return None
        acknowledgment = TodoistTaskSnapshot.model_validate_json(context.acknowledgment_json)
        if acknowledgment.task_id != task_id or acknowledgment.resource_id != resource:
            return None
        context.check_dispatch()
        current = read(args.description)
        return current if current.verified else None

    return mcp_bindings(
        connection.connection_id,
        ScopedTransport(),
        (
            McpOperation(
                READ,
                FIND,
                "Read the scoped Todoist task and its current description.",
                "read",
                TodoistTask,
                TodoistTaskSnapshot,
                observed[FIND]["inputSchema"],
                resolve("input"),
            ),
            McpOperation(
                UPDATE,
                EDIT,
                "Replace only the scoped Todoist task description with exact approved text.",
                "write",
                TodoistDescription,
                TodoistTaskSnapshot,
                observed[EDIT]["inputSchema"],
                resolve("target"),
                canonical_json,
                confirm,
            ),
            McpOperation(
                VERIFY,
                FIND,
                "Independently read the exact Todoist task and compare its saved description to expected_description.",
                "read",
                TodoistVerification,
                TodoistTaskSnapshot,
                observed[FIND]["inputSchema"],
                resolve("input"),
            ),
        ),
        account=connection,
    )


def todoist_tool_refs(connection_id: str) -> tuple[ToolRef, ToolRef, ToolRef]:
    return (
        mcp_installation_ref(connection_id, READ),
        mcp_installation_ref(connection_id, UPDATE),
        mcp_installation_ref(connection_id, VERIFY),
    )
