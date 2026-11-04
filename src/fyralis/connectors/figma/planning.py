from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import JsonValue

from fyralis.connectors.mcp import McpToolCallPlanV1, mcp_capture_id_v1

from .types import FigmaMcpError, FigmaMcpInstallationAuthorityV1, FigmaReadTool

FigmaScope = Literal["file_root", "page", "subtree", "file_context"]


def figma_file_root_call_plans_v1(
    authority: FigmaMcpInstallationAuthorityV1, *, observed_at: datetime
) -> tuple[McpToolCallPlanV1, ...]:
    """Plan only roots knowable without a caller-selected node."""
    _validate_start(authority, observed_at)
    plans: list[McpToolCallPlanV1] = []
    for known_file in authority.known_files:
        if known_file.surface == "figjam":
            plans.append(
                figma_call_plan_v1(
                    authority,
                    file_key=known_file.file_key,
                    node_id=None,
                    tool_name="get_figjam",
                    scope="file_root",
                    observed_at=observed_at,
                )
            )
            continue
        design_roots: tuple[tuple[FigmaReadTool, FigmaScope], ...] = (
            ("get_metadata", "file_root"),
        )
        plans.extend(
            figma_call_plan_v1(
                authority,
                file_key=known_file.file_key,
                node_id=None,
                tool_name=tool_name,
                scope=scope,
                observed_at=observed_at,
            )
            for tool_name, scope in design_roots
        )
    if len(plans) > authority.maximum_calls:
        raise FigmaMcpError("Figma root plan exceeded the approved call ceiling")
    return tuple(plans)


def figma_call_plan_v1(
    authority: FigmaMcpInstallationAuthorityV1,
    *,
    file_key: str,
    node_id: str | None,
    tool_name: FigmaReadTool,
    scope: FigmaScope,
    observed_at: datetime,
) -> McpToolCallPlanV1:
    known_file = authority.known_file(file_key)
    _validate_start(authority, observed_at)
    if tool_name not in authority.mcp.allowed_tool_names:
        raise FigmaMcpError("Figma write or unknown tool is forbidden")
    if known_file.surface == "figjam" and tool_name != "get_figjam":
        raise FigmaMcpError("Figma Design tool cannot read a FigJam file")
    if known_file.surface == "design" and tool_name == "get_figjam":
        raise FigmaMcpError("FigJam tool cannot read a Figma Design file")
    arguments = figma_tool_arguments_v1(
        authority, file_key=file_key, node_id=node_id, tool_name=tool_name
    )
    node_part = "root" if node_id is None else node_id
    resource_kind = "figma_mcp_known_file_snapshot"
    resource_id = f"file/{file_key}/node/{node_part}/tool/{tool_name}"
    return McpToolCallPlanV1(
        capture_id=mcp_capture_id_v1(
            authority.mcp,
            resource_kind=resource_kind,
            resource_id=resource_id,
            tool_name=tool_name,
            arguments=arguments,
            observed_at=observed_at,
        ),
        resource_kind=resource_kind,
        resource_id=resource_id,
        raw_stream_name="fyralis.v1.raw.figma",
        tool_name=tool_name,
        arguments=arguments,
        observed_at=observed_at,
    )


def figma_tool_arguments_v1(
    authority: FigmaMcpInstallationAuthorityV1,
    *,
    file_key: str,
    node_id: str | None,
    tool_name: FigmaReadTool,
) -> dict[str, JsonValue]:
    authority.known_file(file_key)
    arguments: dict[str, JsonValue] = {"fileKey": file_key}
    if node_id is not None:
        arguments["nodeId"] = node_id
    if tool_name in {
        "get_code_connect_map",
        "get_design_context",
        "get_figjam",
        "get_metadata",
        "get_motion_context",
        "get_variable_defs",
    }:
        arguments["clientFrameworks"] = list(authority.client_frameworks)
        arguments["clientLanguages"] = list(authority.client_languages)
    if tool_name == "get_motion_context":
        arguments["recursive"] = True
    return arguments


def _validate_start(authority: FigmaMcpInstallationAuthorityV1, observed_at: datetime) -> None:
    if not authority.enabled:
        raise FigmaMcpError("Figma MCP installation is disabled")
    if observed_at.tzinfo is None or observed_at.utcoffset() is None:
        raise FigmaMcpError("Figma observation time must be timezone-aware")
