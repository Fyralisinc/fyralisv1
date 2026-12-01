"""Operational adapters use separately installed connections and trusted tool dispatch."""

from fyralis.connectors.operations.company import (
    OperationalHttpClient,
    jira_bindings,
    slack_bindings,
)

__all__ = [
    "McpOperation",
    "McpSessionTransport",
    "OperationalHttpClient",
    "jira_bindings",
    "jira_mutation_bindings",
    "jira_work_bindings",
    "mcp_bindings",
    "slack_bindings",
    "slack_edit_binding",
    "slack_work_bindings",
    "workspace_bindings",
]

from fyralis.connectors.operations.jira_work import jira_work_bindings
from fyralis.connectors.operations.mcp import McpOperation, McpSessionTransport, mcp_bindings
from fyralis.connectors.operations.mutations import jira_mutation_bindings, slack_edit_binding
from fyralis.connectors.operations.slack_work import slack_work_bindings
from fyralis.connectors.operations.workspace import workspace_bindings
