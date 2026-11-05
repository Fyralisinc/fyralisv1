from __future__ import annotations

from urllib.parse import urlsplit

from fyralis.connectors.mcp import McpIngestionError, McpToolCatalogV1

from .mcp_types import GRAFANA_MCP_TOOLS, GrafanaMcpInstallationAuthorityV1

GRAFANA_MCP_RELEASE = "2.2.0"
GRAFANA_MCP_SOURCE_COMMIT = "cb8e115d9d25bb73bcabccc68f935c7b94967d1f"
GRAFANA_MCP_IMAGE = (
    "docker.io/grafana/mcp-grafana:2.2.0@"
    "sha256:697336440e34878f8e0b26a69675db8d7e97b4d0daec25ec5441c85ac6c60e81"
)
GRAFANA_MCP_FULL_CATALOG_DIGEST = (
    "3bcc2076f04052dfd48ba4a3372d6820e3803206982a1293eba87b45dce6b13e"
)
GRAFANA_MCP_SELECTED_PROFILE_DIGEST = (
    "bf0fdea235ef27a0e4d5d4ba4fbde5531d689160a3f4113e586a4bd93299e35e"
)
GRAFANA_MCP_REQUIRED_FLAGS = (
    "--transport=streamable-http",
    "--enabled-tools=user,dashboard,alerting,annotations",
    "--disable-write",
    "--disable-query",
    "--usage-stats=disabled",
)


def validate_grafana_mcp_local_authority_v1(
    authority: GrafanaMcpInstallationAuthorityV1,
) -> None:
    parsed = urlsplit(authority.mcp.server_url)
    if (
        parsed.scheme != "http"
        or parsed.hostname != "127.0.0.1"
        or parsed.port is None
        or parsed.path != "/mcp"
        or parsed.query
        or parsed.fragment
        or parsed.username is not None
        or parsed.password is not None
    ):
        raise ValueError("Grafana MCP qualification requires an exact IPv4 loopback /mcp URL")
    if authority.mcp.protocol_mode != "modern":
        raise ValueError("Grafana MCP qualification requires modern discovery")
    if authority.mcp.expected_tool_profile_digest != GRAFANA_MCP_SELECTED_PROFILE_DIGEST:
        raise ValueError("Grafana MCP authority does not pin the v2.2.0 selected profile")


def validate_grafana_mcp_catalog_v1(catalog: McpToolCatalogV1) -> None:
    if (
        catalog.protocol_version != "2026-07-28"
        or catalog.server_name != "mcp-grafana"
        or catalog.server_version != GRAFANA_MCP_RELEASE
        or catalog.digest != GRAFANA_MCP_FULL_CATALOG_DIGEST
    ):
        raise McpIngestionError("Grafana MCP server did not expose the pinned catalog")
    if catalog.profile_digest(GRAFANA_MCP_TOOLS) != GRAFANA_MCP_SELECTED_PROFILE_DIGEST:
        raise McpIngestionError("Grafana MCP selected dispatch profile changed")
    selected = {tool.name: tool for tool in catalog.tools if tool.name in GRAFANA_MCP_TOOLS}
    for name in GRAFANA_MCP_TOOLS:
        annotations = selected[name].annotations or {}
        if annotations.get("readOnlyHint") is not True:
            raise McpIngestionError(f"Grafana MCP selected tool {name} is not read-only")
        if annotations.get("destructiveHint") is not False:
            raise McpIngestionError(f"Grafana MCP selected tool {name} is destructive")


__all__ = [
    "GRAFANA_MCP_FULL_CATALOG_DIGEST",
    "GRAFANA_MCP_IMAGE",
    "GRAFANA_MCP_RELEASE",
    "GRAFANA_MCP_REQUIRED_FLAGS",
    "GRAFANA_MCP_SELECTED_PROFILE_DIGEST",
    "GRAFANA_MCP_SOURCE_COMMIT",
    "validate_grafana_mcp_catalog_v1",
    "validate_grafana_mcp_local_authority_v1",
]
