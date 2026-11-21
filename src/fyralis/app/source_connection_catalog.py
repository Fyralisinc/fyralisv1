"""Static operator-facing catalog for implemented native source connections."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from urllib.parse import urlsplit


class SourceSetupMode(StrEnum):
    OAUTH_OR_APP_INSTALL = "oauth_or_app_install"
    MACHINE_CREDENTIAL = "machine_credential"
    DEVICE_AUTHORIZATION = "device_authorization"
    ENTERPRISE_DELEGATION = "enterprise_delegation"


class SourceAuthorizationOwnership(StrEnum):
    FYRALIS_OWNED_APP = "fyralis_owned_app"
    CUSTOMER_OWNED_APP = "customer_owned_app"
    CUSTOMER_OWNED_CREDENTIAL = "customer_owned_credential"
    CUSTOMER_ACCOUNT_SESSION = "customer_account_session"
    EXTERNALLY_UNSUPPORTED = "externally_unsupported"


@dataclass(frozen=True, slots=True)
class SourceConnectionCatalogEntry:
    source_key: str
    display_name: str
    setup_mode: SourceSetupMode
    authorization_ownership: SourceAuthorizationOwnership
    official_documentation_url: str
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
    for entry in entries:
        parsed = urlsplit(entry.official_documentation_url)
        if parsed.scheme != "https" or not parsed.netloc or parsed.username or parsed.password:
            raise ValueError("source connection catalog provider link must be HTTPS")


SOURCE_CONNECTION_CATALOG: tuple[SourceConnectionCatalogEntry, ...] = (
    SourceConnectionCatalogEntry(
        source_key="slack",
        display_name="Slack",
        setup_mode=SourceSetupMode.OAUTH_OR_APP_INSTALL,
        authorization_ownership=SourceAuthorizationOwnership.CUSTOMER_OWNED_APP,
        official_documentation_url="https://api.slack.com/authentication/oauth-v2",
        operator_prerequisites=(
            "A Slack administrator who can approve the Fyralis app, followed by authorization "
            "from the member whose visible conversations will be discovered.",
            "This user-token flow is not an Enterprise Discovery API grant: it cannot expose "
            "private channels or direct messages the authorizing member cannot access.",
        ),
        provider_admin_required=True,
        resource_selection_required=True,
    ),
    SourceConnectionCatalogEntry(
        source_key="notion",
        display_name="Notion",
        setup_mode=SourceSetupMode.OAUTH_OR_APP_INSTALL,
        authorization_ownership=SourceAuthorizationOwnership.CUSTOMER_OWNED_APP,
        official_documentation_url="https://developers.notion.com/guides/authorization/overview",
        operator_prerequisites=(
            "A Notion workspace owner who can approve the Fyralis public integration.",
            "Notion does not grant an integration the whole workspace: select and share each "
            "approved page or data source during authorization.",
        ),
        provider_admin_required=True,
        resource_selection_required=True,
    ),
    SourceConnectionCatalogEntry(
        source_key="jira",
        display_name="Jira",
        setup_mode=SourceSetupMode.OAUTH_OR_APP_INSTALL,
        authorization_ownership=SourceAuthorizationOwnership.FYRALIS_OWNED_APP,
        official_documentation_url=(
            "https://developer.atlassian.com/cloud/jira/platform/oauth-2-3lo-apps/"
        ),
        operator_prerequisites=(
            "A Jira Cloud administrator who can authorize the single distributable "
            "Fyralis 3LO app.",
            "Customers authorize the publisher app; they must not create an individual 3LO app. "
            "The grant remains limited to projects and issues visible to that Atlassian user, "
            "including issue-security restrictions; choose the exact site and projects.",
        ),
        provider_admin_required=True,
        resource_selection_required=True,
    ),
    SourceConnectionCatalogEntry(
        source_key="github",
        display_name="GitHub",
        setup_mode=SourceSetupMode.OAUTH_OR_APP_INSTALL,
        authorization_ownership=SourceAuthorizationOwnership.CUSTOMER_OWNED_APP,
        official_documentation_url=(
            "https://docs.github.com/en/apps/using-github-apps/installing-your-own-github-app"
        ),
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
        authorization_ownership=SourceAuthorizationOwnership.CUSTOMER_OWNED_APP,
        official_documentation_url="https://support.google.com/a/answer/162106",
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
        authorization_ownership=SourceAuthorizationOwnership.CUSTOMER_OWNED_CREDENTIAL,
        official_documentation_url="https://docs.fireflies.ai/",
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
        authorization_ownership=SourceAuthorizationOwnership.CUSTOMER_OWNED_CREDENTIAL,
        official_documentation_url=(
            "https://grafana.com/docs/grafana/latest/administration/service-accounts/"
        ),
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
        authorization_ownership=SourceAuthorizationOwnership.CUSTOMER_ACCOUNT_SESSION,
        official_documentation_url="https://core.telegram.org/tdlib/getting-started",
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
        authorization_ownership=SourceAuthorizationOwnership.CUSTOMER_OWNED_APP,
        official_documentation_url=(
            "https://discord.com/developers/docs/quick-start/getting-started"
        ),
        operator_prerequisites=(
            "A Discord guild administrator who can create the guided customer-owned app and "
            "install its least-privilege bot.",
            "Guilds and channels approved for ingestion.",
        ),
        provider_admin_required=True,
        resource_selection_required=True,
    ),
    SourceConnectionCatalogEntry(
        source_key="signal",
        display_name="Signal",
        setup_mode=SourceSetupMode.DEVICE_AUTHORIZATION,
        authorization_ownership=SourceAuthorizationOwnership.EXTERNALLY_UNSUPPORTED,
        official_documentation_url=(
            "https://support.signal.org/hc/en-us/articles/360007320551-Linked-Devices"
        ),
        operator_prerequisites=(
            "No supported company-ingestion connection is available for Signal.",
            "Linked-device experiments do not establish a supported design-partner integration.",
        ),
        provider_admin_required=False,
        resource_selection_required=True,
    ),
    SourceConnectionCatalogEntry(
        source_key="hibob",
        display_name="HiBob",
        setup_mode=SourceSetupMode.MACHINE_CREDENTIAL,
        authorization_ownership=SourceAuthorizationOwnership.CUSTOMER_OWNED_CREDENTIAL,
        official_documentation_url="https://apidocs.hibob.com/docs/api-service-users",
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
        authorization_ownership=SourceAuthorizationOwnership.CUSTOMER_OWNED_CREDENTIAL,
        official_documentation_url="https://developers.ashbyhq.com/docs/authentication",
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
        authorization_ownership=SourceAuthorizationOwnership.CUSTOMER_OWNED_CREDENTIAL,
        official_documentation_url=(
            "https://docs.aws.amazon.com/IAM/latest/UserGuide/id_roles_common-scenarios_third-party.html"
        ),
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
        authorization_ownership=SourceAuthorizationOwnership.CUSTOMER_OWNED_CREDENTIAL,
        official_documentation_url="https://developers.figma.com/docs/rest-api/authentication/",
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
        setup_mode=SourceSetupMode.OAUTH_OR_APP_INSTALL,
        authorization_ownership=SourceAuthorizationOwnership.CUSTOMER_OWNED_APP,
        official_documentation_url="https://developers.miro.com/docs/getting-started-with-oauth",
        operator_prerequisites=(
            "A Miro team administrator who can install and authorize the Fyralis OAuth app.",
            "The grant exposes only boards visible to the authorizing user in that team; choose "
            "the exact boards approved for ingestion.",
        ),
        provider_admin_required=True,
        resource_selection_required=True,
    ),
)

validate_source_connection_catalog(SOURCE_CONNECTION_CATALOG)


__all__ = [
    "SOURCE_CONNECTION_CATALOG",
    "SourceAuthorizationOwnership",
    "SourceConnectionCatalogEntry",
    "SourceSetupMode",
    "validate_source_connection_catalog",
]
