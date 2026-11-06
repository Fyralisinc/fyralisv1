"""Import-only seam for integration-owned exports; no acquisition compatibility.

Remove this file and its package imports when the integration owner removes Jira
MCP exports and app onboarding. Every legacy constructor fails before any I/O.
"""

from typing import NoReturn

JIRA_MCP_REQUIRED_TOOLS: tuple[str, ...] = ()


class _RetiredJiraMcp:
    def __init__(self, *args: object, **kwargs: object) -> NoReturn:
        raise RuntimeError("Jira MCP acquisition is retired; configure native Jira acquisition")


JiraMcpIngestionRunner = _RetiredJiraMcp
JiraMcpObservationV1 = _RetiredJiraMcp
JiraMcpPrincipalV1 = _RetiredJiraMcp
JiraMcpProjectV1 = _RetiredJiraMcp
JiraMcpSiteV1 = _RetiredJiraMcp
