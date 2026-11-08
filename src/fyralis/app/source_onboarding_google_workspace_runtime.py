"""Source-specific composition for Gmail, Calendar and Drive DWD onboarding."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Self

from pydantic import Field, field_validator, model_validator

from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceConnectionSnapshotV1,
)
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_onboarding_admin import SourceOnboardingBinding
from fyralis.app.source_onboarding_credential_custody import (
    MountedKubernetesSourceCredentialResolverV1,
)
from fyralis.app.source_onboarding_google_calendar import (
    GoogleCalendarSourceOnboardingBridgeV1,
)
from fyralis.app.source_onboarding_google_drive import GoogleDriveSourceOnboardingBridgeV1
from fyralis.app.source_onboarding_google_gmail_runtime import (
    GoogleGmailSourceOnboardingRuntimeConfigV1,
    compose_google_gmail_source_onboarding_runtime_v1,
)
from fyralis.app.source_onboarding_google_workspace_http import (
    GoogleWorkspaceSourceOnboardingHttpApp,
)
from fyralis.connectors import (
    GoogleCalendarAuthorizationModeV1,
    GoogleCalendarInstallationConfigV1,
    GoogleDriveProviderFreeConfigV1,
)
from fyralis.foundation import Contract, PrincipalId


class GoogleWorkspaceSourceOnboardingRuntimeConfigV1(Contract):
    """Secret-free deployment input for three independently activated Workspace services."""

    gmail: GoogleGmailSourceOnboardingRuntimeConfigV1
    calendar: GoogleCalendarInstallationConfigV1
    drive: GoogleDriveProviderFreeConfigV1
    drive_impersonation_subject: str
    calendar_canary_item_limit: int = Field(ge=1, le=100)
    drive_canary_item_limit: int = Field(ge=1, le=100)
    calendar_disabled_configuration_path: Path
    calendar_activation_directory: Path
    drive_disabled_configuration_path: Path
    drive_activation_directory: Path
    calendar_max_pages_per_subject: int = Field(default=10, ge=1, le=1_000)

    @field_validator(
        "calendar_disabled_configuration_path",
        "calendar_activation_directory",
        "drive_disabled_configuration_path",
        "drive_activation_directory",
    )
    @classmethod
    def absolute_path(cls, value: Path) -> Path:
        if not value.is_absolute():
            raise ValueError("Google Workspace onboarding paths must be absolute")
        return value

    @model_validator(mode="after")
    def services_share_authority_but_not_installations(self) -> Self:
        authority = self.gmail.authority
        drive = self.drive.authority
        installation_ids = {
            self.gmail.gmail.connector_installation_id,
            self.calendar.connector_installation_id,
            drive.connector_installation_id,
        }
        if (
            len(installation_ids) != 3
            or self.calendar.enabled
            or self.calendar.authorization_mode
            is not GoogleCalendarAuthorizationModeV1.DOMAIN_WIDE_DELEGATION
            or drive.enabled
            or self.calendar.tenant_id != authority.tenant_id
            or drive.tenant_id != authority.tenant_id
            or self.drive_impersonation_subject.casefold() not in authority.allowed_subjects
            or sum(
                mailbox.email_address == self.drive_impersonation_subject.casefold()
                for mailbox in self.gmail.gmail.selected_mailboxes
            )
            != 1
        ):
            raise ValueError("Google Workspace service installations do not match DWD authority")
        return self

    def drive_owner_principal_id(self) -> PrincipalId:
        return next(
            mailbox.owner_principal_id
            for mailbox in self.gmail.gmail.selected_mailboxes
            if mailbox.email_address == self.drive_impersonation_subject.casefold()
        )


class _MountedGoogleServiceActions:
    def available_actions(self, snapshot: SourceConnectionSnapshotV1) -> tuple[str, ...]:
        return ()

    def apply_action(self, *, action: str, lifecycle: SourceConnectionLifecycleV1) -> None:
        raise ValueError("use the mounted Google Workspace setup route")


@dataclass(frozen=True, slots=True)
class GoogleWorkspaceSourceOnboardingRuntimeV1:
    service_bindings: dict[str, SourceOnboardingBinding]
    mounted_app: GoogleWorkspaceSourceOnboardingHttpApp


def _lifecycle(
    *,
    store: PostgresSourceConnectionStoreV1,
    connector_installation_id: str,
    installation_generation: int,
    canary_item_limit: int,
) -> SourceConnectionLifecycleV1:
    lifecycle = store.load(
        connector_installation_id=connector_installation_id,
        installation_generation=installation_generation,
    )
    if lifecycle is None:
        return SourceConnectionLifecycleV1(
            connector_installation_id=connector_installation_id,
            installation_generation=installation_generation,
            canary_item_limit=canary_item_limit,
            commit_transition=store.commit_transition,
        )
    if lifecycle.snapshot.canary_item_limit != canary_item_limit:
        raise ValueError("Google Workspace canary bound changed for the saved generation")
    return lifecycle


def compose_google_workspace_source_onboarding_runtime_v1(
    config: GoogleWorkspaceSourceOnboardingRuntimeConfigV1,
    *,
    origin: str,
    store: PostgresSourceConnectionStoreV1,
) -> GoogleWorkspaceSourceOnboardingRuntimeV1:
    """Compose three service lifecycles without claiming suite-wide atomic activation."""
    gmail = compose_google_gmail_source_onboarding_runtime_v1(
        config.gmail,
        origin=origin,
        store=store,
        route_prefix="/sources/google_workspace/setup/gmail",
    )
    resolver = MountedKubernetesSourceCredentialResolverV1(
        targets={"google_workspace": config.gmail.target()},
        mount_roots={"google_workspace": config.gmail.secret_mount_root},
    )
    calendar_lifecycle = _lifecycle(
        store=store,
        connector_installation_id=config.calendar.connector_installation_id,
        installation_generation=config.calendar.installation_generation,
        canary_item_limit=config.calendar_canary_item_limit,
    )
    drive_lifecycle = _lifecycle(
        store=store,
        connector_installation_id=config.drive.authority.connector_installation_id,
        installation_generation=config.drive.authority.installation_generation,
        canary_item_limit=config.drive_canary_item_limit,
    )
    calendar = GoogleCalendarSourceOnboardingBridgeV1(
        lifecycle=calendar_lifecycle,
        authority=config.gmail.authority,
        current_authority=lambda: config.gmail.authority,
        resolve_secret=resolver.resolve,
        configuration=config.calendar,
        directory_base_url=config.gmail.directory_base_url,
        directory_customer_id=config.gmail.directory_customer_id,
        administrator_subject=config.gmail.administrator_subject,
        disabled_configuration_path=config.calendar_disabled_configuration_path,
        activation_directory=config.calendar_activation_directory,
        directory_max_pages=config.gmail.directory_max_pages,
        calendar_max_pages_per_subject=config.calendar_max_pages_per_subject,
    )
    drive = GoogleDriveSourceOnboardingBridgeV1(
        lifecycle=drive_lifecycle,
        authority=config.gmail.authority,
        current_authority=lambda: config.gmail.authority,
        resolve_secret=resolver.resolve,
        configuration=config.drive,
        directory_base_url=config.gmail.directory_base_url,
        directory_customer_id=config.gmail.directory_customer_id,
        administrator_subject=config.gmail.administrator_subject,
        impersonation_subject=config.drive_impersonation_subject,
        owner_principal_id=config.drive_owner_principal_id(),
        disabled_configuration_path=config.drive_disabled_configuration_path,
        activation_directory=config.drive_activation_directory,
        directory_max_pages=config.gmail.directory_max_pages,
    )
    actions = _MountedGoogleServiceActions()
    return GoogleWorkspaceSourceOnboardingRuntimeV1(
        service_bindings={
            "gmail": gmail.binding,
            "calendar": SourceOnboardingBinding(calendar_lifecycle, actions),
            "drive": SourceOnboardingBinding(drive_lifecycle, actions),
        },
        mounted_app=GoogleWorkspaceSourceOnboardingHttpApp(
            gmail_app=gmail.mounted_app,
            calendar_bridge=calendar,
            drive_bridge=drive,
            origin=origin,
        ),
    )


__all__ = [
    "GoogleWorkspaceSourceOnboardingRuntimeConfigV1",
    "GoogleWorkspaceSourceOnboardingRuntimeV1",
    "compose_google_workspace_source_onboarding_runtime_v1",
]
