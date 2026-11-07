"""Static operator-facing catalog for implemented native source connections."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class SourceSetupMode(StrEnum):
    OAUTH_OR_APP_INSTALL = "oauth_or_app_install"
    MACHINE_CREDENTIAL = "machine_credential"
    DEVICE_AUTHORIZATION = "device_authorization"
    ENTERPRISE_DELEGATION = "enterprise_delegation"


@dataclass(frozen=True, slots=True)
class SourceConnectionCatalogEntry:
    source_key: str
    display_name: str
    setup_mode: SourceSetupMode
    operator_prerequisites: tuple[str, ...]
    provider_admin_required: bool
    resource_selection_required: bool


def validate_source_connection_catalog(
    entries: tuple[SourceConnectionCatalogEntry, ...],
) -> None:
    source_keys = [entry.source_key for entry in entries]
    if len(source_keys) != len(set(source_keys)):
        raise ValueError("source connection catalog contains duplicate source keys")

    display_names = [entry.display_name for entry in entries]
    if len(display_names) != len(set(display_names)):
        raise ValueError("source connection catalog contains duplicate display names")


SOURCE_CONNECTION_CATALOG: tuple[SourceConnectionCatalogEntry, ...] = (
    SourceConnectionCatalogEntry(
        source_key="slack",
        display_name="Slack",
        setup_mode=SourceSetupMode.OAUTH_OR_APP_INSTALL,
        operator_prerequisites=(
            "A Slack member allowed to install apps; workspace policy may require admin approval.",
            "Channels and conversations approved for ingestion.",
        ),
        provider_admin_required=True,
        resource_selection_required=True,
    ),
    SourceConnectionCatalogEntry(
        source_key="notion",
        display_name="Notion",
        setup_mode=SourceSetupMode.OAUTH_OR_APP_INSTALL,
        operator_prerequisites=(
            "A Notion member allowed to connect integrations; "
            "workspace policy may require an owner.",
            "Pages and data sources shared with the integration.",
        ),
        provider_admin_required=True,
        resource_selection_required=True,
    ),
    SourceConnectionCatalogEntry(
        source_key="jira",
        display_name="Jira",
        setup_mode=SourceSetupMode.MACHINE_CREDENTIAL,
        operator_prerequisites=(
            "A Jira Cloud account email and API token with read access.",
            "Projects approved for ingestion.",
        ),
        provider_admin_required=False,
        resource_selection_required=True,
    ),
    SourceConnectionCatalogEntry(
        source_key="github",
        display_name="GitHub",
        setup_mode=SourceSetupMode.OAUTH_OR_APP_INSTALL,
        operator_prerequisites=(
            "A GitHub organization owner who can install the Fyralis GitHub App.",
            "Repositories and read-only permissions approved for the installation.",
        ),
        provider_admin_required=True,
        resource_selection_required=True,
    ),
    SourceConnectionCatalogEntry(
        source_key="google_workspace",
        display_name="Google Workspace",
        setup_mode=SourceSetupMode.ENTERPRISE_DELEGATION,
        operator_prerequisites=(
            "A Workspace super administrator who can grant domain-wide delegation.",
            "A service account, approved read-only Gmail, Calendar and Drive scopes, and "
            "explicit impersonated subjects.",
        ),
        provider_admin_required=True,
        resource_selection_required=True,
    ),
    SourceConnectionCatalogEntry(
        source_key="fireflies",
        display_name="Fireflies",
        setup_mode=SourceSetupMode.MACHINE_CREDENTIAL,
        operator_prerequisites=(
            "A Fireflies API credential for an account with transcript access.",
            "An approved meeting window and participant scope.",
        ),
        provider_admin_required=False,
        resource_selection_required=True,
    ),
    SourceConnectionCatalogEntry(
        source_key="grafana",
        display_name="Grafana",
        setup_mode=SourceSetupMode.MACHINE_CREDENTIAL,
        operator_prerequisites=(
            "A Grafana organization administrator who can issue a read-only service account token.",
            "Dashboard, alert-rule, and annotation scopes approved for ingestion.",
        ),
        provider_admin_required=True,
        resource_selection_required=True,
    ),
    SourceConnectionCatalogEntry(
        source_key="telegram",
        display_name="Telegram",
        setup_mode=SourceSetupMode.DEVICE_AUTHORIZATION,
        operator_prerequisites=(
            "A human Telegram account available for QR or phone verification.",
            "Chats selected with the required audience and direct-message consent.",
        ),
        provider_admin_required=False,
        resource_selection_required=True,
    ),
    SourceConnectionCatalogEntry(
        source_key="discord",
        display_name="Discord",
        setup_mode=SourceSetupMode.OAUTH_OR_APP_INSTALL,
        operator_prerequisites=(
            "A Discord bot token and a guild operator allowed to install the bot.",
            "Guilds and channels approved for ingestion.",
        ),
        provider_admin_required=True,
        resource_selection_required=True,
    ),
    SourceConnectionCatalogEntry(
        source_key="signal",
        display_name="Signal",
        setup_mode=SourceSetupMode.DEVICE_AUTHORIZATION,
        operator_prerequisites=(
            "A Signal account that can approve a dedicated signal-cli linked device.",
            "Conversations approved for the bounded unofficial-client deployment.",
        ),
        provider_admin_required=False,
        resource_selection_required=True,
    ),
    SourceConnectionCatalogEntry(
        source_key="hibob",
        display_name="HiBob",
        setup_mode=SourceSetupMode.MACHINE_CREDENTIAL,
        operator_prerequisites=(
            "A HiBob administrator who can create a read-only service user.",
            "Employee profile fields and people scope approved for ingestion.",
        ),
        provider_admin_required=True,
        resource_selection_required=True,
    ),
    SourceConnectionCatalogEntry(
        source_key="ashby",
        display_name="Ashby",
        setup_mode=SourceSetupMode.MACHINE_CREDENTIAL,
        operator_prerequisites=(
            "An Ashby administrator who can issue a jobs-read API key.",
            "The jobs surface and access compartments approved for ingestion.",
        ),
        provider_admin_required=True,
        resource_selection_required=True,
    ),
    SourceConnectionCatalogEntry(
        source_key="aws",
        display_name="AWS",
        setup_mode=SourceSetupMode.MACHINE_CREDENTIAL,
        operator_prerequisites=(
            "An AWS administrator who can configure least-privilege STS role access.",
            "Accounts, regions, resource types, and tag filters approved for ingestion.",
        ),
        provider_admin_required=True,
        resource_selection_required=True,
    ),
    SourceConnectionCatalogEntry(
        source_key="figma",
        display_name="Figma",
        setup_mode=SourceSetupMode.MACHINE_CREDENTIAL,
        operator_prerequisites=(
            "A read-only Figma plan access token; personal tokens are qualification-only.",
            "Files or projects approved as configured roots.",
        ),
        provider_admin_required=False,
        resource_selection_required=True,
    ),
    SourceConnectionCatalogEntry(
        source_key="miro",
        display_name="Miro",
        setup_mode=SourceSetupMode.MACHINE_CREDENTIAL,
        operator_prerequisites=(
            "A Miro access token with boards:read for the selected team.",
            "Boards approved for ingestion.",
        ),
        provider_admin_required=True,
        resource_selection_required=True,
    ),
)

validate_source_connection_catalog(SOURCE_CONNECTION_CATALOG)


__all__ = [
    "SOURCE_CONNECTION_CATALOG",
    "SourceConnectionCatalogEntry",
    "SourceSetupMode",
    "validate_source_connection_catalog",
]
