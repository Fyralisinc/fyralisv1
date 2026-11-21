"""Source-specific composition for Gmail, Calendar and Drive DWD onboarding."""

from __future__ import annotations

from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Self

from pydantic import Field, field_validator, model_validator

from fyralis.app.google_workspace_key_setup import GoogleWorkspaceKeySetupV1
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceConnectionSnapshotV1,
    SourceConnectionStateV1,
)
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_onboarding_admin import SourceOnboardingBinding
from fyralis.app.source_onboarding_credential_custody import (
    InClusterKubernetesSecretPatchV1,
    KubernetesSecretPatch,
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
    GoogleDriveOnboardingTemplateV1,
)
from fyralis.foundation import Contract


class GoogleWorkspaceSourceOnboardingRuntimeConfigV1(Contract):
    """Secret-free deployment input for three independently activated Workspace services."""

    gmail: GoogleGmailSourceOnboardingRuntimeConfigV1
    calendar: GoogleCalendarInstallationConfigV1
    drive: GoogleDriveOnboardingTemplateV1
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
        drive = self.drive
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
            or self.calendar.tenant_id != authority.tenant_id
            or drive.tenant_id != authority.tenant_id
            or self.drive_impersonation_subject.casefold() not in authority.allowed_subjects
        ):
            raise ValueError("Google Workspace service installations do not match DWD authority")
        return self


class _MountedGoogleServiceActions:
    def available_actions(self, snapshot: SourceConnectionSnapshotV1) -> tuple[str, ...]:
        return ()

    def apply_action(self, *, action: str, lifecycle: SourceConnectionLifecycleV1) -> None:
        raise ValueError("use the mounted Google Workspace setup route")


@dataclass(frozen=True, slots=True)
class GoogleWorkspaceSourceOnboardingRuntimeV1:
    service_bindings: dict[str, SourceOnboardingBinding]
    mounted_app: GoogleWorkspaceSourceOnboardingHttpApp


class GoogleWorkspaceCurrentLifecyclesV1(Mapping[str, SourceConnectionLifecycleV1]):
    """Sources hub status follows each service's current source-owned binding."""

    def __init__(self, bindings: Mapping[str, SourceOnboardingBinding]) -> None:
        self._bindings = bindings

    def __getitem__(self, key: str) -> SourceConnectionLifecycleV1:
        return self._bindings[key].current_lifecycle()

    def __iter__(self) -> Iterator[str]:
        return iter(self._bindings)

    def __len__(self) -> int:
        return len(self._bindings)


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


def _current_service_binding[
    ServiceBridge: (GoogleCalendarSourceOnboardingBridgeV1, GoogleDriveSourceOnboardingBridgeV1)
](
    *,
    store: PostgresSourceConnectionStoreV1,
    connector: str,
    floor: int,
    bound: int,
    build: Callable[[SourceConnectionLifecycleV1, Callable[[], None]], ServiceBridge],
) -> tuple[SourceOnboardingBinding, Callable[[], ServiceBridge], Callable[[int], None]]:
    """The two Workspace services share only current native lifecycle/cache mechanics."""
    cached: ServiceBridge | None = None

    def current_lifecycle() -> SourceConnectionLifecycleV1:
        generation = store.latest_generation(
            connector_installation_id=connector, minimum_generation=floor
        )
        return _lifecycle(
            store=store,
            connector_installation_id=connector,
            installation_generation=generation,
            canary_item_limit=bound,
        )

    def current_bridge() -> ServiceBridge:
        nonlocal cached
        lifecycle = current_lifecycle()
        if cached is not None and cached.lifecycle.snapshot == lifecycle.snapshot:
            return cached

        def validate_current() -> None:
            latest = current_lifecycle()
            if latest.snapshot != lifecycle.snapshot or latest.snapshot.state in {
                SourceConnectionStateV1.DISCONNECTED,
                SourceConnectionStateV1.ACTION_REQUIRED,
            }:
                raise ValueError("Workspace service generation is no longer current")

        cached = build(lifecycle, validate_current)
        return cached

    def reconnect(generation: int) -> None:
        lifecycle = current_lifecycle()
        if lifecycle.snapshot.installation_generation != generation:
            raise ValueError("Workspace reconnect generation is stale")
        if lifecycle.snapshot.state is SourceConnectionStateV1.SETUP:
            raise ValueError("Workspace service already awaits verification")
        if lifecycle.snapshot.state is not SourceConnectionStateV1.DISCONNECTED:
            lifecycle.disconnect(installation_generation=generation)
        store.start_successor(
            connector_installation_id=connector, predecessor_generation=generation
        )

    return (
        SourceOnboardingBinding(
            current_lifecycle(),
            _MountedGoogleServiceActions(),
            lifecycle_provider=current_lifecycle,
        ),
        current_bridge,
        reconnect,
    )


def compose_google_workspace_source_onboarding_runtime_v1(
    config: GoogleWorkspaceSourceOnboardingRuntimeConfigV1,
    *,
    origin: str,
    store: PostgresSourceConnectionStoreV1,
    patch_secret: KubernetesSecretPatch | None = None,
) -> GoogleWorkspaceSourceOnboardingRuntimeV1:
    """Compose three service lifecycles without claiming suite-wide atomic activation."""
    shared_key: GoogleWorkspaceKeySetupV1 | None = None

    def credential_ready() -> None:
        assert shared_key is not None
        shared_key.confirm()

    gmail = compose_google_gmail_source_onboarding_runtime_v1(
        config.gmail,
        origin=origin,
        store=store,
        route_prefix="/sources/google_workspace/setup/gmail",
        credential_ready=credential_ready,
    )
    resolver = MountedKubernetesSourceCredentialResolverV1(
        targets={"google_workspace": config.gmail.target()},
        mount_roots={"google_workspace": config.gmail.secret_mount_root},
    )
    from fyralis.app.google_calendar_current_authority import (
        google_calendar_runtime_generation_v1,
        load_current_calendar_configuration_v1,
    )
    from fyralis.app.google_drive_native_current_authority import (
        google_drive_runtime_generation_v1,
        load_current_drive_approval_v1,
    )

    def calendar_bridge(
        lifecycle: SourceConnectionLifecycleV1, validate: Callable[[], None]
    ) -> GoogleCalendarSourceOnboardingBridgeV1:
        effective = google_calendar_runtime_generation_v1(
            config, lifecycle.snapshot.installation_generation
        )
        if lifecycle.snapshot.state in {
            SourceConnectionStateV1.ACTIVE,
            SourceConnectionStateV1.HEALTHY,
        } and (
            load_current_calendar_configuration_v1(
                config, store=store, tenant_id=config.gmail.gmail.tenant_id
            )
            is None
        ):
            raise ValueError("Current reviewed Calendar configuration is unavailable")
        return GoogleCalendarSourceOnboardingBridgeV1(
            lifecycle=lifecycle,
            authority=effective.gmail.authority,
            current_authority=lambda: config.gmail.authority,
            resolve_secret=resolver.resolve,
            configuration=effective.calendar,
            directory_base_url=effective.gmail.directory_base_url,
            directory_customer_id=effective.gmail.directory_customer_id,
            administrator_subject=effective.gmail.administrator_subject,
            disabled_configuration_path=effective.calendar_disabled_configuration_path,
            activation_directory=effective.calendar_activation_directory,
            directory_max_pages=effective.gmail.directory_max_pages,
            calendar_max_pages_per_subject=effective.calendar_max_pages_per_subject,
            validate_current=validate,
        )

    def drive_bridge(
        lifecycle: SourceConnectionLifecycleV1, validate: Callable[[], None]
    ) -> GoogleDriveSourceOnboardingBridgeV1:
        effective = google_drive_runtime_generation_v1(
            config, lifecycle.snapshot.installation_generation
        )
        if lifecycle.snapshot.state in {
            SourceConnectionStateV1.ACTIVE,
            SourceConnectionStateV1.HEALTHY,
        } and (
            load_current_drive_approval_v1(
                config, store=store, tenant_id=config.gmail.gmail.tenant_id
            )
            is None
        ):
            raise ValueError("Current reviewed Drive configuration is unavailable")
        return GoogleDriveSourceOnboardingBridgeV1(
            lifecycle=lifecycle,
            authority=effective.gmail.authority,
            current_authority=lambda: config.gmail.authority,
            resolve_secret=resolver.resolve,
            configuration=effective.drive,
            directory_base_url=effective.gmail.directory_base_url,
            directory_customer_id=effective.gmail.directory_customer_id,
            administrator_subject=effective.gmail.administrator_subject,
            impersonation_subject=effective.drive_impersonation_subject,
            disabled_configuration_path=effective.drive_disabled_configuration_path,
            activation_directory=effective.drive_activation_directory,
            directory_max_pages=effective.gmail.directory_max_pages,
            validate_current=validate,
        )

    calendar_binding, current_calendar, reconnect_calendar = _current_service_binding(
        store=store,
        connector=config.calendar.connector_installation_id,
        floor=config.calendar.installation_generation,
        bound=config.calendar_canary_item_limit,
        build=calendar_bridge,
    )
    drive_binding, current_drive, reconnect_drive = _current_service_binding(
        store=store,
        connector=config.drive.connector_installation_id,
        floor=config.drive.installation_generation,
        bound=config.drive_canary_item_limit,
        build=drive_bridge,
    )
    reconnectors = {"calendar": reconnect_calendar, "drive": reconnect_drive}
    bindings = {"gmail": gmail.binding, "calendar": calendar_binding, "drive": drive_binding}
    shared_key = GoogleWorkspaceKeySetupV1(
        authority=config.gmail.authority,
        administrator_subject=config.gmail.administrator_subject,
        target=config.gmail.target(),
        mount=config.gmail.secret_mount_root,
        receipt=config.gmail.disabled_configuration_path.with_name(
            "workspace-key-setup-receipt.json"
        ),
        lifecycles=lambda: {key: binding.current_lifecycle() for key, binding in bindings.items()},
        patch_secret=patch_secret or InClusterKubernetesSecretPatchV1(),
    )
    return GoogleWorkspaceSourceOnboardingRuntimeV1(
        service_bindings={
            "gmail": gmail.binding,
            "calendar": calendar_binding,
            "drive": drive_binding,
        },
        mounted_app=GoogleWorkspaceSourceOnboardingHttpApp(
            gmail_app=gmail.mounted_app,
            calendar_bridge=None,
            drive_bridge=None,
            calendar_bridge_provider=current_calendar,
            drive_bridge_provider=current_drive,
            reconnect=lambda service, generation: reconnectors[service](generation),
            origin=origin,
            credential_setup=shared_key,
        ),
    )


__all__ = [
    "GoogleWorkspaceSourceOnboardingRuntimeConfigV1",
    "GoogleWorkspaceSourceOnboardingRuntimeV1",
    "compose_google_workspace_source_onboarding_runtime_v1",
]
