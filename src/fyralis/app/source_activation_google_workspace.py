"""Bind reviewed Google Workspace DWD services to governed native workers."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Protocol, cast

from fyralis.app.google_drive_current_file_acquisition import (
    GoogleDriveCurrentFileAcquisitionService,
)
from fyralis.app.google_drive_initial_hydration import (
    GoogleDriveInitialHydrationWorker,
    PostgresGoogleDriveInitialHydrationWork,
)
from fyralis.app.google_drive_permission_authority import (
    GoogleDrivePermissionReassessmentWorkerV1,
    verify_google_drive_permission_authority_v1,
)
from fyralis.app.source_activation_supervisor import SourceAcquisitionBindingV1
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceConnectionStateV1,
)
from fyralis.app.source_native_runner import (
    GovernedNativeAcquisitionRunnerV1,
    durable_cycle_complete_probe_v1,
)
from fyralis.connectors.gmail import (
    GmailGovernedAcquisitionWorker,
    GmailInstallationConfigV1,
    GmailReadOnlyClientV1,
    PostgresGmailMailboxState,
    gmail_acquisition_installation_v1,
    gmail_mailbox_resources_v1,
)
from fyralis.connectors.google_calendar import (
    GoogleCalendarGovernedAcquisitionWorker,
    GoogleCalendarInstallationConfigV1,
    GoogleCalendarReadOnlyClientV1,
    PostgresGoogleCalendarLifecycleState,
    google_calendar_acquisition_installation_v1,
    google_calendar_live_resources_v1,
)
from fyralis.connectors.google_drive import (
    GoogleDriveGovernedAcquisitionWorker,
    GoogleDriveOnboardingTemplateV1,
    GoogleDrivePermissionPolicyV1,
    GoogleDriveProviderFreeClientV1,
    GoogleDriveProviderFreeConfigV1,
    GoogleDriveSecretReferenceV1,
    PostgresGoogleDriveDocumentState,
    PostgresGoogleDriveRootCustody,
    google_drive_acquisition_installation_v1,
    google_drive_authority_digest_v1,
    google_drive_selected_root_resources_v1,
)
from fyralis.connectors.google_workspace import GoogleWorkspaceDwdAuthorityV1
from fyralis.connectors.google_workspace.dwd import GoogleWorkspaceDwdTokenIssuerV1
from fyralis.connectors.runtime import PostgresAcquisitionState, RawBroker, RawObjectStore

LoadGmail = Callable[[], GmailInstallationConfigV1 | None]
LoadCalendar = Callable[[], GoogleCalendarInstallationConfigV1 | None]
LoadDrive = Callable[[], GoogleDriveProviderFreeConfigV1 | None]
LoadDrivePolicy = Callable[[], GoogleDrivePermissionPolicyV1 | None]
LoadLifecycle = Callable[[str, int], SourceConnectionLifecycleV1 | None]


class _Worker(Protocol):
    def process_one(self, *, now: datetime) -> object | None: ...


@dataclass
class _RoundRobinWorker:
    workers: tuple[object, ...]
    position: int = 0

    def process_one(self, *, now: datetime) -> object | None:
        if not self.workers:
            return None
        for _ in self.workers:
            worker = self.workers[self.position % len(self.workers)]
            self.position = (self.position + 1) % len(self.workers)
            result = cast(_Worker, worker).process_one(now=now)
            if result is not None:
                return result
        return None


@dataclass
class _DeferredGoogleRunner:
    """Keep native construction/mint failures inside the source's supervisor binding."""

    validate_current: Callable[[], None]
    build: Callable[[], GovernedNativeAcquisitionRunnerV1]
    runner: GovernedNativeAcquisitionRunnerV1 | None = None

    def process_once(self, *, on_initial_backfill_complete: Callable[[], None]) -> None:
        self.validate_current()
        if self.runner is None:
            # A failed build is never cached; the supervisor owns its exact retry deadline.
            candidate = self.build()
            self.validate_current()
            self.runner = candidate
        self.runner.process_once(on_initial_backfill_complete=on_initial_backfill_complete)


class GoogleWorkspaceActivationBindingProviderV1:
    """Activate independently reviewed Gmail, Calendar and Drive generations."""

    def __init__(
        self,
        *,
        state: PostgresAcquisitionState,
        connect: Callable[[], object],
        authority: GoogleWorkspaceDwdAuthorityV1,
        issuer: GoogleWorkspaceDwdTokenIssuerV1,
        load_gmail: LoadGmail,
        load_calendar: LoadCalendar,
        load_drive: LoadDrive,
        load_drive_policy: LoadDrivePolicy,
        load_lifecycle: LoadLifecycle,
        credential_reference: str,
        drive_subject: str,
        directory_base_url: str,
        directory_customer_id: str,
        directory_administrator_subject: str,
        directory_max_pages: int,
        objects: RawObjectStore,
        broker: RawBroker,
        owner_id: str,
        gmail_template: GmailInstallationConfigV1,
        calendar_template: GoogleCalendarInstallationConfigV1,
        drive_template: GoogleDriveOnboardingTemplateV1,
        drive_reassessment_interval_seconds: int = 300,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        if not credential_reference.startswith("secret://"):
            raise ValueError("Google Workspace credential reference must be opaque")
        if (
            type(directory_max_pages) is not int
            or not 1 <= directory_max_pages <= 100_000
            or type(drive_reassessment_interval_seconds) is not int
            or not 1 <= drive_reassessment_interval_seconds <= 86_400
        ):
            raise ValueError("Google Workspace reassessment bounds are invalid")
        self._state = state
        self._connect = connect
        self._authority = authority
        self._issuer = issuer
        self._load_gmail = load_gmail
        self._load_calendar = load_calendar
        self._load_drive = load_drive
        self._load_drive_policy = load_drive_policy
        self._load_lifecycle = load_lifecycle
        self._credential_reference = credential_reference
        self._drive_subject = drive_subject.casefold()
        self._directory_base_url = directory_base_url
        self._directory_customer_id = directory_customer_id
        self._directory_administrator = directory_administrator_subject.casefold()
        self._directory_max_pages = directory_max_pages
        self._objects = objects
        self._broker = broker
        self._owner_id = owner_id
        self._gmail_template = gmail_template
        self._calendar_template = calendar_template
        self._drive_template = drive_template
        self._drive_reassessment_interval = timedelta(seconds=drive_reassessment_interval_seconds)
        self._now = now
        self._runners: dict[tuple[str, int], _DeferredGoogleRunner] = {}

    def __call__(self) -> Sequence[SourceAcquisitionBindingV1]:
        bindings: list[SourceAcquisitionBindingV1] = []
        for kind, configuration in (
            ("gmail", self._load_gmail()),
            ("calendar", self._load_calendar()),
            ("drive", self._load_drive()),
        ):
            if configuration is None:
                continue
            identity = _identity(configuration)
            lifecycle = self._load_lifecycle(*identity)
            if lifecycle is None or lifecycle.snapshot.state not in {
                SourceConnectionStateV1.ACTIVE,
                SourceConnectionStateV1.HEALTHY,
            }:
                continue
            key = identity
            runner = self._runners.get(key)
            if runner is None:
                runner = self._deferred_runner(kind, configuration)
                self._runners[key] = runner
            bindings.append(SourceAcquisitionBindingV1(lifecycle, runner))
        return tuple(bindings)

    def _deferred_runner(self, kind: str, configuration: object) -> _DeferredGoogleRunner:
        def validate() -> None:
            self._assert_current_build(kind, configuration)

        def build() -> GovernedNativeAcquisitionRunnerV1:
            return self._build(kind, configuration)

        return _DeferredGoogleRunner(validate, build)

    def _assert_current_build(self, kind: str, configuration: object) -> None:
        current = {
            "gmail": self._load_gmail,
            "calendar": self._load_calendar,
            "drive": self._load_drive,
        }[kind]()
        if current != configuration:
            raise ValueError("Google Workspace configuration changed before native construction")
        lifecycle = self._load_lifecycle(*_identity(configuration))
        if lifecycle is None:
            raise ValueError("Google Workspace lifecycle disappeared before native construction")
        self._assert_reviewed(kind, configuration, lifecycle)

    def _assert_reviewed(
        self,
        kind: str,
        configuration: object,
        lifecycle: SourceConnectionLifecycleV1,
    ) -> None:
        connector_id, generation = _identity(configuration)
        snapshot = lifecycle.snapshot
        expected_authority, expected_scopes = self._review(kind, configuration)
        if (
            snapshot.connector_installation_id != connector_id
            or snapshot.installation_generation != generation
            or snapshot.secret_reference is None
            or snapshot.secret_reference.secret_id != self._credential_reference
            or snapshot.authority_reference != expected_authority
            or snapshot.selected_scope_ids != expected_scopes
            or snapshot.state
            not in {SourceConnectionStateV1.ACTIVE, SourceConnectionStateV1.HEALTHY}
        ):
            raise ValueError(
                f"Google Workspace {kind} artifact does not match reviewed lifecycle authority"
            )

    def _review(self, kind: str, configuration: object) -> tuple[str, tuple[str, ...]]:
        if kind == "gmail":
            assert isinstance(configuration, GmailInstallationConfigV1)
            if configuration.query is not None or configuration.label_ids:
                raise ValueError(
                    "filtered Gmail lifecycle is not qualified for governed activation"
                )
            if configuration.installation_generation < self._gmail_template.installation_generation:
                raise ValueError("Gmail activation generation precedes its configured floor")
            gmail_template = self._gmail_template.model_copy(
                update={"installation_generation": configuration.installation_generation}
            )
            raw = self._authority.model_dump_json() + "\n" + gmail_template.model_dump_json()
            scopes = tuple(item.email_address for item in configuration.selected_mailboxes)
        elif kind == "calendar":
            assert isinstance(configuration, GoogleCalendarInstallationConfigV1)
            if (
                configuration.installation_generation
                < self._calendar_template.installation_generation
            ):
                raise ValueError("Calendar activation generation precedes its configured floor")
            calendar_template = self._calendar_template.model_copy(
                update={"installation_generation": configuration.installation_generation}
            )
            raw = self._authority.model_dump_json() + "\n" + calendar_template.model_dump_json()
            scopes = tuple(
                sorted(
                    json.dumps(
                        (subject.email_address, calendar.calendar_id),
                        ensure_ascii=True,
                        separators=(",", ":"),
                    )
                    for subject in configuration.selected_subjects
                    for calendar in subject.selected_calendars
                )
            )
        else:
            assert isinstance(configuration, GoogleDriveProviderFreeConfigV1)
            policy = self._load_drive_policy()
            if policy is None or not policy.bindings:
                raise ValueError("Google Drive reviewed permission policy is unavailable")
            authority = configuration.authority
            if authority.installation_generation < self._drive_template.installation_generation:
                raise ValueError("Drive activation generation precedes its configured floor")
            drive_template = self._drive_template.model_copy(
                update={"installation_generation": authority.installation_generation}
            )
            expected_bindings = {
                (binding.email_address, binding.grantee_type, binding.fyralis_subject_id)
                for binding in self._drive_template.directory_bindings
            }
            actual_bindings = {
                (
                    binding.provider_email_address,
                    binding.grantee_type,
                    binding.fyralis_subject_id,
                )
                for binding in policy.bindings
            }
            subject_bindings = tuple(
                binding
                for binding in policy.bindings
                if binding.permission_id == authority.provider_principal_id
                and binding.grantee_type == "user"
                and binding.provider_email_address == self._drive_subject
            )
            if (
                policy.authority_digest != google_drive_authority_digest_v1(authority)
                or policy.tenant_id != authority.tenant_id
                or policy.source_instance_id != authority.source_instance_id
                or policy.connector_installation_id != authority.connector_installation_id
                or policy.installation_generation != authority.installation_generation
                or len(subject_bindings) != 1
                or actual_bindings != expected_bindings
            ):
                raise ValueError("Google Drive permission policy does not match activation")
            raw = (
                self._authority.model_dump_json()
                + "\n"
                + drive_template.model_dump_json()
                + "\n"
                + self._drive_subject
            )
            scopes = tuple(item.root_file_id for item in configuration.authority.selected_roots)
        return (
            f"google-dwd-{kind}:" + hashlib.sha256(raw.encode()).hexdigest(),
            scopes,
        )

    def _build(self, kind: str, configuration: object) -> GovernedNativeAcquisitionRunnerV1:
        observed_at = self._now()
        workers: tuple[object, ...]
        reassess_drive: Callable[[], None] | None = None
        if kind == "gmail":
            assert isinstance(configuration, GmailInstallationConfigV1)
            installation = gmail_acquisition_installation_v1(configuration)
            resources = gmail_mailbox_resources_v1(installation, configuration)
            self._register(installation, resources, observed_at)

            def current_gmail() -> GmailInstallationConfigV1:
                value = self._load_gmail()
                if value != configuration:
                    raise ValueError("Gmail activation generation changed during acquisition")
                return configuration

            workers = tuple(
                GmailGovernedAcquisitionWorker(
                    state=self._state,
                    mailbox_state=PostgresGmailMailboxState(self._connect),  # type: ignore[arg-type]
                    installation=installation,
                    configuration=configuration,
                    client=GmailReadOnlyClientV1(
                        configuration,
                        self._issuer.credential(
                            mailbox.email_address, configuration.granted_scopes
                        ),
                        credential_mailbox_address=mailbox.email_address,
                        credential_refresh=self._issuer.refreshing_credential(
                            mailbox.email_address, configuration.granted_scopes
                        ),
                        current_configuration=current_gmail,
                    ),
                    current_configuration=current_gmail,
                    objects=self._objects,  # type: ignore[arg-type]
                    broker=self._broker,
                    owner_id=f"{self._owner_id}:gmail:{mailbox.email_address}",
                )
                for mailbox in configuration.selected_mailboxes
            )
        elif kind == "calendar":
            assert isinstance(configuration, GoogleCalendarInstallationConfigV1)
            installation = google_calendar_acquisition_installation_v1(configuration)
            resources = google_calendar_live_resources_v1(configuration)
            self._register(installation, resources, observed_at)
            lifecycle_state = PostgresGoogleCalendarLifecycleState(self._connect)  # type: ignore[arg-type]

            def current_calendar() -> GoogleCalendarInstallationConfigV1:
                value = self._load_calendar()
                if value != configuration:
                    raise ValueError("Calendar activation generation changed during acquisition")
                return configuration

            workers = tuple(
                GoogleCalendarGovernedAcquisitionWorker(
                    state=self._state,
                    lifecycle_state=lifecycle_state,
                    installation=installation,
                    configuration=configuration,
                    client=GoogleCalendarReadOnlyClientV1(
                        configuration,
                        self._issuer.credential(
                            subject.email_address, configuration.granted_scopes
                        ),
                        credential_subject=subject.email_address,
                        credential_refresh=self._issuer.refreshing_credential(
                            subject.email_address, configuration.granted_scopes
                        ),
                        current_configuration=current_calendar,
                    ),
                    current_configuration=current_calendar,
                    objects=self._objects,  # type: ignore[arg-type]
                    broker=self._broker,
                    owner_id=f"{self._owner_id}:calendar:{subject.email_address}",
                )
                for subject in configuration.selected_subjects
            )
        else:
            assert isinstance(configuration, GoogleDriveProviderFreeConfigV1)
            authority = configuration.authority
            credential = GoogleDriveSecretReferenceV1(secret_id=self._credential_reference)
            installation = google_drive_acquisition_installation_v1(
                authority,
                authority_digest=google_drive_authority_digest_v1(authority),
                credential_reference=credential,
            )
            resources = google_drive_selected_root_resources_v1(installation, authority=authority)
            self._register(installation, resources, observed_at)
            roots = PostgresGoogleDriveRootCustody(self._connect)  # type: ignore[arg-type]
            documents = PostgresGoogleDriveDocumentState(self._connect)  # type: ignore[arg-type]
            hydration_work = PostgresGoogleDriveInitialHydrationWork(self._connect)

            def current_authority():  # type: ignore[no-untyped-def]
                value = self._load_drive()
                if value != configuration:
                    raise ValueError("Drive activation generation changed during acquisition")
                return authority

            client = GoogleDriveProviderFreeClientV1(
                configuration,
                self._issuer.credential(
                    self._drive_subject,
                    ("https://www.googleapis.com/auth/drive.readonly",),
                ),
                current_authority=current_authority,
                current_custody=lambda root_id: roots.current(authority, root_id),
                credential_refresh=self._issuer.refreshing_credential(
                    self._drive_subject,
                    ("https://www.googleapis.com/auth/drive.readonly",),
                ),
            )
            governed = GoogleDriveGovernedAcquisitionWorker(
                state=self._state,
                custody_state=roots,
                installation=installation,
                authority=authority,
                client=client,
                objects=self._objects,  # type: ignore[arg-type]
                broker=self._broker,
                owner_id=f"{self._owner_id}:drive",
            )
            policy = self._load_drive_policy()
            assert policy is not None

            def reassess_drive() -> None:
                if self._load_drive() != configuration or self._load_drive_policy() != policy:
                    raise ValueError("Drive reviewed authority changed during reassessment")
                verified = verify_google_drive_permission_authority_v1(
                    issuer=self._issuer,
                    template=self._drive_template.model_copy(
                        update={"installation_generation": authority.installation_generation}
                    ),
                    directory_base_url=self._directory_base_url,
                    directory_customer_id=self._directory_customer_id,
                    administrator_subject=self._directory_administrator,
                    impersonation_subject=self._drive_subject,
                    directory_max_pages=self._directory_max_pages,
                )
                if (
                    verified.provider_principal_id != authority.provider_principal_id
                    or tuple(sorted(verified.bindings, key=lambda item: item.permission_id))
                    != policy.bindings
                ):
                    raise ValueError("Drive provider permission authority changed")

            hydration = GoogleDriveInitialHydrationWorker(
                authority=authority,
                permission_policy=policy,
                roots=roots,
                work=hydration_work,
                acquisition=GoogleDriveCurrentFileAcquisitionService(
                    client=client,
                    roots=roots,
                    documents=documents,
                    objects=self._objects,  # type: ignore[arg-type]
                    broker=self._broker,
                ),
                objects=self._objects,  # type: ignore[arg-type]
                owner_id=f"{self._owner_id}:drive:hydrate",
            )
            workers = (governed, hydration)
        probes = tuple(
            durable_cycle_complete_probe_v1(self._state, installation, resource)
            for resource in resources
        )
        if kind == "drive":
            authority = configuration.authority  # type: ignore[union-attr]
            root_state = PostgresGoogleDriveRootCustody(self._connect)  # type: ignore[arg-type]

            def root_probe(root_id: str) -> Callable[[], bool]:
                return lambda: root_state.current(authority, root_id) is not None

            probes = tuple(root_probe(root.root_file_id) for root in authority.selected_roots)
            probes = (*probes, hydration.initial_sync_complete)
        worker: object = _RoundRobinWorker(workers)
        if reassess_drive is not None:
            worker = GoogleDrivePermissionReassessmentWorkerV1(
                worker=cast(_Worker, worker),
                verify_current=reassess_drive,
                interval=self._drive_reassessment_interval,
            )
        return GovernedNativeAcquisitionRunnerV1(cast(_Worker, worker), probes, now=self._now)

    def _register(self, installation, resources, now: datetime) -> None:  # type: ignore[no-untyped-def]
        self._state.register_installation(installation, now=now)
        for resource in resources:
            if (
                self._state.registered_resource(
                    installation, resource_id=resource.resource_id, lane=resource.lane
                )
                is None
            ):
                self._state.register_resource(resource, now=now)


def _identity(configuration: object) -> tuple[str, int]:
    if isinstance(configuration, GoogleDriveProviderFreeConfigV1):
        return (
            configuration.authority.connector_installation_id,
            configuration.authority.installation_generation,
        )
    assert isinstance(
        configuration,
        (GmailInstallationConfigV1, GoogleCalendarInstallationConfigV1),
    )
    return configuration.connector_installation_id, configuration.installation_generation


__all__ = ["GoogleWorkspaceActivationBindingProviderV1"]
