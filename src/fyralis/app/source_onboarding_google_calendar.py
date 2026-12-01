"""Source-owned Google Calendar DWD setup with per-subject calendar scope."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from pathlib import Path

from pydantic import SecretStr

from fyralis.app.source_connection_catalog import SourceSetupMode
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionGenerationError,
    SourceConnectionLifecycleV1,
    SourceConnectionStateV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_onboarding import TrialOnboardingError, write_private_contract
from fyralis.app.source_onboarding_credential_bridge import SourceOnboardingCredentialBridgeV1
from fyralis.connectors import (
    GOOGLE_CALENDAR_READONLY_SCOPES,
    GOOGLE_DIRECTORY_USER_READONLY_SCOPE,
    GoogleCalendarAuthorizationModeV1,
    GoogleCalendarInstallationConfigV1,
    GoogleCalendarReadOnlyClientV1,
    GoogleCalendarSelectedCalendarV1,
    GoogleWorkspaceDwdAuthorityV1,
    GoogleWorkspaceDwdTokenIssuerV1,
    google_workspace_directory_dwd_client_v1,
)


def _scope_id(subject: str, calendar_id: str) -> str:
    return json.dumps((subject, calendar_id), ensure_ascii=True, separators=(",", ":"))


def _scope_parts(value: str) -> tuple[str, str]:
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError as error:
        raise TrialOnboardingError("Google Calendar selected scope is malformed") from error
    if (
        type(parsed) is not list
        or len(parsed) != 2
        or any(type(item) is not str or not item for item in parsed)
    ):
        raise TrialOnboardingError("Google Calendar selected scope is malformed")
    return parsed[0], parsed[1]


class GoogleCalendarSourceOnboardingBridgeV1:
    """One independently activated Calendar installation under a Workspace DWD authority."""

    def __init__(
        self,
        *,
        lifecycle: SourceConnectionLifecycleV1,
        authority: GoogleWorkspaceDwdAuthorityV1,
        current_authority: Callable[[], GoogleWorkspaceDwdAuthorityV1],
        resolve_secret: Callable[[SourceSecretReferenceV1], SecretStr],
        configuration: GoogleCalendarInstallationConfigV1,
        directory_base_url: str,
        directory_customer_id: str,
        administrator_subject: str,
        disabled_configuration_path: Path,
        activation_directory: Path,
        directory_max_pages: int = 10,
        calendar_max_pages_per_subject: int = 10,
        validate_current: Callable[[], None] = lambda: None,
    ) -> None:
        snapshot = lifecycle.snapshot
        if (
            not authority.enabled
            or configuration.enabled
            or configuration.authorization_mode
            is not GoogleCalendarAuthorizationModeV1.DOMAIN_WIDE_DELEGATION
            or configuration.tenant_id != authority.tenant_id
            or configuration.connector_installation_id != snapshot.connector_installation_id
            or configuration.installation_generation != snapshot.installation_generation
            or administrator_subject.casefold() not in authority.allowed_subjects
            or not {GOOGLE_DIRECTORY_USER_READONLY_SCOPE, *GOOGLE_CALENDAR_READONLY_SCOPES}
            <= set(authority.granted_scopes)
        ):
            raise TrialOnboardingError(
                "Google Calendar setup authority does not match configuration"
            )
        if not disabled_configuration_path.is_absolute() or not activation_directory.is_absolute():
            raise ValueError("Google Calendar setup paths must be absolute")
        if calendar_max_pages_per_subject < 1:
            raise ValueError("Google Calendar discovery page bound is invalid")
        self.lifecycle = lifecycle
        self._validate_current = validate_current
        self._authority = authority
        self._current_authority = current_authority
        self._configuration = configuration
        self._reference = SourceSecretReferenceV1(secret_id=authority.key_reference.secret_id)
        self._issuer = GoogleWorkspaceDwdTokenIssuerV1(
            authority,
            key_loader=lambda reference: resolve_secret(
                SourceSecretReferenceV1(secret_id=reference.secret_id)
            ),
            current_authority=current_authority,
        )
        self._directory_base_url = directory_base_url
        self._customer_id = directory_customer_id
        self._administrator = administrator_subject.casefold()
        self._directory_max_pages = directory_max_pages
        self._calendar_max_pages = calendar_max_pages_per_subject
        self._disabled_path = disabled_configuration_path
        self._enabled_path = activation_directory / "google-calendar-installation.json"
        self._available: tuple[str, ...] = ()
        self._labels: dict[str, str] = {}
        self._bridge = SourceOnboardingCredentialBridgeV1(
            lifecycle=lifecycle,
            setup_mode=SourceSetupMode.ENTERPRISE_DELEGATION,
            verify_authority=self._verify,
            discover_scope=self._discover,
            select_scope=self._select,
            run_bounded_canary=self._canary,
        )
        if snapshot.selected_scope_ids and snapshot.state not in {
            SourceConnectionStateV1.ACTION_REQUIRED,
            SourceConnectionStateV1.DISCONNECTED,
        }:
            self._assert_current()
            allowed = {
                _scope_id(subject.email_address, calendar.calendar_id)
                for subject in configuration.selected_subjects
                for calendar in subject.selected_calendars
            }
            if not set(snapshot.selected_scope_ids) <= allowed:
                raise TrialOnboardingError(
                    "Calendar reviewed scope differs from deployment mapping"
                )
            self._available = snapshot.selected_scope_ids
            self._labels = {value: " — ".join(_scope_parts(value)) for value in self._available}
            self._bridge.restore_discovered_scope(self._available)
            self._read_exact(self._disabled_path, enabled=False)
            if snapshot.state in {SourceConnectionStateV1.ACTIVE, SourceConnectionStateV1.HEALTHY}:
                self._read_exact(self._enabled_path, enabled=True)

    @property
    def available_scopes(self) -> tuple[tuple[str, str], ...]:
        return tuple((value, self._labels[value]) for value in self._available)

    def connect(self, *, installation_generation: int) -> tuple[str, ...]:
        self._check_generation(installation_generation)
        if self.lifecycle.snapshot.state is SourceConnectionStateV1.SETUP:
            self._bridge.accept_secret_reference(
                installation_generation=installation_generation, secret_reference=self._reference
            )
        if self.lifecycle.snapshot.state is SourceConnectionStateV1.AUTHORITY_VERIFIED:
            self._verify(self._reference)
        else:
            self._bridge.verify_authority(installation_generation=installation_generation)
        return self._bridge.discover(installation_generation=installation_generation)

    def select_calendars(
        self, *, installation_generation: int, scope_ids: tuple[str, ...]
    ) -> tuple[str, ...]:
        self._check_generation(installation_generation)
        return self._bridge.select(
            installation_generation=installation_generation, scope_ids=scope_ids
        )

    def run_canary(self, *, installation_generation: int) -> int:
        self._check_generation(installation_generation)
        return self._bridge.run_canary(installation_generation=installation_generation)

    def mark_ready(self, *, installation_generation: int) -> None:
        self._check_generation(installation_generation)
        self._assert_current()
        self._read_exact(self._disabled_path, enabled=False)
        self.lifecycle.record_ready(installation_generation=installation_generation)

    def activate(self, *, installation_generation: int) -> None:
        self._check_generation(installation_generation)
        if self.lifecycle.snapshot.state is not SourceConnectionStateV1.READY:
            raise TrialOnboardingError("Google Calendar canary must be reviewed before activation")
        self._verify(self._reference)
        self._validate_selected()
        configuration = self._read_exact(self._disabled_path, enabled=False)
        self._assert_current()
        write_private_contract(
            self._enabled_path, configuration.model_copy(update={"enabled": True})
        )
        self.lifecycle.activate(installation_generation=installation_generation)

    def _check_generation(self, generation: int) -> None:
        self._validate_current()
        if generation != self.lifecycle.snapshot.installation_generation:
            raise SourceConnectionGenerationError("Google Calendar installation generation differs")

    def _authority_reference(self) -> str:
        raw = self._authority.model_dump_json() + "\n" + self._configuration.model_dump_json()
        return "google-dwd-calendar:" + hashlib.sha256(raw.encode()).hexdigest()

    def _assert_current(self) -> None:
        self._validate_current()
        snapshot = self.lifecycle.snapshot
        if (
            self._current_authority() != self._authority
            or snapshot.secret_reference != self._reference
            or (
                snapshot.authority_reference is not None
                and snapshot.authority_reference != self._authority_reference()
            )
        ):
            raise TrialOnboardingError("Google Calendar DWD setup authority changed")

    def _client(
        self,
        subject: str,
        *,
        configuration: GoogleCalendarInstallationConfigV1 | None = None,
    ) -> GoogleCalendarReadOnlyClientV1:
        # The native client correctly refuses persisted disabled installations. Onboarding uses
        # an in-memory enabled view only for this bounded read; no enabled artifact is written.
        selected_configuration = (configuration or self._configuration).model_copy(
            update={"enabled": True}
        )
        return GoogleCalendarReadOnlyClientV1(
            selected_configuration,
            self._issuer.credential(subject, GOOGLE_CALENDAR_READONLY_SCOPES),
            credential_subject=subject,
            credential_refresh=self._issuer.refreshing_credential(
                subject, GOOGLE_CALENDAR_READONLY_SCOPES
            ),
            current_configuration=lambda: selected_configuration,
        )

    def _verify(self, reference: SourceSecretReferenceV1) -> str:
        self._assert_current()
        if reference != self._reference:
            raise TrialOnboardingError("Google Calendar DWD key reference differs")
        try:
            inventory = google_workspace_directory_dwd_client_v1(
                base_url=self._directory_base_url,
                customer_id=self._customer_id,
                administrator_subject=self._administrator,
                issuer=self._issuer,
                max_pages=self._directory_max_pages,
            ).discover_users()
            active = {
                user.primary_email
                for user in inventory.users
                if not user.suspended and not user.archived
            }
            if self._administrator not in active:
                raise TrialOnboardingError("Google DWD administrator is not active")
            mapped = {subject.email_address for subject in self._configuration.selected_subjects}
            subjects = tuple(sorted(active & set(self._authority.allowed_subjects) & mapped))
            if not subjects:
                raise TrialOnboardingError("Google DWD has no active approved Calendar subject")
            allowed = {
                subject.email_address: {item.calendar_id for item in subject.selected_calendars}
                for subject in self._configuration.selected_subjects
            }
            labels: dict[str, str] = {}
            for subject in subjects:
                client = self._client(subject)
                cursor: str | None = None
                seen_cursors: set[str] = set()
                for _ in range(self._calendar_max_pages):
                    page = client.list_calendar_list_page(subject, page_token=cursor)
                    for entry in page.entries:
                        if not entry.deleted and entry.calendar_id in allowed[subject]:
                            key = _scope_id(subject, entry.calendar_id)
                            labels[key] = f"{subject} — {entry.summary or entry.calendar_id}"
                    cursor = page.next_page_token
                    if cursor is None:
                        break
                    if cursor in seen_cursors:
                        raise TrialOnboardingError("Google Calendar repeated a discovery cursor")
                    seen_cursors.add(cursor)
                else:
                    raise TrialOnboardingError("Google Calendar discovery page bound exceeded")
            self._labels = labels
            self._available = tuple(sorted(labels))
            if not self._available:
                raise TrialOnboardingError("Google DWD has no visible approved calendar")
            self._assert_current()
            return self._authority_reference()
        except Exception as error:
            raise TrialOnboardingError("Google Calendar DWD verification failed safely") from error

    def _discover(self, reference: SourceSecretReferenceV1, authority: str) -> tuple[str, ...]:
        self._assert_current()
        return self._available

    def _select(self, authority: str, scope: tuple[str, ...]) -> tuple[str, ...]:
        self._verify(self._reference)
        if not set(scope) <= set(self._available):
            raise TrialOnboardingError("Google Calendar selection is no longer active and approved")
        write_private_contract(self._disabled_path, self._expected(scope, enabled=False))
        return scope

    def _expected(
        self, scope: tuple[str, ...], *, enabled: bool
    ) -> GoogleCalendarInstallationConfigV1:
        selected: dict[str, set[str]] = {}
        for value in scope:
            subject, calendar_id = _scope_parts(value)
            selected.setdefault(subject, set()).add(calendar_id)
        return self._configuration.model_copy(
            update={
                "enabled": enabled,
                "selected_subjects": tuple(
                    subject.model_copy(
                        update={
                            "selected_calendars": tuple(
                                GoogleCalendarSelectedCalendarV1(calendar_id=item.calendar_id)
                                for item in subject.selected_calendars
                                if item.calendar_id in selected.get(subject.email_address, set())
                            )
                        }
                    )
                    for subject in self._configuration.selected_subjects
                    if subject.email_address in selected
                ),
            }
        )

    def _validate_selected(self) -> None:
        if not set(self.lifecycle.snapshot.selected_scope_ids) <= set(self._available):
            raise TrialOnboardingError(
                "Google Calendar selected scope is no longer active and approved"
            )

    def _read_exact(self, path: Path, *, enabled: bool) -> GoogleCalendarInstallationConfigV1:
        self._assert_current()
        try:
            if (
                path.is_symlink()
                or not path.is_file()
                or path.stat().st_mode & 0o077
                or path.stat().st_size > 1_048_576
            ):
                raise ValueError("unprotected configuration")
            configuration = GoogleCalendarInstallationConfigV1.model_validate_json(
                path.read_bytes(), strict=True
            )
            if configuration != self._expected(
                self.lifecycle.snapshot.selected_scope_ids, enabled=enabled
            ):
                raise ValueError("changed configuration")
            return configuration
        except Exception as error:
            raise TrialOnboardingError(
                "Google Calendar setup configuration does not match reviewed selection"
            ) from error

    def _canary(
        self, reference: SourceSecretReferenceV1, authority: str, scope: tuple[str, ...], limit: int
    ) -> int:
        try:
            self._verify(reference)
            self._validate_selected()
            self._read_exact(self._disabled_path, enabled=False)
            subject, calendar_id = _scope_parts(scope[0])
            bounded = self._configuration.model_copy(
                update={
                    "limits": self._configuration.limits.model_copy(
                        update={"page_size": min(limit, self._configuration.limits.page_size)}
                    )
                }
            )
            page = self._client(subject, configuration=bounded).list_events_page(
                subject, calendar_id
            )
            if len(page.events) > limit:
                raise TrialOnboardingError("Google Calendar canary exceeded its item bound")
            self._assert_current()
            return len(page.events)
        except Exception as error:
            raise TrialOnboardingError("Google Calendar bounded canary failed safely") from error


__all__ = ["GoogleCalendarSourceOnboardingBridgeV1"]
