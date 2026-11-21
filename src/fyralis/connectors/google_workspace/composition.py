from __future__ import annotations

from collections.abc import Callable

from fyralis.connectors.gmail.client import GmailReadOnlyClientV1
from fyralis.connectors.gmail.types import (
    GMAIL_READONLY_SCOPE,
    GmailAuthorizationModeV1,
    GmailInstallationConfigV1,
)
from fyralis.connectors.google_calendar.client import GoogleCalendarReadOnlyClientV1
from fyralis.connectors.google_calendar.types import (
    GOOGLE_CALENDAR_READONLY_SCOPES,
    GoogleCalendarAuthorizationModeV1,
    GoogleCalendarInstallationConfigV1,
)
from fyralis.connectors.google_drive.client import GoogleDriveProviderFreeClientV1
from fyralis.connectors.google_drive.types import (
    GoogleDriveInstallationAuthorityV1,
    GoogleDriveProviderFreeConfigV1,
    GoogleDriveRootCustodyReceiptV1,
)
from fyralis.connectors.google_workspace.directory import GoogleWorkspaceDirectoryClientV1
from fyralis.connectors.google_workspace.dwd import (
    GOOGLE_DIRECTORY_GROUP_READONLY_SCOPE,
    GOOGLE_DIRECTORY_USER_READONLY_SCOPE,
    GOOGLE_DRIVE_READONLY_SCOPE,
    GoogleWorkspaceDwdError,
    GoogleWorkspaceDwdTokenIssuerV1,
)
from fyralis.connectors.http import SourceHttpLimitsV1


def google_workspace_directory_dwd_client_v1(
    *,
    base_url: str,
    customer_id: str,
    administrator_subject: str,
    issuer: GoogleWorkspaceDwdTokenIssuerV1,
    max_pages: int = 1_000,
    page_size: int = 500,
    http_limits: SourceHttpLimitsV1 | None = None,
    include_groups: bool = False,
) -> GoogleWorkspaceDirectoryClientV1:
    scopes = (
        (GOOGLE_DIRECTORY_GROUP_READONLY_SCOPE, GOOGLE_DIRECTORY_USER_READONLY_SCOPE)
        if include_groups
        else (GOOGLE_DIRECTORY_USER_READONLY_SCOPE,)
    )
    return GoogleWorkspaceDirectoryClientV1(
        base_url=base_url,
        credential=issuer.credential(administrator_subject, scopes),
        credential_refresh=issuer.refreshing_credential(administrator_subject, scopes),
        customer_id=customer_id,
        expected_domain=issuer.authority.workspace_domain,
        max_pages=max_pages,
        page_size=page_size,
        http_limits=http_limits or SourceHttpLimitsV1(),
    )


def _same_tenant(tenant_id: str, issuer: GoogleWorkspaceDwdTokenIssuerV1) -> None:
    if tenant_id != issuer.authority.tenant_id:
        raise GoogleWorkspaceDwdError("source installation and DWD authority tenant differ")


def gmail_dwd_client_v1(
    configuration: GmailInstallationConfigV1,
    subject: str,
    issuer: GoogleWorkspaceDwdTokenIssuerV1,
    *,
    current_configuration: Callable[[], GmailInstallationConfigV1] | None = None,
) -> GmailReadOnlyClientV1:
    if not configuration.enabled:
        raise GoogleWorkspaceDwdError("Gmail installation is disabled")
    if configuration.authorization_mode is not GmailAuthorizationModeV1.DOMAIN_WIDE_DELEGATION:
        raise GoogleWorkspaceDwdError("Gmail installation is not configured for DWD")
    _same_tenant(configuration.tenant_id, issuer)
    if subject.casefold() not in {item.email_address for item in configuration.selected_mailboxes}:
        raise GoogleWorkspaceDwdError("Gmail DWD subject is outside selected mailboxes")
    scopes = (GMAIL_READONLY_SCOPE,)
    return GmailReadOnlyClientV1(
        configuration,
        issuer.credential(subject, scopes),
        credential_mailbox_address=subject,
        credential_refresh=issuer.refreshing_credential(subject, scopes),
        current_configuration=current_configuration,
    )


def google_calendar_dwd_client_v1(
    configuration: GoogleCalendarInstallationConfigV1,
    subject: str,
    issuer: GoogleWorkspaceDwdTokenIssuerV1,
    *,
    current_configuration: Callable[[], GoogleCalendarInstallationConfigV1] | None = None,
) -> GoogleCalendarReadOnlyClientV1:
    if not configuration.enabled:
        raise GoogleWorkspaceDwdError("Google Calendar installation is disabled")
    if (
        configuration.authorization_mode
        is not GoogleCalendarAuthorizationModeV1.DOMAIN_WIDE_DELEGATION
    ):
        raise GoogleWorkspaceDwdError("Google Calendar installation is not configured for DWD")
    _same_tenant(configuration.tenant_id, issuer)
    if subject.casefold() not in {item.email_address for item in configuration.selected_subjects}:
        raise GoogleWorkspaceDwdError("Google Calendar DWD subject is outside selected subjects")
    return GoogleCalendarReadOnlyClientV1(
        configuration,
        issuer.credential(subject, GOOGLE_CALENDAR_READONLY_SCOPES),
        credential_subject=subject,
        credential_refresh=issuer.refreshing_credential(subject, GOOGLE_CALENDAR_READONLY_SCOPES),
        current_configuration=current_configuration,
    )


def google_drive_dwd_client_v1(
    configuration: GoogleDriveProviderFreeConfigV1,
    subject: str,
    issuer: GoogleWorkspaceDwdTokenIssuerV1,
    *,
    current_authority: Callable[[], GoogleDriveInstallationAuthorityV1],
    current_custody: Callable[[str], GoogleDriveRootCustodyReceiptV1 | None] | None = None,
) -> GoogleDriveProviderFreeClientV1:
    if not configuration.authority.enabled:
        raise GoogleWorkspaceDwdError("Google Drive installation is disabled")
    _same_tenant(configuration.authority.tenant_id, issuer)
    scopes = (GOOGLE_DRIVE_READONLY_SCOPE,)
    return GoogleDriveProviderFreeClientV1(
        configuration,
        issuer.credential(subject, scopes),
        current_authority=current_authority,
        current_custody=current_custody,
        credential_refresh=issuer.refreshing_credential(subject, scopes),
    )
